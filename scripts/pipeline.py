#!/usr/bin/env python3
"""
pipeline.py — Main orchestrator cho AI Video Bot.

Kết hợp fetch_content + render với Anthropic Claude (script),
ElevenLabs (TTS), Replicate Flux (image generation).
Lưu trạng thái vào SQLite. Hỗ trợ async TTS + image song song.

CLI usage:
    python pipeline.py --topic "Đinh Tiên Hoàng"
    python pipeline.py --topic "Trần Hưng Đạo" --lang vi --debug
"""

import argparse
import asyncio
import json
import logging
import os
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Optional

# Thư viện bên thứ ba — được cài đặt qua pip
# pip install anthropic elevenlabs replicate python-dotenv requests
try:
    import anthropic
except ImportError:
    anthropic = None  # type: ignore

try:
    import replicate
except ImportError:
    replicate = None  # type: ignore

try:
    import requests
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv tuỳ chọn

# Script nội bộ
sys.path.insert(0, str(Path(__file__).parent))
from fetch_content import WikiContentFetcher, WikiPage
from render import VideoRenderer

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("pipeline")


# ---------------------------------------------------------------------------
# Config từ environment
# ---------------------------------------------------------------------------
class Config:
    """Đọc tất cả cấu hình từ biến môi trường / file .env."""

    def __init__(self):
        self.anthropic_api_key: str = os.environ.get("ANTHROPIC_API_KEY", "")
        self.elevenlabs_api_key: str = os.environ.get("ELEVENLABS_API_KEY", "")
        self.elevenlabs_voice_id: str = os.environ.get(
            "ELEVENLABS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL"
        )
        self.replicate_api_token: str = os.environ.get("REPLICATE_API_TOKEN", "")

        self.media_dir: Path = Path(
            os.environ.get("MEDIA_DIR", "/media/ai-video-bot")
        )
        self.db_path: Path = Path(
            os.environ.get("DB_PATH", str(self.media_dir / "jobs.db"))
        )

        self.video_width: int = int(os.environ.get("VIDEO_WIDTH", "1920"))
        self.video_height: int = int(os.environ.get("VIDEO_HEIGHT", "1080"))
        self.max_scenes: int = int(os.environ.get("MAX_SCENES_PER_VIDEO", "8"))
        self.language: str = os.environ.get("DEFAULT_TOPIC_LANGUAGE", "vi")

        # Nhạc nền (tuỳ chọn)
        self.bg_music: Optional[str] = os.environ.get("BG_MUSIC_PATH")
        self.intro_clip: Optional[str] = os.environ.get("INTRO_CLIP_PATH")
        self.outro_clip: Optional[str] = os.environ.get("OUTRO_CLIP_PATH")

    def validate(self) -> list:
        """Trả về danh sách cảnh báo về key còn thiếu."""
        warnings = []
        if not self.anthropic_api_key:
            warnings.append("ANTHROPIC_API_KEY chưa được đặt")
        if not self.elevenlabs_api_key:
            warnings.append("ELEVENLABS_API_KEY chưa được đặt")
        if not self.replicate_api_token:
            warnings.append("REPLICATE_API_TOKEN chưa được đặt")
        return warnings


# ---------------------------------------------------------------------------
# Database (SQLite)
# ---------------------------------------------------------------------------
DB_SCHEMA = """
CREATE TABLE IF NOT EXISTS video_jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    topic       TEXT NOT NULL,
    language    TEXT NOT NULL DEFAULT 'vi',
    status      TEXT NOT NULL DEFAULT 'queued',
    wiki_title  TEXT,
    script_json TEXT,
    scenes_total INTEGER DEFAULT 0,
    scenes_done  INTEGER DEFAULT 0,
    error_message TEXT,
    retry_count   INTEGER DEFAULT 0,
    output_path   TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scenes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id      INTEGER NOT NULL REFERENCES video_jobs(id),
    scene_number INTEGER NOT NULL,
    narration   TEXT,
    image_prompt TEXT,
    duration    REAL DEFAULT 5.0,
    audio_path  TEXT,
    image_path  TEXT,
    video_path  TEXT,
    status      TEXT DEFAULT 'pending',
    created_at  TEXT NOT NULL
);
"""


class Database:
    """Wrapper nhẹ quanh SQLite để theo dõi trạng thái job."""

    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(DB_SCHEMA)
        self.conn.commit()
        logger.info("Database khởi tạo tại: %s", db_path)

    def _now(self) -> str:
        return datetime.utcnow().isoformat(timespec="seconds") + "Z"

    def create_job(self, topic: str, language: str) -> int:
        now = self._now()
        cur = self.conn.execute(
            "INSERT INTO video_jobs (topic, language, status, created_at, updated_at) "
            "VALUES (?, ?, 'queued', ?, ?)",
            (topic, language, now, now),
        )
        self.conn.commit()
        job_id = cur.lastrowid
        logger.info("Tạo job #%d cho topic '%s'", job_id, topic)
        return job_id

    def update_job(self, job_id: int, **kwargs) -> None:
        kwargs["updated_at"] = self._now()
        set_clause = ", ".join(f"{k}=?" for k in kwargs)
        values = list(kwargs.values()) + [job_id]
        self.conn.execute(
            f"UPDATE video_jobs SET {set_clause} WHERE id=?", values
        )
        self.conn.commit()

    def set_status(self, job_id: int, status: str, error: Optional[str] = None) -> None:
        updates = {"status": status}
        if error is not None:
            updates["error_message"] = error
        self.update_job(job_id, **updates)
        logger.info("[Job %d] Trạng thái → %s", job_id, status)

    def create_scene(self, job_id: int, scene_number: int, narration: str,
                     image_prompt: str, duration: float) -> int:
        now = self._now()
        cur = self.conn.execute(
            "INSERT INTO scenes (job_id, scene_number, narration, image_prompt, "
            "duration, status, created_at) VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (job_id, scene_number, narration, image_prompt, duration, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_scene(self, scene_id: int, **kwargs) -> None:
        set_clause = ", ".join(f"{k}=?" for k in kwargs)
        values = list(kwargs.values()) + [scene_id]
        self.conn.execute(
            f"UPDATE scenes SET {set_clause} WHERE id=?", values
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


# ---------------------------------------------------------------------------
# Anthropic — tạo kịch bản
# ---------------------------------------------------------------------------

def generate_script(
    wiki_page: WikiPage,
    max_scenes: int,
    api_key: str,
) -> list:
    """
    Gọi Claude claude-3-5-sonnet để tạo kịch bản JSON từ nội dung Wikipedia.

    Returns:
        List[dict] mỗi phần tử là:
        {
          "scene_number": int,
          "narration": str,
          "image_prompt": str,  (tiếng Anh cho Flux)
          "duration": float     (giây)
        }
    """
    if anthropic is None:
        raise ImportError("Cần cài đặt thư viện anthropic: pip install anthropic")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY chưa được cấu hình")

    logger.info("Gọi Claude tạo kịch bản cho '%s'", wiki_page.title)

    system_prompt = (
        "Bạn là chuyên gia sản xuất video lịch sử Việt Nam cho YouTube. "
        "Nhiệm vụ: tạo kịch bản video ngắn dạng JSON từ bài Wikipedia được cung cấp.\n\n"
        "Yêu cầu định dạng JSON (không có text ngoài JSON):\n"
        "[\n"
        "  {\n"
        '    "scene_number": 1,\n'
        '    "narration": "Lời bình tiếng Việt, tự nhiên, hấp dẫn, 2-4 câu",\n'
        '    "image_prompt": "Detailed English prompt for Flux image generation, '
        "cinematic style, 1920x1080\",\n"
        '    "duration": 6.5\n'
        "  }\n"
        "]\n\n"
        f"Tạo đúng {max_scenes} cảnh. duration 5-10 giây mỗi cảnh."
    )

    user_prompt = (
        f"Tên bài: {wiki_page.title}\n\n"
        f"Nội dung:\n{wiki_page.extract[:4000]}\n\n"
        f"Hãy tạo {max_scenes} cảnh video."
    )

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model="claude-3-5-sonnet-20241022",
        max_tokens=4096,
        messages=[{"role": "user", "content": user_prompt}],
        system=system_prompt,
    )

    raw = message.content[0].text.strip()
    logger.debug("Claude response (raw): %s", raw[:500])

    # Parse JSON — lọc markdown code block nếu có
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        scenes = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Claude trả về JSON không hợp lệ: {exc}\nRaw: {raw[:300]}") from exc

    logger.info("Claude tạo %d cảnh", len(scenes))
    return scenes


# ---------------------------------------------------------------------------
# ElevenLabs — TTS
# ---------------------------------------------------------------------------

async def tts_elevenlabs(
    text: str,
    output_path: str,
    api_key: str,
    voice_id: str,
) -> str:
    """
    Gọi ElevenLabs API không đồng bộ để tạo file audio.

    Returns:
        output_path
    """
    if not _HAS_REQUESTS:
        raise ImportError("Cần cài đặt requests: pip install requests")
    if not api_key:
        raise ValueError("ELEVENLABS_API_KEY chưa được cấu hình")

    logger.info("TTS ElevenLabs: %d ký tự → %s", len(text), output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
            "style": 0.3,
            "use_speaker_boost": True,
        },
    }

    # Chạy request đồng bộ trong thread pool để không block event loop
    loop = asyncio.get_event_loop()

    def _do_request():
        import requests as _req
        resp = _req.post(url, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            f.write(resp.content)

    await loop.run_in_executor(None, _do_request)
    logger.info("TTS hoàn thành: %s", output_path)
    return output_path


# ---------------------------------------------------------------------------
# Replicate Flux — image generation
# ---------------------------------------------------------------------------

async def generate_image_flux(
    prompt: str,
    output_path: str,
    api_token: str,
    width: int = 1920,
    height: int = 1080,
) -> str:
    """
    Gọi Replicate Flux Schnell để tạo ảnh không đồng bộ.

    Returns:
        output_path
    """
    if replicate is None:
        raise ImportError("Cần cài đặt replicate: pip install replicate")
    if not api_token:
        raise ValueError("REPLICATE_API_TOKEN chưa được cấu hình")

    logger.info("Flux image: '%s...' → %s", prompt[:60], output_path)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    os.environ["REPLICATE_API_TOKEN"] = api_token
    loop = asyncio.get_event_loop()

    def _do_predict():
        output = replicate.run(
            "black-forest-labs/flux-schnell",
            input={
                "prompt": prompt,
                "width": width,
                "height": height,
                "num_outputs": 1,
                "num_inference_steps": 4,
                "output_format": "jpeg",
                "output_quality": 90,
            },
        )
        # output là list URL hoặc FileOutput
        image_url = str(output[0]) if isinstance(output, (list, tuple)) else str(output)

        # Download ảnh
        import requests as _req
        resp = _req.get(image_url, timeout=30)
        resp.raise_for_status()
        with open(output_path, "wb") as f:
            f.write(resp.content)
        return output_path

    result = await loop.run_in_executor(None, _do_predict)
    logger.info("Flux hoàn thành: %s", result)
    return result


# ---------------------------------------------------------------------------
# Xử lý một cảnh (async, TTS + Image song song)
# ---------------------------------------------------------------------------

async def process_scene(
    scene: dict,
    job_id: int,
    scene_id: int,
    job_dir: Path,
    cfg: Config,
    db: Database,
    renderer: VideoRenderer,
) -> Optional[str]:
    """
    Xử lý một cảnh: TTS + Image song song, sau đó render clip.

    Returns:
        Đường dẫn file video cảnh hoặc None nếu lỗi.
    """
    n = scene["scene_number"]
    narration: str = scene.get("narration", "")
    image_prompt: str = scene.get("image_prompt", "")
    duration: float = float(scene.get("duration", 6.0))

    scene_dir = job_dir / f"scene_{n:03d}"
    scene_dir.mkdir(parents=True, exist_ok=True)

    audio_path = str(scene_dir / "audio.mp3")
    image_path = str(scene_dir / "image.jpg")
    video_path = str(scene_dir / "scene.mp4")

    logger.info("[Scene %d] Bắt đầu xử lý (TTS + Image song song)", n)
    db.update_scene(scene_id, status="processing")

    # --- TTS + Image SONG SONG ---
    tts_task = tts_elevenlabs(narration, audio_path, cfg.elevenlabs_api_key, cfg.elevenlabs_voice_id)
    img_task = generate_image_flux(
        image_prompt, image_path, cfg.replicate_api_token,
        width=cfg.video_width, height=cfg.video_height,
    )

    results = await asyncio.gather(tts_task, img_task, return_exceptions=True)

    for i, res in enumerate(results):
        if isinstance(res, Exception):
            label = "TTS" if i == 0 else "Image"
            logger.error("[Scene %d] %s thất bại: %s", n, label, res)
            db.update_scene(scene_id, status="error")
            return None

    db.update_scene(scene_id, audio_path=audio_path, image_path=image_path, status="rendering")

    # --- Render cảnh ---
    try:
        renderer.render_scene(
            scene_id=str(n),
            image_path=image_path,
            audio_path=audio_path,
            output_path=video_path,
            duration=duration,
            effect="ken_burns",
        )
    except Exception as exc:
        logger.error("[Scene %d] Render thất bại: %s", n, exc)
        db.update_scene(scene_id, status="error")
        return None

    db.update_scene(scene_id, video_path=video_path, status="done")
    logger.info("[Scene %d] Hoàn thành: %s", n, video_path)
    return video_path


# ---------------------------------------------------------------------------
# Main pipeline class
# ---------------------------------------------------------------------------

class VideoPipeline:
    """Orchestrator chính kết hợp tất cả bước."""

    def __init__(self, cfg: Optional[Config] = None):
        self.cfg = cfg or Config()
        warnings = self.cfg.validate()
        for w in warnings:
            logger.warning("⚠ %s", w)

        self.db = Database(self.cfg.db_path)
        self.fetcher = WikiContentFetcher()
        self.renderer = VideoRenderer(
            width=self.cfg.video_width,
            height=self.cfg.video_height,
        )

    def run(self, topic: str, language: Optional[str] = None) -> dict:
        """
        Chạy toàn bộ luồng sản xuất video.

        Args:
            topic:    Chủ đề video.
            language: Ngôn ngữ ('vi' hoặc 'en'). Mặc định dùng config.

        Returns:
            dict với các trường: job_id, status, output_path, thumbnail_path
        """
        lang = language or self.cfg.language
        job_id = self.db.create_job(topic, lang)
        job_dir = self.cfg.media_dir / f"job_{job_id}"
        job_dir.mkdir(parents=True, exist_ok=True)
        logger.info("=== Pipeline bắt đầu: job=%d topic='%s' lang=%s ===",
                    job_id, topic, lang)

        try:
            return asyncio.run(self._run_async(topic, lang, job_id, job_dir))
        except Exception as exc:
            logger.exception("Pipeline thất bại: %s", exc)
            self.db.set_status(job_id, "failed", str(exc))
            return {"job_id": job_id, "status": "failed", "error": str(exc)}
        finally:
            self.db.close()

    async def _run_async(
        self, topic: str, lang: str, job_id: int, job_dir: Path
    ) -> dict:
        # -------------------------------------------------------------------
        # 1. Fetch Wikipedia
        # -------------------------------------------------------------------
        self.db.set_status(job_id, "fetching")
        logger.info("[Job %d] Bước 1: Lấy nội dung Wikipedia", job_id)
        wiki_page = self.fetcher.fetch(topic, language=lang)
        self.db.update_job(job_id, wiki_title=wiki_page.title)

        # -------------------------------------------------------------------
        # 2. Tạo kịch bản bằng Claude
        # -------------------------------------------------------------------
        self.db.set_status(job_id, "scripting")
        logger.info("[Job %d] Bước 2: Tạo kịch bản với Claude", job_id)
        scenes_data = generate_script(
            wiki_page, self.cfg.max_scenes, self.cfg.anthropic_api_key
        )
        self.db.update_job(
            job_id,
            script_json=json.dumps(scenes_data, ensure_ascii=False),
            scenes_total=len(scenes_data),
        )

        # Lưu từng cảnh vào DB
        scene_ids = []
        for s in scenes_data:
            sid = self.db.create_scene(
                job_id=job_id,
                scene_number=s["scene_number"],
                narration=s.get("narration", ""),
                image_prompt=s.get("image_prompt", ""),
                duration=float(s.get("duration", 6.0)),
            )
            scene_ids.append(sid)

        # Lưu SRT
        srt_path = str(job_dir / "subtitles.srt")
        self.renderer.create_srt(scenes_data, srt_path)
        logger.info("[Job %d] SRT đã tạo: %s", job_id, srt_path)

        # -------------------------------------------------------------------
        # 3. Xử lý cảnh (TTS + Image song song PER scene, scenes tuần tự)
        # -------------------------------------------------------------------
        self.db.set_status(job_id, "processing")
        logger.info("[Job %d] Bước 3: Xử lý %d cảnh", job_id, len(scenes_data))

        scene_video_files = []
        for idx, (scene, sid) in enumerate(zip(scenes_data, scene_ids)):
            video_path = await process_scene(
                scene=scene,
                job_id=job_id,
                scene_id=sid,
                job_dir=job_dir,
                cfg=self.cfg,
                db=self.db,
                renderer=self.renderer,
            )
            if video_path:
                scene_video_files.append(video_path)
                self.db.update_job(job_id, scenes_done=idx + 1)
            else:
                logger.warning("[Job %d] Cảnh %d bị bỏ qua do lỗi", job_id,
                               scene["scene_number"])

        if not scene_video_files:
            raise RuntimeError("Tất cả cảnh thất bại, không thể render video cuối")

        # -------------------------------------------------------------------
        # 4. Render video cuối
        # -------------------------------------------------------------------
        self.db.set_status(job_id, "rendering")
        logger.info("[Job %d] Bước 4: Ghép %d cảnh thành video cuối",
                    job_id, len(scene_video_files))

        final_nosub = str(job_dir / "final_nosub.mp4")
        self.renderer.concat_scenes(
            scene_files=scene_video_files,
            output_path=final_nosub,
            music_path=self.cfg.bg_music,
            intro_path=self.cfg.intro_clip,
            outro_path=self.cfg.outro_clip,
        )

        # Burn phụ đề
        final_path = str(job_dir / "final.mp4")
        if Path(srt_path).exists() and Path(srt_path).stat().st_size > 0:
            try:
                self.renderer.add_subtitle(final_nosub, srt_path, final_path)
            except Exception as exc:
                logger.warning("Burn subtitle thất bại, dùng video không phụ đề: %s", exc)
                import shutil
                shutil.copy2(final_nosub, final_path)
        else:
            import shutil
            shutil.copy2(final_nosub, final_path)

        # Thumbnail
        thumbnail_path = str(job_dir / "thumbnail.jpg")
        try:
            self.renderer.generate_thumbnail(final_path, thumbnail_path, timestamp=3.0)
        except Exception as exc:
            logger.warning("Tạo thumbnail thất bại: %s", exc)
            thumbnail_path = None

        # -------------------------------------------------------------------
        # 5. Hoàn thành
        # -------------------------------------------------------------------
        self.db.update_job(job_id, output_path=final_path, scenes_done=len(scenes_data))
        self.db.set_status(job_id, "done")
        logger.info("=== Job %d HOÀN THÀNH → %s ===", job_id, final_path)

        return {
            "job_id": job_id,
            "status": "done",
            "topic": topic,
            "wiki_title": wiki_page.title,
            "scenes_count": len(scene_video_files),
            "output_path": final_path,
            "thumbnail_path": thumbnail_path,
            "srt_path": srt_path,
        }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="AI Video Bot — Pipeline orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python pipeline.py --topic "Đinh Tiên Hoàng"
  python pipeline.py --topic "Trần Hưng Đạo" --lang vi --debug
  python pipeline.py --topic "Ho Chi Minh" --lang en --max-scenes 6
        """,
    )
    p.add_argument("--topic", required=True, help="Chủ đề video")
    p.add_argument("--lang", default=None,
                   help="Ngôn ngữ Wikipedia (vi/en). Mặc định dùng DEFAULT_TOPIC_LANGUAGE")
    p.add_argument("--max-scenes", type=int, default=None,
                   help="Số cảnh tối đa (mặc định dùng MAX_SCENES_PER_VIDEO env)")
    p.add_argument("--output-json", metavar="FILE",
                   help="Ghi kết quả JSON ra file")
    p.add_argument("--debug", action="store_true", help="Bật logging DEBUG")
    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    cfg = Config()
    if args.max_scenes is not None:
        cfg.max_scenes = args.max_scenes

    pipeline = VideoPipeline(cfg)
    result = pipeline.run(args.topic, language=args.lang)

    output_str = json.dumps(result, ensure_ascii=False, indent=2)
    print(output_str)

    if args.output_json:
        with open(args.output_json, "w", encoding="utf-8") as f:
            f.write(output_str)
        logger.info("Kết quả JSON đã ghi: %s", args.output_json)

    if result.get("status") != "done":
        sys.exit(1)


if __name__ == "__main__":
    main()
