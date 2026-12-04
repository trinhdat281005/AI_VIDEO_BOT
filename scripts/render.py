#!/usr/bin/env python3
"""
render.py — FFmpeg video renderer cho dự án AI Video Bot.

CLI usage:
    python render.py --job-id 123 --scenes-dir /media/scenes --output /media/output/final.mp4
    python render.py --job-id 123 --scenes-dir /media/scenes --output /media/output/final.mp4 \
                     --music /media/bg_music.mp3 --intro /media/intro.mp4 --outro /media/outro.mp4
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("render")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_ffmpeg() -> str:
    """Kiểm tra ffmpeg có trong PATH, trả về đường dẫn."""
    path = shutil.which("ffmpeg")
    if not path:
        raise EnvironmentError(
            "ffmpeg không tìm thấy trong PATH. "
            "Hãy cài đặt ffmpeg: https://ffmpeg.org/download.html"
        )
    return path


def _run(cmd: list, description: str = "") -> subprocess.CompletedProcess:
    """Chạy lệnh shell, raise nếu lỗi, log đầy đủ."""
    label = description or " ".join(cmd[:3])
    logger.info("▶ %s: %s", label, " ".join(str(c) for c in cmd))
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        logger.error(
            "✗ %s thất bại (exit=%d)\nSTDOUT: %s\nSTDERR: %s",
            label,
            exc.returncode,
            exc.stdout[-2000:] if exc.stdout else "",
            exc.stderr[-2000:] if exc.stderr else "",
        )
        raise
    if result.stderr:
        logger.debug("stderr: %s", result.stderr[-1000:])
    logger.info("✓ %s hoàn thành", label)
    return result


def _srt_timestamp(seconds: float) -> str:
    """Chuyển giây thành định dạng SRT: HH:MM:SS,mmm"""
    ms = int(round((seconds % 1) * 1000))
    s = int(seconds)
    h = s // 3600
    m = (s % 3600) // 60
    s = s % 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------

class VideoRenderer:
    """Render từng cảnh và ghép video cuối cùng bằng FFmpeg."""

    # Giá trị mặc định video output
    DEFAULT_WIDTH = 1920
    DEFAULT_HEIGHT = 1080
    DEFAULT_FPS = 30
    DEFAULT_CRF = 23          # Chất lượng H.264 (thấp hơn = tốt hơn)
    DEFAULT_PRESET = "medium"  # ultrafast/fast/medium/slow
    DEFAULT_AUDIO_BITRATE = "192k"

    def __init__(
        self,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        fps: int = DEFAULT_FPS,
        crf: int = DEFAULT_CRF,
        preset: str = DEFAULT_PRESET,
    ):
        self.ffmpeg = _require_ffmpeg()
        self.width = width
        self.height = height
        self.fps = fps
        self.crf = crf
        self.preset = preset
        logger.info(
            "VideoRenderer khởi tạo: %dx%d @ %dfps, crf=%d, preset=%s",
            width, height, fps, crf, preset,
        )

    # ------------------------------------------------------------------
    # Ken Burns filter
    # ------------------------------------------------------------------

    def ken_burns_filter(self, duration: float) -> str:
        """
        Tạo chuỗi FFmpeg -vf filter thực hiện hiệu ứng Ken Burns (zoom + pan).

        Args:
            duration: Độ dài cảnh tính bằng giây.

        Returns:
            Chuỗi filter ví dụ:
            "zoompan=z='min(zoom+0.0015,1.5)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':
             d=<frames>:s=1920x1080:fps=30,format=yuv420p"
        """
        total_frames = int(duration * self.fps)
        zoom_speed = 0.0015  # Tốc độ zoom mỗi frame
        # Hiệu ứng: zoom từ 1.0 lên 1.5, dịch chuyển tâm nhẹ
        vf = (
            f"zoompan="
            f"z='min(zoom+{zoom_speed},1.5)':"
            f"x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':"
            f"d={total_frames}:"
            f"s={self.width}x{self.height}:"
            f"fps={self.fps},"
            f"format=yuv420p"
        )
        return vf

    # ------------------------------------------------------------------
    # Render từng cảnh
    # ------------------------------------------------------------------

    def render_scene(
        self,
        scene_id: str,
        image_path: str,
        audio_path: str,
        output_path: str,
        duration: float,
        effect: str = "ken_burns",
    ) -> str:
        """
        Render một cảnh đơn: ảnh tĩnh + audio → clip mp4.

        Args:
            scene_id:    ID cảnh (dùng cho log).
            image_path:  Đường dẫn ảnh nguồn (jpg/png).
            audio_path:  Đường dẫn audio (mp3/wav).
            output_path: Đường dẫn file mp4 đầu ra.
            duration:    Độ dài cảnh (giây).
            effect:      'ken_burns' hoặc 'static'.

        Returns:
            output_path
        """
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        logger.info("[Scene %s] Render: image=%s audio=%s duration=%.1fs",
                    scene_id, image_path, audio_path, duration)

        if effect == "ken_burns":
            vf_filter = self.ken_burns_filter(duration)
        else:
            # Cảnh tĩnh đơn giản với scale + pad
            vf_filter = (
                f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,"
                f"pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2:black,"
                f"format=yuv420p"
            )

        cmd = [
            self.ffmpeg, "-y",
            "-loop", "1",
            "-framerate", str(self.fps),
            "-i", image_path,
            "-i", audio_path,
            "-vf", vf_filter,
            "-c:v", "libx264",
            "-preset", self.preset,
            "-crf", str(self.crf),
            "-c:a", "aac",
            "-b:a", self.DEFAULT_AUDIO_BITRATE,
            "-t", str(duration),
            "-shortest",
            "-movflags", "+faststart",
            output_path,
        ]
        _run(cmd, f"render_scene[{scene_id}]")
        return output_path

    # ------------------------------------------------------------------
    # Phụ đề
    # ------------------------------------------------------------------

    def add_subtitle(
        self,
        video_path: str,
        srt_path: str,
        output_path: str,
    ) -> str:
        """
        Burn phụ đề SRT vào video (hardsub).

        Args:
            video_path:  Video đầu vào.
            srt_path:    File .srt phụ đề.
            output_path: Video đầu ra.

        Returns:
            output_path
        """
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        logger.info("Burn subtitle: %s → %s", srt_path, output_path)

        # Escape đường dẫn Windows cho subtitles filter
        escaped_srt = srt_path.replace("\\", "/").replace(":", "\\:")
        # Style: Arial 36pt, trắng, nền đen mờ
        subtitle_style = (
            "FontName=Arial,FontSize=36,PrimaryColour=&Hffffff,"
            "BackColour=&H80000000,BorderStyle=4,Outline=1,Shadow=0,"
            "MarginV=40"
        )
        vf_sub = f"subtitles='{escaped_srt}':force_style='{subtitle_style}'"

        cmd = [
            self.ffmpeg, "-y",
            "-i", video_path,
            "-vf", vf_sub,
            "-c:v", "libx264",
            "-preset", self.preset,
            "-crf", str(self.crf),
            "-c:a", "copy",
            "-movflags", "+faststart",
            output_path,
        ]
        _run(cmd, "add_subtitle")
        return output_path

    # ------------------------------------------------------------------
    # Ghép cảnh
    # ------------------------------------------------------------------

    def concat_scenes(
        self,
        scene_files: list,
        output_path: str,
        music_path: Optional[str] = None,
        intro_path: Optional[str] = None,
        outro_path: Optional[str] = None,
    ) -> str:
        """
        Ghép nhiều clip cảnh thành video hoàn chỉnh.

        Args:
            scene_files: List đường dẫn file mp4 cảnh (đã được render).
            output_path: Video đầu ra.
            music_path:  (Tuỳ chọn) nhạc nền mp3 — sẽ được mix vào.
            intro_path:  (Tuỳ chọn) clip intro ghép đầu.
            outro_path:  (Tuỳ chọn) clip outro ghép cuối.

        Returns:
            output_path
        """
        if not scene_files:
            raise ValueError("Danh sách scene_files rỗng!")
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        # Xây danh sách clip theo thứ tự
        ordered: list = []
        if intro_path and Path(intro_path).exists():
            ordered.append(intro_path)
            logger.info("Thêm intro: %s", intro_path)
        ordered.extend(scene_files)
        if outro_path and Path(outro_path).exists():
            ordered.append(outro_path)
            logger.info("Thêm outro: %s", outro_path)

        logger.info("Concat %d clip(s) → %s", len(ordered), output_path)

        # Tạo file concat list tạm thời
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            for f in ordered:
                # FFmpeg concat demuxer yêu cầu escape single quote
                safe = str(f).replace("'", "'\\''")
                tmp.write(f"file '{safe}'\n")
            concat_list = tmp.name

        try:
            if music_path and Path(music_path).exists():
                # Concat trước, sau đó mix nhạc nền
                tmp_concat = concat_list.replace(".txt", "_concat.mp4")
                cmd_concat = [
                    self.ffmpeg, "-y",
                    "-f", "concat",
                    "-safe", "0",
                    "-i", concat_list,
                    "-c", "copy",
                    tmp_concat,
                ]
                _run(cmd_concat, "concat_clips")

                cmd_mix = [
                    self.ffmpeg, "-y",
                    "-i", tmp_concat,
                    "-stream_loop", "-1",
                    "-i", music_path,
                    "-filter_complex",
                    "[0:a][1:a]amix=inputs=2:duration=first:weights=1 0.15[aout]",
                    "-map", "0:v",
                    "-map", "[aout]",
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-b:a", self.DEFAULT_AUDIO_BITRATE,
                    "-shortest",
                    "-movflags", "+faststart",
                    output_path,
                ]
                _run(cmd_mix, "mix_music")
                os.unlink(tmp_concat)
            else:
                cmd = [
                    self.ffmpeg, "-y",
                    "-f", "concat",
                    "-safe", "0",
                    "-i", concat_list,
                    "-c", "copy",
                    "-movflags", "+faststart",
                    output_path,
                ]
                _run(cmd, "concat_scenes")
        finally:
            os.unlink(concat_list)

        return output_path

    # ------------------------------------------------------------------
    # SRT generator
    # ------------------------------------------------------------------

    def create_srt(self, scenes_data: list, output_path: str) -> str:
        """
        Tạo file .srt từ danh sách cảnh.

        Args:
            scenes_data: List dict, mỗi phần tử có:
                - 'narration' (str): văn bản lời thoại
                - 'duration'  (float): độ dài cảnh tính bằng giây
                (tuỳ chọn 'start_time' float — tự tính nếu thiếu)
            output_path: Đường dẫn file .srt đầu ra.

        Returns:
            output_path
        """
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        logger.info("Tạo SRT cho %d cảnh → %s", len(scenes_data), output_path)

        lines = []
        current_time = 0.0
        for idx, scene in enumerate(scenes_data, start=1):
            start = scene.get("start_time", current_time)
            dur = float(scene.get("duration", 5.0))
            end = start + dur
            narration = scene.get("narration", "").strip()
            if narration:
                lines.append(str(idx))
                lines.append(
                    f"{_srt_timestamp(start)} --> {_srt_timestamp(end)}"
                )
                lines.append(narration)
                lines.append("")  # Dòng trống giữa các entry
            current_time = end

        srt_content = "\n".join(lines)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(srt_content)
        logger.info("Đã ghi SRT: %s (%d bytes)", output_path, len(srt_content))
        return output_path

    # ------------------------------------------------------------------
    # Thumbnail
    # ------------------------------------------------------------------

    def generate_thumbnail(
        self,
        video_path: str,
        output_path: str,
        timestamp: float = 3.0,
    ) -> str:
        """
        Trích xuất frame tại *timestamp* giây làm thumbnail.

        Args:
            video_path:  Video nguồn.
            output_path: File ảnh đầu ra (jpg/png theo đuôi file).
            timestamp:   Giây cần lấy frame (mặc định: 3).

        Returns:
            output_path
        """
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        logger.info(
            "Tạo thumbnail tại %.1fs: %s → %s",
            timestamp, video_path, output_path,
        )

        # Scale + letterbox về 1280x720 cho thumbnail YouTube
        vf = (
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2:black"
        )
        cmd = [
            self.ffmpeg, "-y",
            "-ss", str(timestamp),
            "-i", video_path,
            "-vframes", "1",
            "-vf", vf,
            "-q:v", "2",
            output_path,
        ]
        _run(cmd, "generate_thumbnail")
        return output_path


# ---------------------------------------------------------------------------
# CLI helper: load scenes from job directory
# ---------------------------------------------------------------------------

def _load_scenes_from_dir(scenes_dir: str) -> list:
    """
    Tìm tất cả file scene_*.mp4 trong *scenes_dir*, sắp xếp theo số thứ tự.
    """
    base = Path(scenes_dir)
    scene_files = sorted(
        base.glob("scene_*.mp4"),
        key=lambda p: int("".join(filter(str.isdigit, p.stem)) or "0"),
    )
    if not scene_files:
        logger.warning("Không tìm thấy file scene_*.mp4 trong %s", scenes_dir)
    return [str(p) for p in scene_files]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="FFmpeg video renderer — ghép cảnh thành video hoàn chỉnh",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python render.py --job-id 123 --scenes-dir /media/scenes --output /media/output/final.mp4
  python render.py --job-id 123 --scenes-dir /media/scenes --output /media/output/final.mp4 \\
                   --music /media/bg.mp3 --intro /media/intro.mp4 --subtitle /media/sub.srt
        """,
    )
    p.add_argument("--job-id", required=True, help="ID công việc (dùng cho log)")
    p.add_argument("--scenes-dir", required=True, help="Thư mục chứa scene_*.mp4")
    p.add_argument("--output", required=True, help="Đường dẫn file video đầu ra")
    p.add_argument("--music", help="Nhạc nền mp3 (tuỳ chọn)")
    p.add_argument("--intro", help="Clip intro mp4 (tuỳ chọn)")
    p.add_argument("--outro", help="Clip outro mp4 (tuỳ chọn)")
    p.add_argument("--subtitle", help="File .srt phụ đề (tuỳ chọn, hardsub)")
    p.add_argument("--thumbnail", help="Đường dẫn thumbnail đầu ra (tuỳ chọn)")
    p.add_argument("--thumbnail-ts", type=float, default=3.0,
                   help="Timestamp (giây) lấy thumbnail (mặc định: 3)")
    p.add_argument("--width", type=int, default=VideoRenderer.DEFAULT_WIDTH)
    p.add_argument("--height", type=int, default=VideoRenderer.DEFAULT_HEIGHT)
    p.add_argument("--fps", type=int, default=VideoRenderer.DEFAULT_FPS)
    p.add_argument("--crf", type=int, default=VideoRenderer.DEFAULT_CRF)
    p.add_argument("--preset", default=VideoRenderer.DEFAULT_PRESET,
                   choices=["ultrafast","superfast","veryfast","faster",
                            "fast","medium","slow","slower","veryslow"])
    p.add_argument("--debug", action="store_true", help="Bật logging DEBUG")
    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    logger.info("=== Render job %s bắt đầu ===", args.job_id)

    renderer = VideoRenderer(
        width=args.width,
        height=args.height,
        fps=args.fps,
        crf=args.crf,
        preset=args.preset,
    )

    # Tải danh sách cảnh
    scene_files = _load_scenes_from_dir(args.scenes_dir)
    if not scene_files:
        logger.error("Không có cảnh nào để xử lý. Thoát.")
        sys.exit(1)

    logger.info("Tìm thấy %d cảnh: %s", len(scene_files), scene_files)

    # Ghép cảnh
    concat_output = args.output
    if args.subtitle:
        # Nếu có phụ đề, ghép trước vào file tạm rồi burn sub
        concat_output = args.output.replace(".mp4", "_nosub.mp4")

    renderer.concat_scenes(
        scene_files=scene_files,
        output_path=concat_output,
        music_path=args.music,
        intro_path=args.intro,
        outro_path=args.outro,
    )

    # Burn phụ đề nếu có
    final_output = concat_output
    if args.subtitle and Path(args.subtitle).exists():
        final_output = args.output
        renderer.add_subtitle(
            video_path=concat_output,
            srt_path=args.subtitle,
            output_path=final_output,
        )
        if concat_output != args.output:
            os.unlink(concat_output)
            logger.info("Đã xoá file tạm: %s", concat_output)

    # Tạo thumbnail nếu được yêu cầu
    if args.thumbnail:
        renderer.generate_thumbnail(
            video_path=final_output,
            output_path=args.thumbnail,
            timestamp=args.thumbnail_ts,
        )

    logger.info("=== Render job %s HOÀN THÀNH → %s ===", args.job_id, final_output)


if __name__ == "__main__":
    main()
