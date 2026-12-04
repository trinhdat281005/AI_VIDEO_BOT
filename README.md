# 🎬 AI Video Bot

> Pipeline tự động 100% tạo video từ Wikipedia → YouTube, sử dụng Claude AI + n8n + FFmpeg

---

## ✨ Tính Năng

- 🤖 **Claude AI** tạo kịch bản + image prompts từ Wikipedia
- 🎙️ **ElevenLabs** tạo giọng đọc tiếng Việt tự nhiên
- 🖼️ **Flux AI** tạo hình ảnh cho từng cảnh theo lời thoại
- 🎬 **FFmpeg** ghép video với Ken Burns effect + nhạc nền
- ⚙️ **n8n** điều phối toàn bộ pipeline tự động
- 📤 **YouTube API** upload + đặt lịch đăng tự động
- 📬 **Telegram** thông báo kết quả real-time

---

## 🚀 Cài Đặt Nhanh (5 phút)

### 1. Clone & Cấu Hình

```bash
git clone <repo-url> ai-video-bot
cd ai-video-bot

# Copy và điền API keys
cp .env.example .env
nano .env
```

### 2. Chạy Docker

```bash
docker compose up -d

# Kiểm tra n8n chạy chưa
curl http://localhost:5678/healthz
```

### 3. Import n8n Workflow

1. Mở http://localhost:5678
2. Đăng nhập (xem .env cho user/pass)
3. **New Workflow** → **Import from File**
4. Chọn file `n8n/workflows/main_workflow.json`
5. Thêm API credentials vào Settings → Credentials

### 4. Chạy Thử Thủ Công

```bash
# Test toàn bộ pipeline với 1 topic
python scripts/pipeline.py --topic "Đinh Tiên Hoàng" --test

# Test chỉ render (cần sẵn audio + images)
python scripts/render.py --job-id test123 --scenes-dir ./media/scenes --output ./media/output/test.mp4

# Test lấy nội dung Wikipedia
python scripts/fetch_content.py --topic "Lê Lợi" --lang vi
```

---

## 📁 Cấu Trúc Dự Án

```
ai-video-bot/
├── docker-compose.yml          # Services: n8n + postgres + nginx
├── .env.example                # Template biến môi trường
├── .env                        # API keys (KHÔNG commit lên git!)
├── nginx/
│   └── default.conf            # Reverse proxy config
├── n8n/
│   ├── workflows/
│   │   └── main_workflow.json  # Import vào n8n
│   └── credentials/
│       └── youtube_client_secrets.json  # OAuth YouTube
├── scripts/
│   ├── pipeline.py             # Main orchestrator (không cần n8n)
│   ├── fetch_content.py        # Wikipedia content fetcher
│   ├── render.py               # FFmpeg video renderer
│   ├── youtube_upload.py       # YouTube uploader
│   └── cleanup.py              # Dọn dẹp file tạm
├── database/
│   └── schema.sql              # PostgreSQL schema
├── templates/
│   ├── intro.mp4               # (Thêm video intro của bạn)
│   ├── outro.mp4               # (Thêm video outro của bạn)
│   └── music/                  # Nhạc nền .mp3
├── media/                      # File tạm (auto-created)
│   ├── audio/                  # TTS output .mp3
│   ├── images/                 # AI generated .jpg
│   ├── scenes/                 # Rendered scenes .mp4
│   └── output/                 # Final videos .mp4
└── logs/                       # Pipeline logs
```

---

## 🔑 API Keys Cần Thiết

| Service | Đăng ký | Miễn phí? |
|---------|---------|-----------|
| [Anthropic](https://console.anthropic.com) | claude.ai | \$5 credit |
| [ElevenLabs](https://elevenlabs.io) | elevenlabs.io | 10K chars/tháng |
| [Replicate](https://replicate.com) | replicate.com | \$0.001/prediction |
| [YouTube API](https://console.cloud.google.com) | Google Cloud | Miễn phí |
| [Telegram Bot](https://t.me/BotFather) | @BotFather | Miễn phí |

---

## ⚙️ Cấu Hình Pipeline

Chỉnh trong `.env`:

```env
# Số cảnh tối đa mỗi video (ảnh hưởng chi phí)
MAX_SCENES_PER_VIDEO=12

# Độ phân giải video
VIDEO_WIDTH=1920
VIDEO_HEIGHT=1080

# Ngôn ngữ mặc định (vi / en)
DEFAULT_TOPIC_LANGUAGE=vi
```

---

## 📊 Chi Phí Thực Tế

| Video | Chi phí | Thời gian |
|-------|---------|-----------|
| 1 video (12 cảnh, ~5 phút) | ~\$0.50 | ~3 phút |
| 30 video/tháng | ~\$15 | Tự động |
| 100 video/tháng | ~\$50 | Tự động |

---

## 🛠️ Dependencies

```bash
# Python 3.11+
pip install -r requirements.txt

# Hoặc dùng Docker (khuyến nghị)
docker compose up -d
```

**requirements.txt:**
```
anthropic>=0.25.0
requests>=2.31.0
python-dotenv>=1.0.0
google-auth>=2.28.0
google-auth-oauthlib>=1.2.0
google-api-python-client>=2.120.0
aiohttp>=3.9.0
aiofiles>=23.2.0
```

---

## 📝 License

MIT — Tự do sử dụng và chỉnh sửa.
