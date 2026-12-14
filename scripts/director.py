#!/usr/bin/env python3
"""
director.py — AI Video Director (Claude AI + Smart Fallback + Flux Image)
Tạo Timeline JSON chỉ đạo dựng phim (bố cục, chuyển động, chuyển cảnh, từ khóa karaoke).
"""

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

log = logging.getLogger("HistoriX.Director")

LAYOUT_ROTATION = ["hero_title", "cinematic_split", "full_ken_burns", "quote_focus"]
MOTION_ROTATION = ["whip_pan", "zoom_in", "pan_right", "zoom_out", "pan_left"]
TRANSITION_ROTATION = ["flip", "slide", "wipe", "clock_wipe", "fade"]

ART_STYLE_PROMPTS: Dict[str, str] = {
    "epic_oil_painting": "classical epic oil painting, Rembrandt chiaroscuro lighting, rich warm gold and obsidian palette, visible expressive brushstrokes, museum masterpiece",
    "dark_ink_wash": "traditional East Asian ink wash painting on aged rice paper, dramatic sumi-e brushstrokes, misty ink silhouettes, subtle crimson seal accent",
    "comic_historical": "stylized Vietnamese historical graphic novel illustration, bold clean ink linework, dramatic cel-shaded lighting, rich cinematic colors",
    "archival_sepia": "authentic archival historical documentary photography, warm sepia silver-gelatin tone, soft film grain, atmospheric depth",
    "cinematic_3d": "stylized 3D Unreal Engine 5 cinematic render, volumetric god rays, teal and amber color grading, ultra detailed historical environment",
}


def read_env_config(base_dir: Path) -> Dict[str, str]:
    """Đọc động các biến từ .env (ưu tiên .env để UI cập nhật có hiệu lực ngay)."""
    cfg: Dict[str, str] = {}
    for k in (
        "ANTHROPIC_API_KEY",
        "ELEVENLABS_API_KEY",
        "REPLICATE_API_TOKEN",
        "HF_TOKEN",
        "POLLINATIONS_API_KEY",
        "CLAUDE_MODEL",
    ):
        if os.environ.get(k):
            cfg[k] = os.environ[k]

    env_file = base_dir / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                cfg[k.strip()] = v
    return cfg


def fetch_rich_wiki_article(topic: str, language: str = "vi") -> str:
    """Lấy nội dung đầy đủ nhiều đoạn từ Wikipedia API để AI có tư liệu sâu."""
    api_url = f"https://{language}.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "prop": "extracts",
        "explaintext": "1",
        "exsectionformat": "plain",
        "titles": topic,
        "redirects": "1",
        "format": "json",
        "utf8": "1",
    }
    try:
        resp = requests.get(
            api_url,
            params=params,
            timeout=15,
            headers={"User-Agent": "HistoriXStudio/2.0 (contact@example.com)"},
        )
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
        for page_data in pages.values():
            extract = page_data.get("extract", "").strip()
            if extract:
                return extract
    except Exception as ex:
        log.warning(f"Không lấy được bài Wikipedia chi tiết: {ex}")
    return ""


def _extract_year_badge(text: str, index: int, total: int) -> str:
    """Trích năm hoặc giai đoạn lịch sử từ đoạn văn để gắn badge điện ảnh."""
    m = re.search(r"(?:năm\s+)?(\d{3,4})\b", text, re.IGNORECASE)
    if m:
        return f"NĂM {m.group(1)}"
    if index == 0:
        return "MỞ ĐẦU SỬ THI"
    if index == total - 1:
        return "DẤU ẤN MUÔN ĐỜI"
    return f"CHƯƠNG {index + 1:02d}"


def _clean_wiki_sentence(sentence: str) -> str:
    """Làm sạch ký tự chú thích Wikipedia ([1], chữ Hán trong ngoặc) để TTS đọc tự nhiên."""
    s = re.sub(r"\[[^\]]*\]", "", sentence)
    s = re.sub(r"\([^)]*(?:chữ Hán|Hán tự|phiên âm|sinh|mất|[一-龥])[^)]*\)", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\(\s*\)+", "", s)
    s = re.sub(r"\)+", "", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _make_headline(sentence: str, topic: str, index: int) -> str:
    """Tạo tiêu đề ngắn gọn súc tích cho khung cảnh."""
    if index == 0:
        return topic.upper()
    cleaned = re.sub(
        r"^(?:Ông|Bà|Người|Sau đó|Tuy nhiên|Khi ấy)[,\s]+(?:là\s+)?",
        "",
        sentence,
        flags=re.IGNORECASE,
    )
    words = [w.strip(",.;:()\"'") for w in cleaned.split() if w.strip(",.;:()\"'")]
    if len(words) >= 4:
        res = " ".join(words[:6]).rstrip(",.;:")
        return res[0].upper() + res[1:]
    return f"{topic} — Hồi {index + 1}"


def _extract_keywords(sentence: str, topic: str) -> List[str]:
    """Chọn 2-4 từ khóa nổi bật (tên riêng, con số) để tô vàng trên phụ đề karaoke."""
    kws: List[str] = []
    for part in topic.split():
        if len(part) > 2:
            kws.append(part)
    nums = re.findall(r"\b\d{2,4}\b", sentence)
    kws.extend(nums[:2])
    caps = re.findall(r"\b[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯ][a-zàáâãèéêìíòóôõùúăđĩũơư]{2,}\b", sentence)
    for c in caps:
        if c not in kws:
            kws.append(c)
        if len(kws) >= 5:
            break
    return kws[:5]


def _build_scene_image_prompt(
    narration: str,
    topic: str,
    index: int,
    art_style: str = "epic_oil_painting",
    character_anchor: str = "",
) -> str:
    """Chuyển ngữ nghĩa đoạn lời dẫn tiếng Việt thành prompt minh họa đồng bộ 1 phong cách duy nhất."""
    m = narration.lower()
    visuals: List[str] = []

    rules = [
        (("loạn", "sứ quân", "đánh dẹp", "chiến", "quân", "trận", "khởi nghĩa", "đánh bại"),
         "epic medieval Vietnamese battlefield with ancient warriors, red war banners, spears, dramatic smoke and fire"),
        (("hoàng đế", "vua", "lên ngôi", "triều", "phong kiến", "ngai vàng", "cung điện"),
         "majestic Vietnamese emperor in golden dragon robe sitting on an ornate imperial throne inside a grand wooden palace"),
        (("hoa lư", "kinh đô", "thành", "đại cồ việt", "đại việt", "đất nước", "nước"),
         "panoramic view of ancient Vietnamese royal citadel Hoa Lu surrounded by misty limestone karst mountains and river"),
        (("độc lập", "thống nhất", "bắc thuộc", "tự chủ", "chiến thắng", "mở đầu"),
         "triumphant ancient Vietnamese army raising golden banners on mountain pass at dramatic golden sunrise"),
        (("đền", "thờ", "miếu", "di tích", "lăng", "tượng"),
         "solemn ancient Vietnamese imperial temple courtyard with stone dragons, incense smoke, and warm lantern light"),
        (("sông", "thuyền", "bạch đằng", "biển", "thủy"),
         "ancient Vietnamese wooden warships sailing on misty river with sharpened wooden stakes, dramatic storm clouds"),
        (("dân", "nông", "làng", "kinh tế", "xây dựng", "chính quyền"),
         "vibrant ancient Vietnamese village and rice terraces with traditional communal house at sunset"),
    ]
    for kws, desc in rules:
        if any(k in m for k in kws):
            visuals.append(desc)

    if not visuals:
        angles = [
            "wide establishing shot of ancient Vietnamese imperial landscape at golden hour",
            "dramatic close-up portrait of ancient Vietnamese historical figure in traditional royal attire",
            "atmospheric ancient Vietnamese court assembly with scrolls and candlelight",
            "scenic ancient Vietnamese stone fortress and misty mountains at twilight",
        ]
        visuals.append(angles[index % len(angles)])

    style_desc = ART_STYLE_PROMPTS.get(art_style, ART_STYLE_PROMPTS["epic_oil_painting"])
    anchor_part = f", featuring {character_anchor.strip()}" if character_anchor.strip() else ""
    return f"{', '.join(visuals[:2])}, subject: {topic}{anchor_part}, {style_desc}, no text, no watermark"


def _build_scene_search_query(narration: str, topic: str, index: int) -> str:
    """Tạo truy vấn tìm ảnh bám sát nội dung riêng của từng cảnh."""
    m = narration.lower()
    if any(k in m for k in ("12 sứ quân", "loạn")):
        return f"Loạn 12 sứ quân {topic}"
    if any(k in m for k in ("hoa lư", "kinh đô")):
        return "Cố đô Hoa Lư"
    if any(k in m for k in ("đại cồ việt", "quân chủ", "tự chủ", "nhà nước")):
        return "Đại Cồ Việt Nhà Đinh"
    if any(k in m for k in ("đền", "lễ hội", "di tích")):
        return f"Đền thờ {topic}"
    if any(k in m for k in ("triều đại", "nhà đinh", "hoàng đế")):
        return f"Nhà Đinh {topic}"
    kws = _extract_keywords(narration, topic)
    extra = " ".join(k for k in kws if k.lower() not in topic.lower())
    return f"{topic} {extra}".strip() if extra else topic


def build_fallback_timeline(
    topic: str,
    rich_text: str,
    max_scenes: int,
    theme: str = "imperial_gold",
    transitions: Optional[List[str]] = None,
    art_style: str = "epic_oil_painting",
    character_anchor: str = "",
) -> Dict[str, Any]:
    """Tạo Timeline dựng phim đa dạng bố cục & chuyển động khi chưa gắn Claude API key."""
    active_transitions = [t for t in (transitions or TRANSITION_ROTATION) if t in TRANSITION_ROTATION] or TRANSITION_ROTATION
    clean_text = re.sub(r"\s+", " ", rich_text).strip()
    raw_sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", clean_text)
        if len(s.strip()) >= 25 and not s.strip().startswith("==")
    ]
    if not raw_sentences:
        raw_sentences = [
            f"Trong dòng chảy lịch sử hào hùng của dân tộc, {topic} đã để lại dấu ấn không thể phai mờ.",
            f"Những chiến công và bản lĩnh của {topic} đã mở ra bước ngoặt quan trọng cho non sông đất nước.",
            f"Tên tuổi của {topic} mãi mãi được sử sách lưu danh và hậu thế tôn vinh qua ngàn đời.",
        ]

    scenes: List[Dict[str, Any]] = []
    for i in range(max_scenes):
        raw_sent = raw_sentences[i % len(raw_sentences)]
        year_badge = _extract_year_badge(raw_sent, i, max_scenes)
        sent = _clean_wiki_sentence(raw_sent)

        # Nếu câu quá dài (> 40 từ), tách theo dấu phẩy/chấm phẩy thay vì cắt ngang từ
        words = sent.split()
        if len(words) > 40:
            clauses = [c.strip() for c in re.split(r"[;]", sent) if len(c.strip()) > 20]
            if clauses:
                sent = clauses[0].rstrip(",;:") + "."

        if i == 0:
            layout = "hero_title"
        elif i == max_scenes - 1 and max_scenes >= 3:
            layout = "quote_focus"
        else:
            layout = "cinematic_split" if i % 2 == 1 else "full_ken_burns"

        scenes.append(
            {
                "id": i + 1,
                "narration": sent,
                "headline": _make_headline(sent, topic, i),
                "year_badge": year_badge,
                "key_fact": sent if len(sent) <= 135 else sent[:132].rsplit(" ", 1)[0] + "...",
                "keywords": _extract_keywords(sent, topic),
                "layout": layout,
                "motion": MOTION_ROTATION[i % len(MOTION_ROTATION)],
                "transition": active_transitions[i % len(active_transitions)],
                "search_query": _build_scene_search_query(sent, topic, i),
                "image_prompt": _build_scene_image_prompt(sent, topic, i, art_style, character_anchor),
            }
        )

    return {
        "title": f"Sử Thi: {topic}",
        "subtitle": "Biên niên sử Việt Nam",
        "topic": topic,
        "theme": theme,
        "directed_by": "Smart Historical Director",
        "scenes": scenes,
    }


def direct_with_claude(
    topic: str,
    rich_text: str,
    max_scenes: int,
    api_key: str,
    theme: str = "imperial_gold",
    model: Optional[str] = None,
    art_style: str = "epic_oil_painting",
    character_anchor: str = "",
) -> Dict[str, Any]:
    """
    Dùng Claude AI làm Đạo diễn dựng phim: viết lời dẫn truyền cảm + chỉ đạo layout/motion/transition.
    """
    import anthropic

    style_desc = ART_STYLE_PROMPTS.get(art_style, ART_STYLE_PROMPTS["epic_oil_painting"])
    anchor_note = f" Nhân vật/bối cảnh xuyên suốt: {character_anchor}." if character_anchor else ""

    system_prompt = f"""Bạn là Đạo diễn phim tài liệu lịch sử & AI Video Editor chuyên nghiệp (phong cách Sử Thi Điện Ảnh).
Nhiệm vụ: Từ tư liệu Wikipedia, hãy biên kịch và chỉ đạo dựng một video {max_scenes} cảnh thật lôi cuốn, KHÔNG khô khan.
QUAN TRỌNG VỀ THỐNG NHẤT HÌNH ẢNH: Mọi `image_prompt` của tất cả các cảnh PHẢI tuân thủ cùng 1 phong cách thiết kế: "{style_desc}".{anchor_note}

Yêu cầu trả về DUY NHẤT một JSON object hợp lệ (không markdown, không giải thích) theo cấu trúc:
{{
  "title": "Tiêu đề sử thi ngắn gọn (< 60 ký tự)",
  "subtitle": "Phụ đề ngắn (< 40 ký tự)",
  "theme": "{theme}",
  "scenes": [
    {{
      "id": 1,
      "narration": "Lời bình tiếng Việt truyền cảm, súc tích 18-28 từ. Cảnh 1 phải có câu Hook gây tò mò.",
      "headline": "Tiêu đề ngắn hiện trên màn hình (3-6 từ)",
      "year_badge": "Mốc thời gian hoặc nhãn ngắn (VD: NĂM 968 SCN, MỞ ĐẦU)",
      "key_fact": "Một câu tóm tắt điểm nhấn hiển thị trong khung thông tin (10-18 từ)",
      "keywords": ["từ khóa 1", "từ khóa 2", "từ khóa 3"],
      "layout": "hero_title | cinematic_split | full_ken_burns | quote_focus",
      "motion": "zoom_in | zoom_out | pan_left | pan_right | whip_pan",
      "transition": "fade | slide | wipe | flip | clock_wipe",
      "image_prompt": "Detailed English visual prompt for cinematic historical illustration"
    }}
  ]
}}

Quy tắc đạo diễn:
- Cảnh 1 LUÔN dùng layout "hero_title".
- Các cảnh giữa xen kẽ "cinematic_split" và "full_ken_burns", xen kẽ motion khác nhau để video sinh động.
- Cảnh cuối (nếu >= 3 cảnh) nên dùng "quote_focus" để kết đọng.
- Tạo đúng {max_scenes} cảnh."""

    user_prompt = (
        f"Chủ đề: {topic}\n\n"
        f"Tư liệu Wikipedia:\n{rich_text[:5000]}\n\n"
        f"Hãy biên tập và đạo diễn đúng {max_scenes} cảnh."
    )

    client = anthropic.Anthropic(api_key=api_key)
    chosen_model = model or "claude-3-5-sonnet-20241022"
    message = client.messages.create(
        model=chosen_model,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )

    raw = message.content[0].text.strip()
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        raise ValueError("Claude không trả về JSON hợp lệ.")

    data = json.loads(match.group(0))
    scenes = data.get("scenes", [])[:max_scenes]
    for idx, sc in enumerate(scenes):
        sc["id"] = idx + 1
        if sc.get("layout") not in LAYOUT_ROTATION:
            sc["layout"] = LAYOUT_ROTATION[idx % len(LAYOUT_ROTATION)]
        if sc.get("motion") not in MOTION_ROTATION:
            sc["motion"] = MOTION_ROTATION[idx % len(MOTION_ROTATION)]
        if sc.get("transition") not in TRANSITION_ROTATION:
            sc["transition"] = TRANSITION_ROTATION[idx % len(TRANSITION_ROTATION)]
        if not sc.get("search_query"):
            sc["search_query"] = _build_scene_search_query(sc.get("narration", ""), topic, idx)

    return {
        "title": data.get("title", f"Sử Thi: {topic}"),
        "subtitle": data.get("subtitle", "Lịch sử Việt Nam"),
        "topic": topic,
        "theme": data.get("theme", theme),
        "directed_by": f"Claude AI ({chosen_model})",
        "scenes": scenes,
    }


def generate_flux_image(
    prompt: str,
    output_path: Path,
    replicate_token: str,
    aspect_ratio: str = "16:9",
) -> bool:
    """Tạo ảnh minh họa AI bằng Replicate Flux Schnell nếu user đã cấu hình REPLICATE_API_TOKEN."""
    if not replicate_token:
        return False

    url = "https://api.replicate.com/v1/models/black-forest-labs/flux-schnell/predictions"
    headers = {
        "Authorization": f"Bearer {replicate_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "input": {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio if aspect_ratio in ("16:9", "9:16", "1:1") else "16:9",
            "output_format": "jpg",
            "num_inference_steps": 4,
        }
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=20)
        resp.raise_for_status()
        pred = resp.json()
        poll_url = pred.get("urls", {}).get("get")
        if not poll_url:
            return False

        for _ in range(30):
            time.sleep(1.5)
            p_resp = requests.get(poll_url, headers=headers, timeout=15)
            p_data = p_resp.json()
            status = p_data.get("status")
            if status == "succeeded":
                out = p_data.get("output")
                img_url = out[0] if isinstance(out, list) and out else out
                if img_url:
                    img_bytes = requests.get(img_url, timeout=20).content
                    if len(img_bytes) > 2000:
                        output_path.write_bytes(img_bytes)
                        return True
                return False
            if status in ("failed", "canceled"):
                return False
    except Exception as ex:
        log.warning(f"Flux image generation fallback: {ex}")
    return False


def generate_hf_flux_image(prompt: str, output_path: Path, hf_token: str) -> bool:
    """Tạo ảnh AI miễn phí bằng HuggingFace Inference API (FLUX.1-schnell) khi có HF_TOKEN."""
    if not hf_token:
        return False
    url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
    headers = {"Authorization": f"Bearer {hf_token}", "Content-Type": "application/json"}
    try:
        resp = requests.post(url, headers=headers, json={"inputs": prompt}, timeout=45)
        if resp.status_code == 200 and len(resp.content) > 3000 and "image" in resp.headers.get("Content-Type", "image"):
            output_path.write_bytes(resp.content)
            return True
        log.warning(f"HF Flux status {resp.status_code}: {resp.text[:180]}")
    except Exception as ex:
        log.warning(f"HF Flux error: {ex}")
    return False


def generate_pollinations_image(
    prompt: str,
    output_path: Path,
    api_key: str = "",
    aspect_ratio: str = "16:9",
    seed: int = 42,
) -> bool:
    """Tạo ảnh AI qua Pollinations (dùng API key nếu có, hoặc 1 ảnh miễn phí)."""
    import urllib.parse

    w, h = (768, 1344) if aspect_ratio == "9:16" else ((1024, 1024) if aspect_ratio == "1:1" else (1280, 720))
    encoded = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={w}&height={h}&nologo=true&seed={seed}"
    headers = {"User-Agent": "Mozilla/5.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        resp = requests.get(url, headers=headers, timeout=45)
        if resp.status_code == 200 and "image" in resp.headers.get("Content-Type", "") and len(resp.content) > 4000:
            output_path.write_bytes(resp.content)
            return True
        log.warning(f"Pollinations status {resp.status_code}")
    except Exception as ex:
        log.warning(f"Pollinations error: {ex}")
    return False


def generate_ai_image_for_scene(
    prompt: str,
    output_path: Path,
    env_cfg: Dict[str, str],
    aspect_ratio: str = "16:9",
    seed: int = 42,
    allow_free_pollinations: bool = False,
) -> bool:
    """Thử các provider tạo ảnh AI theo prompt mô tả cảnh."""
    if env_cfg.get("REPLICATE_API_TOKEN"):
        if generate_flux_image(prompt, output_path, env_cfg["REPLICATE_API_TOKEN"], aspect_ratio):
            return True
    if env_cfg.get("HF_TOKEN"):
        if generate_hf_flux_image(prompt, output_path, env_cfg["HF_TOKEN"]):
            return True
    if env_cfg.get("POLLINATIONS_API_KEY") or allow_free_pollinations:
        if generate_pollinations_image(
            prompt, output_path, env_cfg.get("POLLINATIONS_API_KEY", ""), aspect_ratio, seed
        ):
            return True
    return False


def stylize_image_by_style(image_path: Path, art_style: str = "epic_oil_painting") -> None:
    """
    Đồng bộ hóa mọi ảnh cảnh quay về CÙNG 1 phong cách thiết kế (Art Style) thống nhất
    (ánh sáng, bảng màu, nét hội họa/mực/truyện tranh/tư liệu và vignette tối viền).
    """
    try:
        from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

        img = Image.open(image_path).convert("RGB")
        # Giới hạn kích thước vừa đẹp HD để xử lý nhanh
        img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)

        if art_style == "dark_ink_wash":
            gray = ImageOps.grayscale(img)
            # Nhuộm tông giấy dó ngả vàng nhẹ + mực tàu đậm
            styled = ImageOps.colorize(gray, black="#101218", white="#e7dcc8")
            edges = ImageOps.invert(gray.filter(ImageFilter.FIND_EDGES)).convert("RGB")
            styled = ImageChops.multiply(styled, ImageEnhance.Contrast(edges).enhance(1.5))
            styled = ImageEnhance.Contrast(styled).enhance(1.22)
        elif art_style == "archival_sepia":
            gray = ImageOps.grayscale(img)
            styled = ImageOps.colorize(gray, black="#18110c", white="#e8d2b0")
            styled = ImageEnhance.Contrast(styled).enhance(1.25)
            styled = ImageEnhance.Brightness(styled).enhance(0.94)
        elif art_style == "comic_historical":
            smooth = img.filter(ImageFilter.SMOOTH_MORE)
            poster = ImageOps.posterize(smooth, 4)
            edges = ImageOps.invert(ImageOps.grayscale(img).filter(ImageFilter.CONTOUR)).convert("RGB")
            styled = ImageChops.multiply(poster, edges)
            styled = ImageEnhance.Color(styled).enhance(1.32)
            styled = ImageEnhance.Contrast(styled).enhance(1.18)
        elif art_style == "cinematic_3d":
            styled = ImageEnhance.Contrast(img).enhance(1.18)
            styled = ImageEnhance.Color(styled).enhance(1.25)
            # Đẩy nhẹ tông hổ phách-xanh điện ảnh
            r, g, b = styled.split()
            r = r.point(lambda p: min(255, int(p * 1.06)))
            b = b.point(lambda p: min(255, int(p * 1.05)))
            styled = Image.merge("RGB", (r, g, b))
        else:
            # epic_oil_painting: Sơn dầu sử thi ấm vàng, chiều sâu tối sang trọng
            painterly = img.filter(ImageFilter.ModeFilter(size=3))
            gray = ImageOps.grayscale(painterly)
            warm_grade = ImageOps.colorize(gray, black="#130d08", mid="#785028", white="#f6d89c")
            styled = Image.blend(painterly, warm_grade, 0.36)
            styled = ImageEnhance.Contrast(styled).enhance(1.22)
            styled = ImageEnhance.Color(styled).enhance(1.15)
            styled = ImageEnhance.Brightness(styled).enhance(0.92)

        # Áp Vignette tối 4 góc nhẹ để mọi cảnh có cùng độ sâu điện ảnh
        w, h = styled.size
        mask = Image.new("L", (w, h), 255)
        cx, cy = w / 2.0, h / 2.0
        max_d = (cx * cx + cy * cy) ** 0.5
        # Vẽ nhanh radial vignette ở độ phân giải nhỏ rồi phóng lên
        small = Image.new("L", (160, 90), 255)
        px = small.load()
        for yy in range(90):
            for xx in range(160):
                dx = (xx - 80) / 80.0
                dy = (yy - 45) / 45.0
                dist = (dx * dx + dy * dy) ** 0.5
                fade = max(0.32, 1.0 - max(0.0, dist - 0.52) * 0.72)
                px[xx, yy] = int(255 * fade)
        mask = small.resize((w, h), Image.Resampling.BILINEAR)
        dark_bg = Image.new("RGB", (w, h), (6, 8, 14))
        final_img = Image.composite(styled, dark_bg, mask)
        final_img.save(image_path, "JPEG", quality=92)
    except Exception as ex:
        log.warning(f"Stylize image error: {ex}")
