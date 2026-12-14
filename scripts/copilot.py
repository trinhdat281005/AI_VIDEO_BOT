#!/usr/bin/env python3
"""
copilot.py — Modular Video Config Schema, Presets, Chat-to-Config Co-Pilot & Reference Video Analyzer
"""

import copy
import json
import logging
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("HistoriX.CoPilot")

DEFAULT_VIDEO_CONFIG: Dict[str, Any] = {
    "preset_name": "CapCut Sử Thi Động",
    "content": {
        "topic": "Đinh Tiên Hoàng",
        "source_type": "wikipedia",  # wikipedia | custom
        "custom_script": "",
        "aspect_ratio": "16:9",  # 16:9 | 9:16 | 1:1
        "story_tone": "epic_dramatic",
        "max_scenes": 4,
    },
    "rhythm_vfx": {
        "pacing": "beat_sync",  # cinematic_slow | balanced | fast_cuts | beat_sync
        "bpm": 124,
        "beat_pump": 0.55,  # 0..1
        "shake_intensity": "beat_shake",  # none | micro_handheld | beat_shake | impact_hit
        "glitch_rgb": False,
        "flash_cut": True,
        "transitions": ["flip", "slide", "wipe", "clock_wipe"],
    },
    "color_grading": {
        "theme": "imperial_gold",  # imperial_gold | crimson_battle | ancient_jade | cyber_neon | film_vintage
        "contrast": 1.12,
        "saturation": 1.16,
        "brightness": 0.92,
        "vignette": 0.65,
        "particles": "gold_dust",  # none | gold_dust | fire_embers | film_grain | light_sweep
    },
    "audio": {
        "voice": "vi-VN-NamMinhNeural",
        "voice_speed": 1.05,  # 0.85 .. 1.35
        "bgm_preset": "epic_ambient",  # none | epic_ambient | dramatic_pulse | phonk_epic | custom
        "bgm_custom_path": "",
        "bgm_volume": 0.18,
        "auto_ducking": True,
        "sfx_whoosh": True,
        "sfx_boom": True,
        "sfx_glitch": False,
    },
    "typography": {
        "subtitle_style": "capcut_pop",  # capcut_pop | karaoke | classic_box | none
        "highlight_color": "#fbbf24",
        "text_animation": "pop_scale",  # pop_scale | slide_up | shake_emphasis
        "show_hud": True,
    },
    "visuals": {
        "source": "auto",  # auto | wikimedia | ai_free | flux
        "art_style": "epic_oil_painting",  # epic_oil_painting | dark_ink_wash | comic_historical | archival_sepia | cinematic_3d
        "character_anchor": "",
        "render_engine": "remotion",  # remotion | ffmpeg
    },
}

PRESETS: Dict[str, Dict[str, Any]] = {
    "tiktok_capcut": {
        "preset_name": "🔥 TikTok Giật Beat CapCut (9:16)",
        "content": {"aspect_ratio": "9:16", "story_tone": "fast_viral", "max_scenes": 5},
        "rhythm_vfx": {
            "pacing": "beat_sync",
            "bpm": 128,
            "beat_pump": 0.8,
            "shake_intensity": "beat_shake",
            "glitch_rgb": True,
            "flash_cut": True,
            "transitions": ["flip", "clock_wipe", "slide"],
        },
        "color_grading": {
            "theme": "crimson_battle",
            "contrast": 1.16,
            "saturation": 1.22,
            "brightness": 0.94,
            "vignette": 0.6,
            "particles": "fire_embers",
        },
        "audio": {
            "voice_speed": 1.15,
            "bgm_preset": "phonk_epic",
            "bgm_volume": 0.24,
            "sfx_whoosh": True,
            "sfx_boom": True,
            "sfx_glitch": True,
        },
        "typography": {
            "subtitle_style": "capcut_pop",
            "highlight_color": "#fbbf24",
            "text_animation": "pop_scale",
            "show_hud": True,
        },
    },
    "epic_history": {
        "preset_name": "🐉 Sử Thi Điện Ảnh (16:9)",
        "content": {"aspect_ratio": "16:9", "story_tone": "epic_dramatic", "max_scenes": 4},
        "rhythm_vfx": {
            "pacing": "balanced",
            "bpm": 108,
            "beat_pump": 0.3,
            "shake_intensity": "impact_hit",
            "glitch_rgb": False,
            "flash_cut": True,
            "transitions": ["fade", "wipe", "slide"],
        },
        "color_grading": {
            "theme": "imperial_gold",
            "contrast": 1.1,
            "saturation": 1.14,
            "brightness": 0.9,
            "vignette": 0.7,
            "particles": "gold_dust",
        },
        "audio": {
            "voice_speed": 1.0,
            "bgm_preset": "epic_ambient",
            "bgm_volume": 0.16,
            "sfx_whoosh": True,
            "sfx_boom": True,
            "sfx_glitch": False,
        },
        "typography": {
            "subtitle_style": "karaoke",
            "highlight_color": "#f59e0b",
            "text_animation": "slide_up",
            "show_hud": True,
        },
    },
    "dark_mystery": {
        "preset_name": "🕵️ Hồ Sơ Bí Ẩn (Film Vintage)",
        "content": {"aspect_ratio": "16:9", "story_tone": "mystery_documentary", "max_scenes": 5},
        "rhythm_vfx": {
            "pacing": "cinematic_slow",
            "bpm": 96,
            "beat_pump": 0.18,
            "shake_intensity": "micro_handheld",
            "glitch_rgb": False,
            "flash_cut": False,
            "transitions": ["fade", "wipe"],
        },
        "color_grading": {
            "theme": "film_vintage",
            "contrast": 1.15,
            "saturation": 0.88,
            "brightness": 0.86,
            "vignette": 0.8,
            "particles": "film_grain",
        },
        "audio": {
            "voice_speed": 0.96,
            "bgm_preset": "dramatic_pulse",
            "bgm_volume": 0.18,
            "sfx_whoosh": True,
            "sfx_boom": True,
            "sfx_glitch": False,
        },
        "typography": {
            "subtitle_style": "classic_box",
            "highlight_color": "#eab308",
            "text_animation": "slide_up",
            "show_hud": True,
        },
    },
}


def deep_merge(base: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _flatten_changes(patch: Dict[str, Any], prefix: str = "") -> List[str]:
    items: List[str] = []
    for k, v in patch.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            items.extend(_flatten_changes(v, key))
        else:
            items.append(f"{key} = {v}")
    return items


def _rule_based_chat_to_patch(message: str) -> Tuple[Dict[str, Any], str]:
    """Dịch câu chat tự nhiên tiếng Việt thành config_patch chính xác."""
    m = message.lower()
    patch: Dict[str, Any] = {}
    notes: List[str] = []

    def set_p(section: str, key: str, val: Any, desc: str):
        patch.setdefault(section, {})[key] = val
        notes.append(desc)

    # 1. Tỷ lệ khung hình
    if any(w in m for w in ("9:16", "dọc", "tiktok", "shorts", "reels")):
        set_p("content", "aspect_ratio", "9:16", "Khung hình dọc 9:16")
    elif any(w in m for w in ("1:1", "vuông")):
        set_p("content", "aspect_ratio", "1:1", "Khung hình vuông 1:1")
    elif any(w in m for w in ("16:9", "ngang", "youtube")):
        set_p("content", "aspect_ratio", "16:9", "Khung hình ngang 16:9")

    # 2. Số cảnh
    sc_match = re.search(r"(\d+)\s*cảnh", m)
    if sc_match:
        cnt = max(2, min(15, int(sc_match.group(1))))
        set_p("content", "max_scenes", cnt, f"Số cảnh: {cnt}")

    # 3. BPM
    bpm_match = re.search(r"(\d{2,3})\s*bpm", m)
    if bpm_match:
        bpm_val = max(70, min(180, int(bpm_match.group(1))))
        set_p("rhythm_vfx", "bpm", bpm_val, f"Nhịp {bpm_val} BPM")

    # 4. Giật giật / Rung / CapCut
    if any(w in m for w in ("tắt rung", "không rung", "êm", "nhẹ nhàng")):
        set_p("rhythm_vfx", "shake_intensity", "none", "Tắt rung máy")
        set_p("rhythm_vfx", "beat_pump", 0.1, "Giảm nảy beat")
    elif any(w in m for w in ("giật mạnh", "rung mạnh", "giật giật", "capcut", "theo beat", "nhịp beat")):
        set_p("rhythm_vfx", "pacing", "beat_sync", "Nhịp Beat Sync")
        set_p("rhythm_vfx", "shake_intensity", "beat_shake", "Rung giật theo beat")
        set_p("rhythm_vfx", "beat_pump", 0.78, "Ảnh nảy beat 78%")
        set_p("rhythm_vfx", "flash_cut", True, "Bật chớp Flash Cut")
        set_p("rhythm_vfx", "transitions", ["flip", "clock_wipe", "slide"], "Chuyển cảnh Flip/Clock/Slide")
    elif "cầm tay" in m or "rung nhẹ" in m:
        set_p("rhythm_vfx", "shake_intensity", "micro_handheld", "Rung cầm tay nhẹ")

    if "glitch" in m or "nhiễu" in m or "tách màu" in m:
        off = any(w in m for w in ("tắt glitch", "bỏ glitch", "không glitch"))
        set_p("rhythm_vfx", "glitch_rgb", not off, "Tắt RGB Glitch" if off else "Bật RGB Glitch")
        set_p("audio", "sfx_glitch", not off, "SFX Glitch")

    if "flash" in m or "chớp" in m:
        off = any(w in m for w in ("tắt chớp", "tắt flash", "bỏ flash"))
        set_p("rhythm_vfx", "flash_cut", not off, "Tắt Flash Cut" if off else "Bật Flash Cut")

    # 5. Màu sắc & Theme
    if any(w in m for w in ("đỏ", "chiến trận", "huyết")):
        set_p("color_grading", "theme", "crimson_battle", "Tông Đỏ Huyết Chiến")
    elif any(w in m for w in ("vàng", "hoàng kim")):
        set_p("color_grading", "theme", "imperial_gold", "Tông Vàng Hoàng Kim")
    elif any(w in m for w in ("ngọc", "xanh lá", "trầm")):
        set_p("color_grading", "theme", "ancient_jade", "Tông Ngọc Cổ Đại")
    elif any(w in m for w in ("neon", "cyber", "xanh dương")):
        set_p("color_grading", "theme", "cyber_neon", "Tông Cyber Neon")
    elif any(w in m for w in ("cổ điển", "vintage", "phim cũ")):
        set_p("color_grading", "theme", "film_vintage", "Tông Phim Nhựa Vintage")

    # 6. Particles VFX
    if any(w in m for w in ("tàn lửa", "lửa bay", "đom đóm")):
        set_p("color_grading", "particles", "fire_embers", "Hiệu ứng tàn lửa bay")
    elif "bụi vàng" in m:
        set_p("color_grading", "particles", "gold_dust", "Hiệu ứng bụi vàng")
    elif "grain" in m or "nhiễu hạt" in m:
        set_p("color_grading", "particles", "film_grain", "Hiệu ứng Film Grain")
    elif "ánh sáng" in m or "quét" in m:
        set_p("color_grading", "particles", "light_sweep", "Ánh sáng quét ngang")

    # 7. Phụ đề & chữ
    if any(w in m for w in ("tắt phụ đề", "bỏ chữ", "ẩn phụ đề")):
        set_p("typography", "subtitle_style", "none", "Ẩn phụ đề")
    elif any(w in m for w in ("chữ to", "chữ nảy", "capcut", "bật nảy")):
        set_p("typography", "subtitle_style", "capcut_pop", "Phụ đề CapCut Pop nảy to")
        set_p("typography", "text_animation", "pop_scale", "Chữ nảy Pop Scale")
    elif "karaoke" in m:
        set_p("typography", "subtitle_style", "karaoke", "Phụ đề Karaoke")

    # 8. Âm thanh & tốc độ
    if any(w in m for w in ("đọc nhanh", "nhanh hơn", "1.15", "1.2")):
        set_p("audio", "voice_speed", 1.15, "Tốc độ giọng 1.15x")
    elif any(w in m for w in ("đọc chậm", "chậm lại", "0.9")):
        set_p("audio", "voice_speed", 0.92, "Tốc độ giọng 0.92x")

    if any(w in m for w in ("phonk", "nhạc giật", "nhạc mạnh", "beat mạnh")):
        set_p("audio", "bgm_preset", "phonk_epic", "Nhạc nền Beat Phonk")
    elif "kịch tính" in m:
        set_p("audio", "bgm_preset", "dramatic_pulse", "Nhạc nền Kịch Tính")
    elif "sử thi" in m or "nhẹ nhàng" in m:
        set_p("audio", "bgm_preset", "epic_ambient", "Nhạc nền Sử Thi")

    # 9. Phong cách thiết kế ảnh (Art Style)
    if any(w in m for w in ("thủy mặc", "mực tàu", "tranh mực", "cổ trang")):
        set_p("visuals", "art_style", "dark_ink_wash", "Phong cách Thủy Mặc Á Đông")
    elif any(w in m for w in ("truyện tranh", "comic", "anime", "hoạt hình")):
        set_p("visuals", "art_style", "comic_historical", "Phong cách Truyện Tranh Sử Việt")
    elif any(w in m for w in ("tư liệu", "ảnh cũ", "sepia", "hoài cổ")):
        set_p("visuals", "art_style", "archival_sepia", "Phong cách Phim Tư Liệu Cổ")
    elif any(w in m for w in ("3d", "unreal", "điện ảnh 3d")):
        set_p("visuals", "art_style", "cinematic_3d", "Phong cách Điện Ảnh 3D")
    elif any(w in m for w in ("sơn dầu", "oil painting", "hội họa")):
        set_p("visuals", "art_style", "epic_oil_painting", "Phong cách Tranh Sơn Dầu Sử Thi")

    if not notes:
        return {}, (
            "Tôi chưa nhận ra thông số cụ thể nào trong câu vừa rồi. "
            "Bạn thử nói rõ hơn nhé, ví dụ: *'Cho khung dọc 9:16, edit giật mạnh theo beat 128 BPM, bật glitch, chữ CapCut màu đỏ chiến trận'*."
        )

    reply = "Đã cập nhật trực tiếp vào bảng cấu hình: " + ", ".join(notes) + "."
    return patch, reply


def chat_to_config(
    message: str,
    current_config: Dict[str, Any],
    claude_api_key: str = "",
    claude_model: Optional[str] = None,
) -> Dict[str, Any]:
    """Dùng Claude AI (nếu có key) hoặc parser thông minh để chuyển chat thành config_patch."""
    patch: Dict[str, Any] = {}
    reply = ""

    if claude_api_key:
        try:
            import anthropic

            system = """Bạn là Trợ lý Cấu Hình Video Studio (Co-Pilot).
Người dùng sẽ chat mô tả phong cách video họ muốn (VD: giật giật như CapCut, đổi màu, đổi tốc độ, tỷ lệ dọc/ngang, v.v.).
Dựa trên current_config hiện tại, hãy trả về DUY NHẤT JSON:
{
  "reply": "Câu trả lời ngắn gọn bằng tiếng Việt xác nhận đã chỉnh gì",
  "config_patch": { ...chỉ chứa các field cần thay đổi đúng theo cấu trúc current_config... }
}
Các giá trị hợp lệ:
- content.aspect_ratio: "16:9" | "9:16" | "1:1"
- rhythm_vfx.pacing: "cinematic_slow" | "balanced" | "fast_cuts" | "beat_sync"
- rhythm_vfx.bpm: số 70-180
- rhythm_vfx.beat_pump: 0.0 - 1.0
- rhythm_vfx.shake_intensity: "none" | "micro_handheld" | "beat_shake" | "impact_hit"
- rhythm_vfx.glitch_rgb: boolean
- rhythm_vfx.flash_cut: boolean
- rhythm_vfx.transitions: array trong ["fade","slide","wipe","flip","clock_wipe"]
- color_grading.theme: "imperial_gold" | "crimson_battle" | "ancient_jade" | "cyber_neon" | "film_vintage"
- color_grading.particles: "none" | "gold_dust" | "fire_embers" | "film_grain" | "light_sweep"
- audio.voice_speed: 0.85 - 1.35
- audio.bgm_preset: "none" | "epic_ambient" | "dramatic_pulse" | "phonk_epic"
- typography.subtitle_style: "capcut_pop" | "karaoke" | "classic_box" | "none"
- typography.highlight_color: hex color
- typography.text_animation: "pop_scale" | "slide_up" | "shake_emphasis"
- visuals.art_style: "epic_oil_painting" | "dark_ink_wash" | "comic_historical" | "archival_sepia" | "cinematic_3d" """

            client = anthropic.Anthropic(api_key=claude_api_key)
            resp = client.messages.create(
                model=claude_model or "claude-3-5-sonnet-20241022",
                max_tokens=1024,
                system=system,
                messages=[
                    {
                        "role": "user",
                        "content": f"current_config:\n{json.dumps(current_config, ensure_ascii=False)}\n\nYêu cầu của user: {message}",
                    }
                ],
            )
            raw = resp.content[0].text.strip()
            m = re.search(r"\{[\s\S]*\}", raw)
            if m:
                parsed = json.loads(m.group(0))
                patch = parsed.get("config_patch", {}) or {}
                reply = parsed.get("reply", "")
        except Exception as ex:
            log.warning(f"Claude CoPilot fallback to rule parser: {ex}")

    if not patch and not reply:
        patch, reply = _rule_based_chat_to_patch(message)

    updated = deep_merge(current_config, patch)
    return {
        "reply": reply,
        "config_patch": patch,
        "updated_config": updated,
        "changed_fields": _flatten_changes(patch),
    }


def analyze_reference_video(video_path: Path, ffmpeg_exe: str) -> Dict[str, Any]:
    """
    Phân tích video mẫu (.mp4/.mov) bằng FFmpeg để đo tỷ lệ khung hình, thời lượng,
    số lần chuyển cảnh (cut pacing) -> tự động đề xuất config_patch.
    """
    cmd_info = [ffmpeg_exe, "-i", str(video_path)]
    proc = subprocess.run(cmd_info, capture_output=True, text=True, encoding="utf-8", errors="replace")
    stderr = proc.stderr or ""

    # Đọc width x height
    width, height = 1920, 1080
    res_match = re.search(r"(\d{3,4})x(\d{3,4})", stderr)
    if res_match:
        width, height = int(res_match.group(1)), int(res_match.group(2))

    # Đọc duration
    duration = 15.0
    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    if dur_match:
        h, m, s = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
        duration = max(h * 3600 + m * 60 + s, 1.0)

    # Đếm số chuyển cảnh (scene detection filter của FFmpeg)
    cmd_cuts = [
        ffmpeg_exe,
        "-i", str(video_path),
        "-vf", "select='gt(scene,0.3)',showinfo",
        "-f", "null",
        "-",
    ]
    cuts_proc = subprocess.run(
        cmd_cuts, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45
    )
    cuts = len(re.findall(r"pts_time:", cuts_proc.stderr or ""))
    avg_cut_sec = round(duration / max(cuts + 1, 1), 2)

    aspect = "9:16" if height > width else ("1:1" if abs(width - height) < 40 else "16:9")

    if avg_cut_sec <= 2.8:
        pacing = "beat_sync"
        bpm = 132
        shake = "beat_shake"
        pump = 0.78
        sub_style = "capcut_pop"
        glitch = True
    elif avg_cut_sec <= 5.0:
        pacing = "fast_cuts"
        bpm = 120
        shake = "impact_hit"
        pump = 0.5
        sub_style = "capcut_pop"
        glitch = False
    else:
        pacing = "balanced"
        bpm = 104
        shake = "micro_handheld"
        pump = 0.25
        sub_style = "karaoke"
        glitch = False

    patch = {
        "content": {"aspect_ratio": aspect},
        "rhythm_vfx": {
            "pacing": pacing,
            "bpm": bpm,
            "beat_pump": pump,
            "shake_intensity": shake,
            "glitch_rgb": glitch,
            "flash_cut": avg_cut_sec <= 4.0,
        },
        "typography": {"subtitle_style": sub_style},
    }

    summary = (
        f"Phân tích video mẫu ({width}x{height}, dài {duration:.1f}s): "
        f"phát hiện {cuts} điểm cắt cảnh (trung bình {avg_cut_sec}s/cảnh). "
        f"Đã tự động cấu hình khung {aspect}, nhịp {pacing} ({bpm} BPM), phụ đề {sub_style}."
    )
    return {
        "metrics": {
            "width": width,
            "height": height,
            "duration_sec": round(duration, 2),
            "scene_cuts": cuts,
            "avg_cut_sec": avg_cut_sec,
            "aspect_ratio": aspect,
        },
        "config_patch": patch,
        "summary": summary,
    }
