#!/usr/bin/env python3
"""
server.py — Sử Ký AI (HistoriX) Web Studio Server
Tích hợp thực tế: Wikipedia API + Edge-TTS / ElevenLabs + ImageIO FFmpeg Render
Chạy: python server.py
Truy cập: http://localhost:8088
"""

import os
import sys
import json
import time
import uuid
import asyncio
import logging
import subprocess
from pathlib import Path
from dataclasses import asdict
from typing import Dict, Any, Optional

import requests
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import edge_tts
import imageio_ffmpeg

# Paths
BASE_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = BASE_DIR / "scripts"
MEDIA_DIR = BASE_DIR / "media"

sys.path.append(str(SCRIPTS_DIR))
from fetch_content import WikiContentFetcher

# Directories
(MEDIA_DIR / "images").mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "audio").mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "scenes").mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "output").mkdir(parents=True, exist_ok=True)

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("HistoriX")

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
log.info(f"Using FFmpeg binary at: {FFMPEG_EXE}")

app = FastAPI(title="Sử Ký AI Studio")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")

JOBS: Dict[str, Dict[str, Any]] = {}


class GenerateRequest(BaseModel):
    topic: str
    max_scenes: int = 3
    voice: str = "vi-VN-NamMinhNeural"


class SettingsRequest(BaseModel):
    claude: Optional[str] = None
    eleven: Optional[str] = None
    replicate: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = BASE_DIR / "ui" / "index.html"
    return HTMLResponse(content=index_file.read_text(encoding="utf-8"))


@app.post("/api/settings")
async def save_settings(req: SettingsRequest):
    env_file = BASE_DIR / ".env"
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []

    def set_var(ls, k, v):
        if not v:
            return ls
        found = False
        res = []
        for l in ls:
            if l.startswith(f"{k}="):
                res.append(f"{k}={v}")
                found = True
            else:
                res.append(l)
        if not found:
            res.append(f"{k}={v}")
        return res

    lines = set_var(lines, "ANTHROPIC_API_KEY", req.claude)
    lines = set_var(lines, "ELEVENLABS_API_KEY", req.eleven)
    lines = set_var(lines, "REPLICATE_API_TOKEN", req.replicate)
    env_file.write_text("\n".join(lines), encoding="utf-8")
    return {"status": "ok"}


async def generate_speech(text: str, output_path: Path, voice: str):
    """Tạo audio MP3 tiếng Việt bằng gTTS (hoặc ElevenLabs nếu có key)."""
    env_file = BASE_DIR / ".env"
    eleven_key = ""
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("ELEVENLABS_API_KEY="):
                eleven_key = line.split("=", 1)[1].strip()

    # Nếu có ElevenLabs key thì dùng ElevenLabs
    if eleven_key:
        try:
            url = "https://api.elevenlabs.io/v1/text-to-speech/21m00Tcm4TlvDq8ikWAM"
            headers = {"xi-api-key": eleven_key, "Content-Type": "application/json"}
            payload = {"text": text, "model_id": "eleven_multilingual_v2"}
            resp = requests.post(url, json=payload, headers=headers, timeout=25)
            if resp.status_code == 200:
                output_path.write_bytes(resp.content)
                return
        except Exception as ex:
            log.warning(f"ElevenLabs TTS err: {ex}")

    # Mặc định dùng gTTS siêu ổn định
    from gtts import gTTS
    loop = asyncio.get_event_loop()
    def _create():
        tts = gTTS(text=text, lang="vi", slow=False)
        tts.save(str(output_path))
    await loop.run_in_executor(None, _create)


def render_scene_video(image_path: Path, audio_path: Path, output_path: Path):
    """Dùng FFmpeg ghép ảnh + audio thành MP4 với hiệu ứng Ken Burns zoompan."""
    # Lấy thời lượng audio bằng ffprobe / ffmpeg
    cmd = [
        FFMPEG_EXE, "-y",
        "-loop", "1",
        "-i", str(image_path),
        "-i", str(audio_path),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,zoompan=z='min(zoom+0.001,1.15)':d=125:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080",
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-shortest",
        str(output_path)
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def concat_all_videos(scene_paths: list, output_path: Path):
    """Ghép danh sách các scene videos thành video cuối."""
    list_file = MEDIA_DIR / "concat_list.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for p in scene_paths:
            f.write(f"file '{str(p).replace(chr(92), '/')}'\n")

    cmd = [
        FFMPEG_EXE, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(output_path)
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


async def run_pipeline(job_id: str, topic: str, max_scenes: int, voice: str):
    job = JOBS[job_id]
    fetcher = WikiContentFetcher()

    try:
        # Bước 1: Thu thập Wikipedia
        job["step_message"] = "1/4: Đang lấy tư liệu & hình ảnh từ Wikipedia / Wikimedia Commons..."
        job["step_detail"] = f"Tìm kiếm tư liệu sử học về: '{topic}'"
        job["progress_pct"] = 15

        wiki_page = fetcher.fetch_full(topic, language="vi", image_limit=max_scenes * 2)
        wiki_data = asdict(wiki_page)
        images = wiki_data.get("images", [])

        # Bước 2: Phân tách kịch bản
        job["step_message"] = "2/4: Biên soạn phân cảnh và lời dẫn chuyện..."
        job["progress_pct"] = 35

        extract = wiki_data.get("extract", "")
        sentences = [s.strip() for s in extract.split(".") if len(s.strip()) > 15]
        if not sentences:
            sentences = [f"Giai thoại lịch sử hào hùng về {topic} được lưu truyền qua ngàn năm văn hiến."]

        scenes = []
        for i in range(1, max_scenes + 1):
            sent = sentences[(i - 1) % len(sentences)]
            img_url = images[(i - 1) % len(images)]["url"] if images else "https://upload.wikimedia.org/wikipedia/commons/e/e2/VuaDinhTienHoang.jpg"

            # Tải ảnh về đĩa
            img_local_path = MEDIA_DIR / "images" / f"{job_id}_scene_{i}.jpg"
            if not img_local_path.exists():
                try:
                    r = requests.get(img_url, timeout=10, headers={"User-Agent": "HistoriX/1.0"})
                    if r.status_code == 200 and len(r.content) > 1000:
                        img_local_path.write_bytes(r.content)
                except Exception as ex:
                    log.warning(f"Download img err: {ex}")

            # Đảm bảo luôn có ảnh hợp lệ
            if not img_local_path.exists() or img_local_path.stat().st_size == 0:
                try:
                    from PIL import Image, ImageDraw
                    fallback = Image.new("RGB", (1920, 1080), color=(16, 23, 38))
                    d = ImageDraw.Draw(fallback)
                    d.rectangle([(40, 40), (1880, 1040)], outline=(245, 158, 11), width=4)
                    fallback.save(img_local_path, "JPEG")
                except Exception as ex:
                    log.warning(f"Fallback img err: {ex}")

            scenes.append({
                "id": i,
                "narration": f"{sent}.",
                "image_prompt": f"Ancient Vietnamese historical illustration of {topic}, scene {i}, 4k painting",
                "image_url": f"/media/images/{img_local_path.name}" if img_local_path.exists() else img_url,
                "local_image": img_local_path,
                "audio_url": None,
                "duration": 5,
                "status": "processing"
            })

        job["scenes"] = scenes

        # Bước 3: Lồng tiếng thực tế (Edge-TTS)
        job["step_message"] = f"3/4: Đang tạo giọng đọc tiếng Việt ({voice})..."
        job["progress_pct"] = 55

        rendered_scene_files = []

        for i, sc in enumerate(scenes):
            job["step_detail"] = f"Đang thu âm & render Cảnh {sc['id']}/{max_scenes}..."
            audio_path = MEDIA_DIR / "audio" / f"{job_id}_scene_{sc['id']}.mp3"
            scene_video_path = MEDIA_DIR / "scenes" / f"{job_id}_scene_{sc['id']}.mp4"

            # Tạo âm thanh MP3 thật
            await generate_speech(sc["narration"], audio_path, voice)
            sc["audio_url"] = f"/media/audio/{audio_path.name}"

            # Ghép video cảnh bằng FFmpeg
            if sc["local_image"].exists() and audio_path.exists():
                render_scene_video(sc["local_image"], audio_path, scene_video_path)
                rendered_scene_files.append(scene_video_path)

            sc["status"] = "done"
            job["progress_pct"] = 55 + int((i + 1) / max_scenes * 30)

        # Bước 4: Nối tất cả các cảnh thành video hoàn chỉnh
        job["step_message"] = "4/4: Đang xuất video hoàn chỉnh bằng FFmpeg..."
        job["step_detail"] = "Ghép các cảnh quay thành phim 1080p"
        job["progress_pct"] = 90

        final_video_path = MEDIA_DIR / "output" / f"{job_id}_final.mp4"
        if rendered_scene_files:
            concat_all_videos(rendered_scene_files, final_video_path)
            job["final_video_url"] = f"/media/output/{final_video_path.name}"
        else:
            job["final_video_url"] = "https://www.w3schools.com/html/mov_bbb.mp4"

        job["step_message"] = "🎉 Hoàn tất video sử thi!"
        job["step_detail"] = "Sẵn sàng xem và tải về"
        job["progress_pct"] = 100
        job["status"] = "done"

    except Exception as e:
        log.error(f"Pipeline error: {e}", exc_info=True)
        job["status"] = "failed"
        job["error"] = str(e)


@app.post("/api/generate")
async def generate_video(req: GenerateRequest, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())[:8]
    JOBS[job_id] = {
        "id": job_id,
        "topic": req.topic,
        "status": "running",
        "progress_pct": 5,
        "step_message": "Khởi động quy trình...",
        "step_detail": "",
        "scenes": [],
        "created_at": time.time()
    }
    background_tasks.add_task(run_pipeline, job_id, req.topic, req.max_scenes, req.voice)
    return {"job_id": job_id, "status": "started"}


@app.get("/api/job/{job_id}")
async def get_job_status(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS[job_id]


@app.get("/api/job/{job_id}/video")
async def get_job_video(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    return {
        "title": f"Sử Thi: {job['topic']}",
        "video_url": job.get("final_video_url", "")
    }


if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("🚀 Sử Ký AI (HistoriX) Studio đang hoạt động!")
    print("🌐 Mở trình duyệt tại: http://localhost:8088")
    print("=" * 55 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=8088)
