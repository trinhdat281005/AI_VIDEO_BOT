#!/usr/bin/env python3
"""
server.py — Sử Ký AI (HistoriX) Studio v3.0
Modular Video Config + AI Chat Co-Pilot + Reference Video Analyzer + Remotion CapCut VFX
Chạy: python server.py
Truy cập: http://localhost:8088
"""

import asyncio
import json
import logging
import os
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import imageio_ffmpeg
import requests
import uvicorn
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from mutagen.mp3 import MP3
from pydantic import BaseModel

# Paths
BASE_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = BASE_DIR / "scripts"
MEDIA_DIR = BASE_DIR / "media"
RENDERER_DIR = BASE_DIR / "renderer"
TEMPLATES_DIR = BASE_DIR / "templates"

sys.path.append(str(SCRIPTS_DIR))
from audio_fx import ensure_default_audio_assets
from copilot import (
    DEFAULT_VIDEO_CONFIG,
    PRESETS,
    analyze_reference_video,
    chat_to_config,
    deep_merge,
)
from director import (
    build_fallback_timeline,
    direct_with_claude,
    fetch_rich_wiki_article,
    generate_ai_image_for_scene,
    read_env_config,
    stylize_image_by_style,
)
from fetch_content import WikiContentFetcher

# Directories
for sub in ("images", "audio", "scenes", "output", "uploads"):
    (MEDIA_DIR / sub).mkdir(parents=True, exist_ok=True)
(RENDERER_DIR / "public" / "jobs").mkdir(parents=True, exist_ok=True)

# Generate default BGM & SFX assets if missing
ensure_default_audio_assets(TEMPLATES_DIR)

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("HistoriX")

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
WIKI_UA = "SuKyAIStudio/3.0 (https://localhost; contact@historix.local) python-requests"

app = FastAPI(title="Sử Ký AI Studio v3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")

JOBS: Dict[str, Dict[str, Any]] = {}


class GenerateV3Request(BaseModel):
    config: Optional[Dict[str, Any]] = None
    # Backward compatibility fields
    topic: Optional[str] = None
    max_scenes: Optional[int] = None
    voice: Optional[str] = None
    theme: Optional[str] = None
    render_engine: Optional[str] = None


class CopilotChatRequest(BaseModel):
    message: str
    config: Dict[str, Any]


class SettingsRequest(BaseModel):
    claude: Optional[str] = None
    eleven: Optional[str] = None
    replicate: Optional[str] = None
    hf_token: Optional[str] = None
    pollinations_key: Optional[str] = None


def _find_browser_executable() -> Optional[str]:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def _measure_mp3_duration(audio_path: Path, default: float = 5.0) -> float:
    try:
        audio = MP3(str(audio_path))
        dur = float(audio.info.length)
        return round(max(dur + 0.55, 2.8), 2)
    except Exception as ex:
        log.warning(f"Không đo được thời lượng MP3 ({audio_path.name}): {ex}")
        return default


def _apply_audio_speed(audio_path: Path, speed: float) -> None:
    """Chỉnh tốc độ giọng đọc bằng FFmpeg atempo (0.85x - 1.35x)."""
    if abs(speed - 1.0) < 0.03:
        return
    clamped = max(0.75, min(1.5, float(speed)))
    tmp_out = audio_path.with_suffix(".speed.mp3")
    cmd = [
        FFMPEG_EXE, "-y",
        "-i", str(audio_path),
        "-filter:a", f"atempo={clamped:.2f}",
        "-vn",
        str(tmp_out),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 500:
        tmp_out.replace(audio_path)
    elif tmp_out.exists():
        tmp_out.unlink(missing_ok=True)


def _resolve_bgm_path(audio_cfg: Dict[str, Any]) -> Optional[Path]:
    preset = audio_cfg.get("bgm_preset", "epic_ambient")
    if preset == "none":
        return None
    if preset == "custom":
        custom = audio_cfg.get("bgm_custom_path", "")
        if custom and Path(custom).exists():
            return Path(custom)
    candidate = TEMPLATES_DIR / "music" / f"{preset}.wav"
    if candidate.exists():
        return candidate
    for ext in ("*.mp3", "*.wav"):
        files = list((TEMPLATES_DIR / "music").glob(ext))
        if files:
            return files[0]
    return None


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = BASE_DIR / "ui" / "index.html"
    return HTMLResponse(content=index_file.read_text(encoding="utf-8"))


@app.get("/api/config/defaults")
async def get_config_defaults():
    return {
        "default_config": DEFAULT_VIDEO_CONFIG,
        "presets": PRESETS,
    }


@app.get("/api/settings/status")
async def settings_status():
    cfg = read_env_config(BASE_DIR)
    has_ai_img = bool(
        cfg.get("REPLICATE_API_TOKEN") or cfg.get("HF_TOKEN") or cfg.get("POLLINATIONS_API_KEY")
    )
    return {
        "version": "3.0",
        "claude_configured": bool(cfg.get("ANTHROPIC_API_KEY")),
        "elevenlabs_configured": bool(cfg.get("ELEVENLABS_API_KEY")),
        "replicate_configured": bool(cfg.get("REPLICATE_API_TOKEN")),
        "hf_configured": bool(cfg.get("HF_TOKEN")),
        "pollinations_configured": bool(cfg.get("POLLINATIONS_API_KEY")),
        "ai_image_configured": has_ai_img,
        "remotion_ready": (RENDERER_DIR / "node_modules" / "remotion").exists(),
        "browser_found": bool(_find_browser_executable()),
    }


@app.post("/api/settings")
async def save_settings(req: SettingsRequest):
    env_file = BASE_DIR / ".env"
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []

    def set_var(ls: List[str], k: str, v: Optional[str]) -> List[str]:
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
    lines = set_var(lines, "HF_TOKEN", req.hf_token)
    lines = set_var(lines, "POLLINATIONS_API_KEY", req.pollinations_key)
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"status": "ok"}


@app.post("/api/copilot/chat")
async def api_copilot_chat(req: CopilotChatRequest):
    env_cfg = read_env_config(BASE_DIR)
    result = chat_to_config(
        message=req.message,
        current_config=req.config,
        claude_api_key=env_cfg.get("ANTHROPIC_API_KEY", ""),
        claude_model=env_cfg.get("CLAUDE_MODEL"),
    )
    return result


@app.post("/api/reference/analyze")
async def api_analyze_reference(file: UploadFile = File(...)):
    suffix = Path(file.filename or "ref.mp4").suffix or ".mp4"
    temp_path = MEDIA_DIR / "uploads" / f"ref_{uuid.uuid4().hex[:8]}{suffix}"
    content = await file.read()
    temp_path.write_bytes(content)
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, lambda: analyze_reference_video(temp_path, FFMPEG_EXE)
        )
        return result
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/api/upload/bgm")
async def api_upload_bgm(file: UploadFile = File(...)):
    suffix = Path(file.filename or "music.mp3").suffix or ".mp3"
    dest = TEMPLATES_DIR / "music" / f"custom_{uuid.uuid4().hex[:8]}{suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(await file.read())
    return {"path": str(dest), "filename": file.filename}


async def generate_speech(text: str, output_path: Path, eleven_key: str = "", voice_speed: float = 1.0):
    """Tạo audio MP3 tiếng Việt và tinh chỉnh tốc độ đọc."""
    generated = False
    if eleven_key:
        try:
            url = "https://api.elevenlabs.io/v1/text-to-speech/21m00Tcm4TlvDq8ikWAM"
            headers = {"xi-api-key": eleven_key, "Content-Type": "application/json"}
            payload = {"text": text, "model_id": "eleven_multilingual_v2"}
            resp = requests.post(url, json=payload, headers=headers, timeout=25)
            if resp.status_code == 200:
                output_path.write_bytes(resp.content)
                generated = True
        except Exception as ex:
            log.warning(f"ElevenLabs fallback to gTTS: {ex}")

    if not generated:
        from gtts import gTTS

        loop = asyncio.get_event_loop()

        def _create():
            tts = gTTS(text=text, lang="vi", slow=False)
            tts.save(str(output_path))

        await loop.run_in_executor(None, _create)

    if output_path.exists() and abs(voice_speed - 1.0) >= 0.03:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: _apply_audio_speed(output_path, voice_speed))


def _create_styled_fallback_image(output_path: Path, topic: str, scene_num: int):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (1920, 1080), color=(14, 21, 38))
    d = ImageDraw.Draw(img)
    for y in range(0, 1080, 6):
        shade = int(12 + (y / 1080) * 28)
        d.line([(0, y), (1920, y)], fill=(shade, shade + 6, shade + 24), width=6)
    d.rectangle([(56, 56), (1864, 1024)], outline=(245, 158, 11), width=4)
    d.ellipse([(660, 240), (1260, 840)], outline=(245, 158, 11), width=2)
    img.save(output_path, "JPEG")


def render_scene_video_ffmpeg(image_path: Path, audio_path: Path, output_path: Path, duration: float):
    total_frames = max(int(duration * 30), 90)
    cmd = [
        FFMPEG_EXE, "-y",
        "-loop", "1",
        "-i", str(image_path),
        "-i", str(audio_path),
        "-vf", (
            f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
            f"zoompan=z='min(zoom+0.001,1.15)':d={total_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30"
        ),
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-t", str(duration),
        "-shortest",
        str(output_path),
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def concat_all_videos_ffmpeg(scene_paths: list, output_path: Path):
    list_file = MEDIA_DIR / f"concat_{output_path.stem}.txt"
    with open(list_file, "w", encoding="utf-8") as f:
        for p in scene_paths:
            f.write(f"file '{str(p).replace(chr(92), '/')}'\n")
    cmd = [
        FFMPEG_EXE, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(output_path),
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def render_with_remotion(
    job_id: str,
    timeline: Dict[str, Any],
    cfg: Dict[str, Any],
    output_mp4: Path,
) -> None:
    """Render video bằng Remotion VFX Engine với đầy đủ Beat/Shake/Glitch/CapCut Pop/BGM/SFX."""
    job_public_dir = RENDERER_DIR / "public" / "jobs" / job_id
    job_public_dir.mkdir(parents=True, exist_ok=True)

    remotion_scenes = []
    for sc in timeline["scenes"]:
        img_src = Path(sc["local_image"])
        aud_src = Path(sc["local_audio"])

        staged_img = job_public_dir / img_src.name
        staged_aud = job_public_dir / aud_src.name
        if img_src.exists():
            shutil.copy2(img_src, staged_img)
        if aud_src.exists():
            shutil.copy2(aud_src, staged_aud)

        remotion_scenes.append(
            {
                "id": sc["id"],
                "narration": sc["narration"],
                "headline": sc["headline"],
                "year_badge": sc.get("year_badge", ""),
                "key_fact": sc.get("key_fact", ""),
                "keywords": sc.get("keywords", []),
                "layout": sc.get("layout", "cinematic_split"),
                "motion": sc.get("motion", "zoom_in"),
                "transition": sc.get("transition", "flip"),
                "image_src": f"jobs/{job_id}/{img_src.name}" if staged_img.exists() else "",
                "audio_src": f"jobs/{job_id}/{aud_src.name}" if staged_aud.exists() else "",
                "duration_sec": sc.get("duration", 5.0),
            }
        )

    audio_cfg = cfg["audio"]
    bgm_rel = ""
    bgm_file = _resolve_bgm_path(audio_cfg)
    if bgm_file and bgm_file.exists():
        staged_bgm = job_public_dir / bgm_file.name
        shutil.copy2(bgm_file, staged_bgm)
        bgm_rel = f"jobs/{job_id}/{bgm_file.name}"

    def _stage_sfx(flag_key: str, filename: str) -> str:
        if not audio_cfg.get(flag_key, True):
            return ""
        p = TEMPLATES_DIR / "sfx" / filename
        if p.exists():
            dst = job_public_dir / filename
            shutil.copy2(p, dst)
            return f"jobs/{job_id}/{filename}"
        return ""

    props_payload = {
        "title": timeline.get("title", f"Sử Thi: {timeline['topic']}"),
        "subtitle": timeline.get("subtitle", "Biên niên sử"),
        "topic": timeline["topic"],
        "theme": cfg["color_grading"]["theme"],
        "aspect_ratio": cfg["content"]["aspect_ratio"],
        "fps": 30,
        "rhythm_vfx": cfg["rhythm_vfx"],
        "color_grading": cfg["color_grading"],
        "typography": cfg["typography"],
        "scenes": remotion_scenes,
        "bgm_src": bgm_rel,
        "bgm_volume": float(audio_cfg.get("bgm_volume", 0.16)),
        "sfx_whoosh_src": _stage_sfx("sfx_whoosh", "whoosh.wav"),
        "sfx_boom_src": _stage_sfx("sfx_boom", "boom.wav"),
        "sfx_glitch_src": _stage_sfx("sfx_glitch", "glitch.wav"),
    }

    props_path = MEDIA_DIR / "output" / f"{job_id}_timeline.json"
    props_path.write_text(json.dumps(props_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    npx_bin = shutil.which("npx.cmd") or shutil.which("npx") or "npx.cmd"
    cmd = [
        npx_bin,
        "remotion",
        "render",
        "src/index.ts",
        "HistoriXVideo",
        str(output_mp4),
        f"--props={props_path}",
        "--concurrency=2",
        "--log=error",
    ]
    browser = _find_browser_executable()
    if browser:
        cmd.append(f"--browser-executable={browser}")

    log.info(f"[{job_id}] Rendering Remotion v3 ({cfg['content']['aspect_ratio']}): {' '.join(cmd)}")
    try:
        res = subprocess.run(
            cmd,
            cwd=str(RENDERER_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Remotion render failed ({res.returncode}): {res.stderr[-1200:] or res.stdout[-1200:]}")
    finally:
        shutil.rmtree(job_public_dir, ignore_errors=True)


async def run_pipeline(job_id: str, cfg: Dict[str, Any]):
    job = JOBS[job_id]
    fetcher = WikiContentFetcher()
    env_cfg = read_env_config(BASE_DIR)

    content_cfg = cfg["content"]
    topic = content_cfg["topic"]
    max_scenes = int(content_cfg.get("max_scenes", 4))
    theme = cfg["color_grading"]["theme"]
    render_engine = cfg["visuals"].get("render_engine", "remotion")

    try:
        # ── BƯỚC 1: Thu thập Nội Dung & Ảnh ──
        job["step_message"] = "1/4: Đang thu thập tư liệu & hình ảnh..."
        job["step_detail"] = f"Tìm tư liệu & ảnh cho '{topic}'"
        job["progress_pct"] = 12

        loop = asyncio.get_event_loop()
        wiki_page = await loop.run_in_executor(
            None, lambda: fetcher.fetch_full(topic, language="vi", image_limit=max(max_scenes * 3, 10))
        )
        wiki_data = asdict(wiki_page)

        if content_cfg.get("source_type") == "custom" and content_cfg.get("custom_script", "").strip():
            rich_text = content_cfg["custom_script"].strip()
        else:
            rich_text = await loop.run_in_executor(None, lambda: fetch_rich_wiki_article(topic, "vi"))
            if not rich_text:
                rich_text = wiki_data.get("extract", "")

        # Gom danh sách ảnh ứng viên toàn cục (Wikipedia pageimages + thumbnail + Commons)
        wiki_search_imgs = await loop.run_in_executor(
            None, lambda: fetcher.search_wikipedia_pageimages(topic, language="vi", limit=max(max_scenes * 2, 10))
        )
        candidate_urls: List[str] = []
        if wiki_data.get("thumbnail_url"):
            candidate_urls.append(wiki_data["thumbnail_url"])
        for img in wiki_search_imgs:
            if img.url and img.url not in candidate_urls:
                candidate_urls.append(img.url)
        for img in wiki_data.get("images", []):
            u = img.get("url")
            if u and u not in candidate_urls:
                candidate_urls.append(u)

        # ── BƯỚC 2: AI Director ──
        claude_key = env_cfg.get("ANTHROPIC_API_KEY", "")
        transitions = cfg["rhythm_vfx"].get("transitions", ["flip", "slide", "wipe"])
        art_style = cfg["visuals"].get("art_style", "epic_oil_painting")
        character_anchor = cfg["visuals"].get("character_anchor", "")
        job["step_message"] = "2/4: AI Director đang thiết kế kịch bản & nhịp dựng..."
        job["step_detail"] = f"Khung {content_cfg['aspect_ratio']} • Style {art_style} • {cfg['rhythm_vfx']['bpm']} BPM"
        job["progress_pct"] = 28

        if claude_key:
            try:
                timeline = await loop.run_in_executor(
                    None,
                    lambda: direct_with_claude(
                        topic,
                        rich_text,
                        max_scenes,
                        claude_key,
                        theme,
                        env_cfg.get("CLAUDE_MODEL"),
                        art_style=art_style,
                        character_anchor=character_anchor,
                    ),
                )
            except Exception as ex:
                log.warning(f"Claude Director fallback: {ex}")
                timeline = build_fallback_timeline(
                    topic, rich_text, max_scenes, theme, transitions, art_style, character_anchor
                )
        else:
            timeline = build_fallback_timeline(
                topic, rich_text, max_scenes, theme, transitions, art_style, character_anchor
            )

        job["director_info"] = {
            "title": timeline.get("title"),
            "subtitle": timeline.get("subtitle"),
            "directed_by": timeline.get("directed_by"),
            "theme": theme,
        }

        replicate_token = env_cfg.get("REPLICATE_API_TOKEN", "")
        scenes: List[Dict[str, Any]] = []
        for idx, dir_scene in enumerate(timeline["scenes"]):
            i = idx + 1
            img_local_path = MEDIA_DIR / "images" / f"{job_id}_scene_{i}.jpg"
            scenes.append(
                {
                    "id": i,
                    "narration": dir_scene["narration"],
                    "headline": dir_scene.get("headline", f"Cảnh {i}"),
                    "year_badge": dir_scene.get("year_badge", ""),
                    "key_fact": dir_scene.get("key_fact", ""),
                    "keywords": dir_scene.get("keywords", []),
                    "layout": dir_scene.get("layout", "cinematic_split"),
                    "motion": dir_scene.get("motion", "whip_pan"),
                    "transition": dir_scene.get("transition", transitions[idx % len(transitions)]),
                    "search_query": dir_scene.get("search_query", topic),
                    "image_prompt": dir_scene.get("image_prompt", ""),
                    "image_url": None,
                    "local_image": str(img_local_path),
                    "local_audio": str(MEDIA_DIR / "audio" / f"{job_id}_scene_{i}.mp3"),
                    "audio_url": None,
                    "duration": 5.0,
                    "status": "processing",
                }
            )
        job["scenes"] = scenes

        # ── BƯỚC 3: Tạo Audio + Tải/Tạo Ảnh (Chống ảnh trống tuyệt đối) ──
        job["step_message"] = "3/4: Đang thu âm, tải ảnh & đồng bộ nhịp beat..."
        job["progress_pct"] = 45

        eleven_key = env_cfg.get("ELEVENLABS_API_KEY", "")
        voice_speed = float(cfg["audio"].get("voice_speed", 1.0))
        aspect_ratio = content_cfg.get("aspect_ratio", "16:9")
        visual_source = cfg["visuals"].get("source", "auto")
        valid_downloaded_images: List[Path] = []
        used_urls = set()

        has_ai_key = bool(
            env_cfg.get("REPLICATE_API_TOKEN")
            or env_cfg.get("HF_TOKEN")
            or env_cfg.get("POLLINATIONS_API_KEY")
        )

        for idx, sc in enumerate(scenes):
            job["step_detail"] = f"Tạo & đồng bộ style ảnh Cảnh {sc['id']}/{len(scenes)}: {sc['headline']}"
            img_local_path = Path(sc["local_image"])
            audio_path = Path(sc["local_audio"])

            if not img_local_path.exists():
                downloaded = False

                # 3a. Chỉ dùng AI drawing đồng bộ toàn bộ video nếu có API token hoặc user chọn ai_free
                if (has_ai_key and visual_source in ("auto", "flux")) or visual_source == "ai_free":
                    if sc.get("image_prompt"):
                        downloaded = await loop.run_in_executor(
                            None,
                            lambda p=sc["image_prompt"], out=img_local_path, i_idx=idx: generate_ai_image_for_scene(
                                p,
                                out,
                                env_cfg,
                                aspect_ratio=aspect_ratio,
                                seed=100 + i_idx * 37,
                                allow_free_pollinations=(visual_source == "ai_free"),
                            ),
                        )
                        if downloaded:
                            valid_downloaded_images.append(img_local_path)

                # 3b. Tìm ảnh riêng cho từng cảnh dựa trên nội dung của cảnh đó (search_query)
                if not downloaded:
                    sq = sc.get("search_query") or topic
                    scene_imgs = []
                    if sq.lower() != topic.lower():
                        scene_imgs = await loop.run_in_executor(
                            None, lambda q=sq: fetcher.search_wikipedia_pageimages(q, language="vi", limit=6)
                        )
                    scene_urls = [im.url for im in scene_imgs if im.url]
                    all_pool = [u for u in (scene_urls + candidate_urls) if u not in used_urls]
                    if not all_pool:
                        all_pool = scene_urls + candidate_urls

                    for u in all_pool:
                        try:
                            r = await loop.run_in_executor(
                                None,
                                lambda url=u: requests.get(url, timeout=12, headers={"User-Agent": WIKI_UA}),
                            )
                            ctype = r.headers.get("Content-Type", "")
                            if r.status_code == 200 and len(r.content) > 4000 and ("image" in ctype or u.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
                                img_local_path.write_bytes(r.content)
                                used_urls.add(u)
                                valid_downloaded_images.append(img_local_path)
                                downloaded = True
                                break
                        except Exception as ex:
                            log.warning(f"Image candidate failed ({u[:50]}): {ex}")
                        await asyncio.sleep(0.2)

                if not downloaded and valid_downloaded_images:
                    shutil.copy2(valid_downloaded_images[idx % len(valid_downloaded_images)], img_local_path)
                    downloaded = True

            if not img_local_path.exists() or img_local_path.stat().st_size == 0:
                _create_styled_fallback_image(img_local_path, topic, sc["id"])

            # 3c. Đồng bộ phong cách thiết kế thống nhất (Art Style) lên toàn bộ ảnh
            await loop.run_in_executor(
                None, lambda p=img_local_path: stylize_image_by_style(p, art_style)
            )

            sc["image_url"] = f"/media/images/{img_local_path.name}"

            # Tạo audio + tốc độ đọc + đo thời lượng thực tế
            await generate_speech(sc["narration"], audio_path, eleven_key, voice_speed)
            sc["audio_url"] = f"/media/audio/{audio_path.name}"
            sc["duration"] = _measure_mp3_duration(audio_path, default=5.0)

            sc["status"] = "done"
            job["progress_pct"] = 45 + int((idx + 1) / len(scenes) * 30)

        timeline["scenes"] = scenes
        job["timeline"] = {
            "config": cfg,
            "scenes": [
                {k: v for k, v in s.items() if k not in ("local_image", "local_audio")}
                for s in scenes
            ],
        }

        # ── BƯỚC 4: Render Motion Graphics (Remotion v3) ──
        final_video_path = MEDIA_DIR / "output" / f"{job_id}_final.mp4"

        if render_engine == "remotion" and (RENDERER_DIR / "node_modules" / "remotion").exists():
            job["step_message"] = "4/4: Đang render CapCut Motion VFX + Karaoke + Nhạc nền & SFX..."
            job["step_detail"] = f"Xuất {content_cfg['aspect_ratio']} @ 30fps ({cfg['rhythm_vfx']['shake_intensity']})"
            job["progress_pct"] = 82
            try:
                await loop.run_in_executor(
                    None, lambda: render_with_remotion(job_id, timeline, cfg, final_video_path)
                )
                job["rendered_by"] = f"Remotion v3 ({content_cfg['aspect_ratio']})"
            except Exception as rem_err:
                log.error(f"Remotion lỗi, fallback FFmpeg: {rem_err}")
                job["step_message"] = "4/4: Dự phòng FFmpeg Render..."
                rendered_files = []
                for sc in scenes:
                    sv = MEDIA_DIR / "scenes" / f"{job_id}_scene_{sc['id']}.mp4"
                    await loop.run_in_executor(
                        None,
                        lambda s=sc, out=sv: render_scene_video_ffmpeg(
                            Path(s["local_image"]), Path(s["local_audio"]), out, s["duration"]
                        ),
                    )
                    rendered_files.append(sv)
                await loop.run_in_executor(
                    None, lambda: concat_all_videos_ffmpeg(rendered_files, final_video_path)
                )
                job["rendered_by"] = "FFmpeg Fallback"
        else:
            job["step_message"] = "4/4: Đang render FFmpeg nhanh..."
            job["progress_pct"] = 85
            rendered_files = []
            for sc in scenes:
                sv = MEDIA_DIR / "scenes" / f"{job_id}_scene_{sc['id']}.mp4"
                await loop.run_in_executor(
                    None,
                    lambda s=sc, out=sv: render_scene_video_ffmpeg(
                        Path(s["local_image"]), Path(s["local_audio"]), out, s["duration"]
                    ),
                )
                rendered_files.append(sv)
            await loop.run_in_executor(
                None, lambda: concat_all_videos_ffmpeg(rendered_files, final_video_path)
            )
            job["rendered_by"] = "FFmpeg Fast"

        job["final_video_url"] = f"/media/output/{final_video_path.name}"
        job["step_message"] = f"🎉 Hoàn tất video ({job.get('rendered_by', 'Studio v3')})!"
        job["step_detail"] = "Đầy đủ hiệu ứng Beat, Shake, CapCut Text & SFX"
        job["progress_pct"] = 100
        job["status"] = "done"

    except Exception as e:
        log.error(f"Pipeline error: {e}", exc_info=True)
        job["status"] = "failed"
        job["error"] = str(e)


@app.post("/api/generate")
async def generate_video(req: GenerateV3Request, background_tasks: BackgroundTasks):
    cfg = deep_merge(DEFAULT_VIDEO_CONFIG, req.config or {})
    if req.topic:
        cfg["content"]["topic"] = req.topic
    if req.max_scenes:
        cfg["content"]["max_scenes"] = req.max_scenes
    if req.voice:
        cfg["audio"]["voice"] = req.voice
    if req.theme:
        cfg["color_grading"]["theme"] = req.theme
    if req.render_engine:
        cfg["visuals"]["render_engine"] = req.render_engine

    job_id = str(uuid.uuid4())[:8]
    JOBS[job_id] = {
        "id": job_id,
        "topic": cfg["content"]["topic"],
        "status": "running",
        "progress_pct": 5,
        "step_message": "Khởi động Sử Ký AI Studio v3.0...",
        "step_detail": "",
        "director_info": {},
        "scenes": [],
        "timeline": None,
        "created_at": time.time(),
    }
    background_tasks.add_task(run_pipeline, job_id, cfg)
    return {"job_id": job_id, "status": "started"}


@app.get("/api/job/{job_id}")
async def get_job_status(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    safe_scenes = [
        {k: v for k, v in sc.items() if k not in ("local_image", "local_audio")}
        for sc in job.get("scenes", [])
    ]
    return {**job, "scenes": safe_scenes}


@app.get("/api/job/{job_id}/video")
async def get_job_video(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    job = JOBS[job_id]
    return {
        "title": job.get("director_info", {}).get("title") or f"Sử Thi: {job['topic']}",
        "rendered_by": job.get("rendered_by", ""),
        "video_url": job.get("final_video_url", ""),
    }


if __name__ == "__main__":
    print("\n" + "=" * 62)
    print("🚀 Sử Ký AI (HistoriX) Studio v3.0 — Modular CapCut + Co-Pilot")
    print("🌐 Mở trình duyệt tại: http://localhost:8088")
    print("=" * 62 + "\n")
    uvicorn.run(app, host="127.0.0.1", port=8088)
