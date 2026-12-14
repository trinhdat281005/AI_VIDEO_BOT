#!/usr/bin/env python3
"""
fetch_content.py — Lấy nội dung từ Wikipedia và Wikimedia Commons
cho dự án AI Video Bot.

CLI usage:
    python fetch_content.py --topic "Đinh Tiên Hoàng" --lang vi
    python fetch_content.py --topic "Ho Chi Minh" --lang en --images 10
"""

import argparse
import json
import logging
import sys
import time
import urllib.parse
from dataclasses import dataclass, field, asdict
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("fetch_content")


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------
@dataclass
class WikiPage:
    title: str
    extract: str
    language: str
    page_url: str
    thumbnail_url: Optional[str] = None
    description: Optional[str] = None
    images: list = field(default_factory=list)  # List[WikiImage]


@dataclass
class WikiImage:
    title: str
    url: str
    description_url: str
    width: Optional[int] = None
    height: Optional[int] = None
    mime: Optional[str] = None


# ---------------------------------------------------------------------------
# Session factory with retry
# ---------------------------------------------------------------------------
def _make_session(retries: int = 3, backoff: float = 1.0) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=backoff,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(
        {
            "User-Agent": "AIVideoBot/1.0 (https://github.com/example/ai-video-bot; contact@example.com)"
        }
    )
    return session


# ---------------------------------------------------------------------------
# Main fetcher class
# ---------------------------------------------------------------------------
class WikiContentFetcher:
    """Lấy nội dung bài viết và ảnh từ Wikipedia / Wikimedia Commons."""

    WIKIPEDIA_REST_BASE = "https://{lang}.wikipedia.org/api/rest_v1"
    WIKIPEDIA_API_BASE = "https://{lang}.wikipedia.org/w/api.php"
    WIKIMEDIA_COMMONS_API = "https://commons.wikimedia.org/w/api.php"

    def __init__(self, timeout: int = 15):
        self.timeout = timeout
        self._session = _make_session()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def fetch(self, topic: str, language: str = "vi") -> WikiPage:
        """
        Lấy tóm tắt trang Wikipedia cho *topic*.

        Args:
            topic:    Tên chủ đề (tiếng Việt hoặc tiếng Anh tùy *language*).
            language: Mã ngôn ngữ Wikipedia (vi, en, …).

        Returns:
            WikiPage chứa title, extract, thumbnail_url, …
        """
        encoded_topic = urllib.parse.quote(topic.replace(" ", "_"), safe="")
        url = f"{self.WIKIPEDIA_REST_BASE.format(lang=language)}/page/summary/{encoded_topic}"
        logger.info("Fetching Wikipedia summary: %s", url)

        try:
            resp = self._session.get(url, timeout=self.timeout)
            resp.raise_for_status()
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                raise ValueError(
                    f"Không tìm thấy trang Wikipedia '{topic}' (lang={language})"
                ) from exc
            raise RuntimeError(f"Lỗi HTTP khi lấy Wikipedia summary: {exc}") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"Lỗi mạng khi lấy Wikipedia summary: {exc}") from exc

        data = resp.json()
        logger.debug("Wikipedia response keys: %s", list(data.keys()))

        thumbnail_url: Optional[str] = None
        thumbnail = data.get("thumbnail") or data.get("originalimage")
        if thumbnail:
            thumbnail_url = thumbnail.get("source")

        page = WikiPage(
            title=data.get("title", topic),
            extract=data.get("extract", ""),
            language=language,
            page_url=data.get("content_urls", {}).get("desktop", {}).get("page", ""),
            thumbnail_url=thumbnail_url,
            description=data.get("description"),
        )
        logger.info(
            "Fetched page '%s' (%d chars extract, thumbnail=%s)",
            page.title,
            len(page.extract),
            bool(thumbnail_url),
        )
        return page

    def fetch_wikimedia_images(self, topic: str, limit: int = 5) -> list:
        """
        Lấy danh sách ảnh từ Wikimedia Commons liên quan đến *topic*.

        Args:
            topic: Từ khoá tìm kiếm (tiếng Anh cho kết quả tốt hơn).
            limit: Số ảnh tối đa muốn lấy.

        Returns:
            List[WikiImage]
        """
        logger.info(
            "Searching Wikimedia Commons for '%s' (limit=%d)", topic, limit
        )

        # 1. Tìm kiếm file trên Commons
        search_params = {
            "action": "query",
            "list": "search",
            "srsearch": f"{topic} filetype:bitmap",
            "srnamespace": "6",  # File namespace
            "srlimit": min(limit * 3, 50),  # Over-fetch để lọc
            "format": "json",
            "utf8": "1",
        }
        try:
            resp = self._session.get(
                self.WIKIMEDIA_COMMONS_API, params=search_params, timeout=self.timeout
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            logger.warning("Lỗi tìm kiếm Wikimedia Commons: %s", exc)
            return []

        search_data = resp.json()
        hits = search_data.get("query", {}).get("search", [])
        if not hits:
            import unicodedata
            clean_t = topic.replace("Đ", "D").replace("đ", "d")
            ascii_topic = unicodedata.normalize("NFKD", clean_t).encode("ascii", "ignore").decode("ascii").strip()
            if ascii_topic and ascii_topic.lower() != topic.lower():
                try:
                    search_params["srsearch"] = ascii_topic
                    resp_ascii = self._session.get(
                        self.WIKIMEDIA_COMMONS_API, params=search_params, timeout=self.timeout
                    )
                    hits = resp_ascii.json().get("query", {}).get("search", [])
                except requests.RequestException:
                    hits = []
        if not hits:
            logger.warning("Không tìm thấy ảnh nào trên Commons cho '%s'", topic)
            return []

        titles = [h["title"] for h in hits[: limit * 2]]
        logger.debug("Found %d candidate files", len(titles))

        # 2. Lấy metadata / URL thực của từng file
        images: list = []
        chunk_size = 10
        for i in range(0, len(titles), chunk_size):
            chunk = titles[i : i + chunk_size]
            info_params = {
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "imageinfo",
                "iiprop": "url|size|mime",
                "iiurlwidth": "1280",
                "format": "json",
                "utf8": "1",
            }
            try:
                resp2 = self._session.get(
                    self.WIKIMEDIA_COMMONS_API, params=info_params, timeout=self.timeout
                )
                resp2.raise_for_status()
            except requests.RequestException as exc:
                logger.warning("Lỗi lấy imageinfo: %s", exc)
                continue

            pages = resp2.json().get("query", {}).get("pages", {})
            for page_data in pages.values():
                infos = page_data.get("imageinfo", [])
                if not infos:
                    continue
                info = infos[0]
                mime = info.get("mime", "")
                # Chỉ lấy ảnh raster phổ biến
                if mime not in ("image/jpeg", "image/png", "image/webp"):
                    continue
                images.append(
                    WikiImage(
                        title=page_data.get("title", ""),
                        url=info.get("thumburl") or info.get("url", ""),
                        description_url=info.get("descriptionurl", ""),
                        width=info.get("thumbwidth") or info.get("width"),
                        height=info.get("thumbheight") or info.get("height"),
                        mime=mime,
                    )
                )
                if len(images) >= limit:
                    break
            if len(images) >= limit:
                break

            time.sleep(0.3)  # Tránh rate-limit

        logger.info("Collected %d images for '%s'", len(images), topic)
        return images

    def search_wikipedia_pageimages(
        self, query: str, language: str = "vi", limit: int = 8
    ) -> list:
        """
        Tìm ảnh trực tiếp từ các bài Wikipedia liên quan đến *query* (prop=pageimages, 1280px).
        Rất ổn định và bám sát ngữ cảnh tiếng Việt từng cảnh quay.
        """
        api_url = self.WIKIPEDIA_API_BASE.format(lang=language)
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrlimit": str(min(max(limit * 2, 8), 20)),
            "prop": "pageimages",
            "piprop": "thumbnail",
            "pithumbsize": "1280",
            "format": "json",
            "utf8": "1",
        }
        try:
            resp = self._session.get(api_url, params=params, timeout=self.timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:
            logger.warning("Lỗi search_wikipedia_pageimages(%s): %s", query, exc)
            return []

        pages = resp.json().get("query", {}).get("pages", {})
        results: list = []
        for page_data in sorted(pages.values(), key=lambda x: x.get("index", 999)):
            thumb = page_data.get("thumbnail") or {}
            src = thumb.get("source", "")
            if not src:
                continue
            results.append(
                WikiImage(
                    title=page_data.get("title", query),
                    url=src,
                    description_url="",
                    width=thumb.get("width"),
                    height=thumb.get("height"),
                    mime="image/jpeg",
                )
            )
            if len(results) >= limit:
                break
        return results

    def fetch_full(
        self, topic: str, language: str = "vi", image_limit: int = 5
    ) -> WikiPage:
        """
        Tiện ích: lấy cả summary lẫn ảnh Commons.

        Returns:
            WikiPage với trường .images đã được điền.
        """
        page = self.fetch(topic, language)
        images = self.fetch_wikimedia_images(topic, limit=image_limit)
        page.images = images
        return page


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Lấy nội dung Wikipedia và ảnh Wikimedia Commons",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  python fetch_content.py --topic "Đinh Tiên Hoàng" --lang vi
  python fetch_content.py --topic "Ho Chi Minh" --lang en --images 10 --output result.json
        """,
    )
    p.add_argument("--topic", required=True, help="Chủ đề cần tìm")
    p.add_argument(
        "--lang",
        default="vi",
        help="Ngôn ngữ Wikipedia (vi, en, …) — mặc định: vi",
    )
    p.add_argument(
        "--images",
        type=int,
        default=5,
        metavar="N",
        help="Số ảnh tối đa lấy từ Wikimedia Commons (mặc định: 5)",
    )
    p.add_argument(
        "--no-images",
        action="store_true",
        help="Bỏ qua bước lấy ảnh Commons",
    )
    p.add_argument(
        "--output",
        metavar="FILE",
        help="Ghi kết quả JSON ra file (mặc định: stdout)",
    )
    p.add_argument(
        "--pretty",
        action="store_true",
        default=True,
        help="Xuất JSON dạng đẹp (mặc định: bật)",
    )
    p.add_argument(
        "--debug",
        action="store_true",
        help="Bật logging DEBUG",
    )
    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    fetcher = WikiContentFetcher()

    try:
        if args.no_images:
            page = fetcher.fetch(args.topic, language=args.lang)
        else:
            page = fetcher.fetch_full(
                args.topic, language=args.lang, image_limit=args.images
            )
    except (ValueError, RuntimeError) as exc:
        logger.error("Thất bại: %s", exc)
        sys.exit(1)

    result = asdict(page)
    indent = 2 if args.pretty else None
    output_str = json.dumps(result, ensure_ascii=False, indent=indent)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_str)
        logger.info("Đã ghi kết quả vào %s", args.output)
    else:
        print(output_str)


if __name__ == "__main__":
    main()
