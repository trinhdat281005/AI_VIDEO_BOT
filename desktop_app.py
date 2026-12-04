#!/usr/bin/env python3
"""
desktop_app.py — Khởi chạy Sử Ký AI (HistoriX) dưới dạng Desktop App độc lập
Chạy: python desktop_app.py
"""

import sys
import time
import threading
from pathlib import Path

import uvicorn
import webview

# Thêm path
BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

from server import app

PORT = 8088
URL = f"http://localhost:{PORT}"


def start_backend():
    """Khởi động backend server trong luồng ngầm."""
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


def main():
    # 1. Chạy server ngầm
    t = threading.Thread(target=start_backend, daemon=True)
    t.start()
    time.sleep(1.2)  # Đợi server lên

    # 2. Tạo cửa sổ Windows Desktop Native bằng pywebview
    window = webview.create_window(
        title="Sử Ký AI (HistoriX Studio) — Xưởng Video Lịch Sử Tự Động",
        url=URL,
        width=1320,
        height=850,
        resizable=True,
        min_size=(1024, 700),
        background_color="#080c14"
    )

    webview.start()


if __name__ == "__main__":
    main()
