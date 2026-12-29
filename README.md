# Pdf-Convert

Ứng dụng web chuyển đổi PDF/hình ảnh sang tài liệu Word (`.docx`) sử dụng **FastAPI** và **Google Gemini** (`google-genai`).

## Cấu trúc dự án

- `app/` — Backend FastAPI, xử lý PDF (`pdf_processor.py`), prompt Gemini (`prompts.py`) và xuất DOCX (`docx_exporter.py`).
- `static/` — Giao diện web (`index.html`, `app.js`, `styles.css`, `tokens.css`).
- `scripts/` — Script kiểm thử (`test_training.py`).
- `requirements.txt` — Danh sách thư viện Python.
- `start.bat` — Script khởi chạy nhanh trên Windows.

## Cài đặt & Chạy ứng dụng

1. Tạo môi trường ảo và cài đặt thư viện:

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

2. Tạo tệp `.env` từ `.env.example` và điền `GEMINI_API_KEY` của bạn:

```bash
cp .env.example .env
```

3. Khởi chạy server:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Hoặc trên Windows, chạy trực tiếp `start.bat`. Sau đó mở trình duyệt tại `http://127.0.0.1:8000`.
