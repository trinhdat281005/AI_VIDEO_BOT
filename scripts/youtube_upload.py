#!/usr/bin/env python3
"""
youtube_upload.py — Upload video lên YouTube tự động
Requires: google-auth, google-auth-oauthlib, google-api-python-client
Chạy lần đầu để lấy token: python youtube_upload.py --auth
"""

import os
import json
import pickle
import logging
import argparse
from pathlib import Path

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("youtube_upload")

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_FILE = Path("./n8n/credentials/youtube_token.pkl")
CLIENT_SECRETS_FILE = Path("./n8n/credentials/youtube_client_secrets.json")

CATEGORY_IDS = {
    "education": "27",
    "entertainment": "24",
    "news": "25",
    "science": "28",
    "travel": "19",
    "history": "27",
}


def get_youtube_service():
    """Khởi tạo YouTube API client với OAuth2."""
    creds = None

    if TOKEN_FILE.exists():
        with open(TOKEN_FILE, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_SECRETS_FILE.exists():
                raise FileNotFoundError(
                    f"❌ File {CLIENT_SECRETS_FILE} không tồn tại!\n"
                    "Tải từ: Google Cloud Console → APIs → Credentials → OAuth 2.0"
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)

        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TOKEN_FILE, "wb") as f:
            pickle.dump(creds, f)
        log.info("✅ Token saved!")

    return build("youtube", "v3", credentials=creds)


def upload_video(
    video_path: str,
    title: str,
    description: str,
    tags: list[str],
    thumbnail_path: str = None,
    category: str = "education",
    privacy: str = "public",
    language: str = "vi",
) -> dict:
    """
    Upload video lên YouTube.
    Returns: { videoId, url, title }
    """
    youtube = get_youtube_service()

    body = {
        "snippet": {
            "title": title[:100],           # YouTube giới hạn 100 ký tự
            "description": description[:5000],
            "tags": tags[:500],             # Giới hạn tags
            "categoryId": CATEGORY_IDS.get(category, "27"),
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": {
            "privacyStatus": privacy,       # public | unlisted | private
            "selfDeclaredMadeForKids": False,
        },
    }

    log.info(f"📤 Uploading: {title}")
    log.info(f"   File: {video_path} ({Path(video_path).stat().st_size / 1024 / 1024:.1f} MB)")

    media = MediaFileUpload(
        video_path,
        mimetype="video/mp4",
        resumable=True,
        chunksize=1024 * 1024 * 10,   # 10MB chunks
    )

    try:
        request = youtube.videos().insert(
            part=",".join(body.keys()),
            body=body,
            media_body=media,
        )

        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                log.info(f"   Upload progress: {pct}%")

        video_id = response["id"]
        url = f"https://youtube.com/watch?v={video_id}"
        log.info(f"✅ Uploaded! URL: {url}")

        # Upload thumbnail nếu có
        if thumbnail_path and Path(thumbnail_path).exists():
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumbnail_path, mimetype="image/jpeg"),
            ).execute()
            log.info("✅ Thumbnail uploaded!")

        return {"videoId": video_id, "url": url, "title": title}

    except HttpError as e:
        log.error(f"❌ YouTube API error: {e}")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Upload video to YouTube")
    parser.add_argument("--auth", action="store_true", help="Authenticate only (get token)")
    parser.add_argument("--video", required=False, help="Path to video file")
    parser.add_argument("--title", default="AI Generated Video", help="Video title")
    parser.add_argument("--description", default="", help="Video description")
    parser.add_argument("--tags", default="ai,video,history", help="Comma-separated tags")
    parser.add_argument("--thumbnail", help="Path to thumbnail image")
    parser.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    args = parser.parse_args()

    if args.auth:
        get_youtube_service()
        print("✅ Authentication successful!")
    elif args.video:
        result = upload_video(
            video_path=args.video,
            title=args.title,
            description=args.description,
            tags=args.tags.split(","),
            thumbnail_path=args.thumbnail,
            privacy=args.privacy,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        parser.print_help()
