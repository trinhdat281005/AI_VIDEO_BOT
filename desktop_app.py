#!/usr/bin/env python3
"""
desktop_app.py — Khởi chạy Sử Ký AI (HistoriX) Studio v3.0 dưới dạng Desktop App độc lập
Chạy: python desktop_app.py
"""

import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
import webview

BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

from server import app

PORT = 8088
URL = f"http://127.0.0.1:{PORT}"


def _is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_backend():
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


def main():
    if not _is_port_in_use(PORT):
        t = threading.Thread(target=start_backend, daemon=True)
        t.start()
        time.sleep(1.3)

    webview.create_window(
        title="Sử Ký AI Studio v3.0 — Cấu Hình Video & AI Co-Pilot",
        url=URL,
        width=1440,
        height=900,
        resizable=True,
        min_size=(1100, 720),
        background_color="#080c14",
    )
    webview.start()


if __name__ == "__main__":
    main()
