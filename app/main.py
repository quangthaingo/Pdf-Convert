"""FastAPI backend for PDF & Image to Word (.docx) converter."""

import os
import shutil
import tempfile
import threading
import time
import uuid
from typing import Optional

from dotenv import load_dotenv, set_key
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.docx_exporter import export_markdown_to_docx
from app.pdf_processor import convert_images_with_gemini, convert_pdf_with_gemini
from app.prompts import PromptMode
from app.qr_generator import generate_qr_png
from app.url_shortener import (
    create_short_link,
    delete_short_link,
    get_short_link,
    increment_clicks,
    list_short_links,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(PROJECT_ROOT, "static")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")

os.makedirs(OUTPUT_DIR, exist_ok=True)
load_dotenv(ENV_PATH)

app = FastAPI(title="PDF & Image to Word Studio", version="2.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# In-memory job store for real-time progress polling
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


class ApiKeyPayload(BaseModel):
    api_key: str
    persist: bool = True


class ExportDocxPayload(BaseModel):
    text: str
    filename: str = "converted_document.docx"
    job_id: Optional[str] = None
    include_original_images: bool = False


def _get_effective_api_key(override_key: str = "") -> str:
    if override_key and override_key.strip():
        return override_key.strip()
    return os.getenv("GEMINI_API_KEY", "").strip()


def _update_job(job_id: str, **kwargs) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        if "log" in kwargs:
            msg = kwargs.pop("log")
            ts = time.strftime("%H:%M:%S")
            job["logs"].append({"time": ts, "text": msg})
            if len(job["logs"]) > 30:
                job["logs"] = job["logs"][-30:]
        job.update(kwargs)


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    with open(index_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/favicon.ico", include_in_schema=False)
async def serve_favicon():
    return FileResponse(os.path.join(STATIC_DIR, "favicon.ico"), media_type="image/x-icon")


@app.get("/api/config")
async def get_config():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    masked = f"{key[:6]}...{key[-4:]}" if len(key) > 12 else ("Đã cấu hình" if key else "")
    return {
        "has_api_key": bool(key),
        "masked_key": masked,
        "models": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"],
        "modes": [
            {"id": "auto", "label": "Tự động (Đa năng)"},
            {"id": "admin_vn", "label": "Văn bản hành chính VN"},
            {"id": "academic_math", "label": "Toán học & LaTeX"},
        ],
    }


@app.post("/api/config/key")
async def set_api_key(payload: ApiKeyPayload):
    key = payload.api_key.strip()
    if not key:
        raise HTTPException(status_code=400, detail="API Key không được để trống.")
    os.environ["GEMINI_API_KEY"] = key
    if payload.persist:
        if not os.path.exists(ENV_PATH):
            with open(ENV_PATH, "w", encoding="utf-8") as f:
                f.write("")
        set_key(ENV_PATH, "GEMINI_API_KEY", key)
    masked = f"{key[:6]}...{key[-4:]}" if len(key) > 12 else "Đã lưu"
    return {"ok": True, "masked_key": masked}


@app.post("/api/convert/pdf")
async def start_pdf_conversion(
    file: UploadFile = File(...),
    mode: PromptMode = Form("auto"),
    model: str = Form("gemini-3.5-flash-lite"),
    chunk_size: int = Form(3),
    custom_instruction: str = Form(""),
    api_key: str = Form(""),
):
    effective_key = _get_effective_api_key(api_key)
    if not effective_key:
        raise HTTPException(status_code=400, detail="Chưa cấu hình Gemini API Key.")

    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Vui lòng chọn file PDF hợp lệ.")

    job_id = uuid.uuid4().hex[:12]
    work_dir = tempfile.mkdtemp(prefix=f"pdfjob_{job_id}_")
    pdf_path = os.path.join(work_dir, file.filename or "input.pdf")

    with open(pdf_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    with JOBS_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "type": "pdf",
            "filename": file.filename or "document.pdf",
            "status": "queued",
            "progress": 0,
            "message": "Đang khởi tạo tác vụ...",
            "logs": [{"time": time.strftime("%H:%M:%S"), "text": f"Đã nhận file {file.filename}"}],
            "text": "",
            "error": "",
            "image_paths": [],
            "work_dir": work_dir,
        }

    def _worker():
        _update_job(job_id, status="running", progress=2, message="Bắt đầu xử lý PDF...")
        try:
            res = convert_pdf_with_gemini(
                api_key=effective_key,
                pdf_path=pdf_path,
                mode=mode,
                model=model,
                chunk_size=max(1, min(chunk_size, 10)),
                custom_instruction=custom_instruction,
                on_progress=lambda pct, msg: _update_job(
                    job_id, progress=pct, message=msg, log=msg
                ),
            )
            _update_job(
                job_id,
                status="done",
                progress=100,
                message=f"Hoàn tất ({res['total_pages']} trang)",
                text=res["text"],
                stats=res,
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="error",
                message="Có lỗi xảy ra",
                error=str(exc),
                log=f"Lỗi: {exc}",
            )

    threading.Thread(target=_worker, daemon=True).start()
    return {"job_id": job_id}


@app.post("/api/convert/images")
async def start_images_conversion(
    files: list[UploadFile] = File(...),
    mode: PromptMode = Form("auto"),
    model: str = Form("gemini-3.5-flash-lite"),
    custom_instruction: str = Form(""),
    api_key: str = Form(""),
):
    effective_key = _get_effective_api_key(api_key)
    if not effective_key:
        raise HTTPException(status_code=400, detail="Chưa cấu hình Gemini API Key.")
    if not files:
        raise HTTPException(status_code=400, detail="Vui lòng chọn ít nhất 1 hình ảnh.")

    job_id = uuid.uuid4().hex[:12]
    work_dir = tempfile.mkdtemp(prefix=f"imgjob_{job_id}_")
    saved_paths: list[str] = []

    for idx, uf in enumerate(files, start=1):
        safe_name = f"{idx:02d}_{os.path.basename(uf.filename or 'image.png')}"
        dest = os.path.join(work_dir, safe_name)
        with open(dest, "wb") as f:
            shutil.copyfileobj(uf.file, f)
        saved_paths.append(dest)

    with JOBS_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "type": "images",
            "filename": f"{len(saved_paths)}_images",
            "status": "queued",
            "progress": 0,
            "message": "Đang khởi tạo tác vụ...",
            "logs": [{"time": time.strftime("%H:%M:%S"), "text": f"Đã nhận {len(saved_paths)} hình ảnh"}],
            "text": "",
            "error": "",
            "image_paths": saved_paths,
            "work_dir": work_dir,
        }

    def _worker():
        _update_job(job_id, status="running", progress=2, message="Bắt đầu nhận diện hình ảnh...")
        try:
            res = convert_images_with_gemini(
                api_key=effective_key,
                image_paths=saved_paths,
                mode=mode,
                model=model,
                custom_instruction=custom_instruction,
                on_progress=lambda pct, msg: _update_job(
                    job_id, progress=pct, message=msg, log=msg
                ),
            )
            _update_job(
                job_id,
                status="done",
                progress=100,
                message=f"Hoàn tất ({res['total_images']} ảnh)",
                text=res["text"],
                stats=res,
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="error",
                message="Có lỗi xảy ra",
                error=str(exc),
                log=f"Lỗi: {exc}",
            )

    threading.Thread(target=_worker, daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
async def get_job_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ.")
        return {
            "id": job["id"],
            "type": job["type"],
            "filename": job["filename"],
            "status": job["status"],
            "progress": job["progress"],
            "message": job["message"],
            "logs": job["logs"],
            "text": job["text"],
            "error": job["error"],
        }


@app.post("/api/export/docx")
async def export_docx(payload: ExportDocxPayload):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Không có nội dung để xuất Word.")

    base = os.path.splitext(os.path.basename(payload.filename))[0] or "converted"
    out_name = f"{base}.docx"
    out_path = os.path.join(OUTPUT_DIR, f"{uuid.uuid4().hex[:6]}_{out_name}")

    image_paths: list[str] = []
    if payload.include_original_images and payload.job_id:
        with JOBS_LOCK:
            job = JOBS.get(payload.job_id)
            if job:
                image_paths = list(job.get("image_paths", []))

    export_markdown_to_docx(
        content=payload.text,
        output_path=out_path,
        image_paths=image_paths,
        include_original_images=payload.include_original_images,
    )

    return FileResponse(
        path=out_path,
        filename=out_name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@app.post("/api/qrcode/generate")
async def generate_qrcode_api(
    content: str = Form(...),
    size: int = Form(1024),
    fg_color: str = Form("#0066B3"),
    logo_mode: str = Form("vnpt"),
    caption: str = Form(""),
    custom_logo: Optional[UploadFile] = File(None),
):
    custom_bytes: Optional[bytes] = None
    if logo_mode == "custom" and custom_logo is not None:
        custom_bytes = await custom_logo.read()
    try:
        png_bytes = generate_qr_png(
            content=content,
            size=size,
            fg_color=fg_color,
            logo_mode=logo_mode,
            custom_logo_bytes=custom_bytes,
            caption=caption,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi tạo mã QRCode: {exc}") from exc

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": 'inline; filename="vnpt_qrcode.png"'},
    )


class ShortenUrlPayload(BaseModel):
    url: str
    custom_code: str = ""
    title: str = ""


def _build_short_url(request: Request, code: str) -> str:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}/s/{code}"


@app.post("/api/shorten")
async def shorten_url_api(payload: ShortenUrlPayload, request: Request):
    try:
        record = create_short_link(
            raw_url=payload.url,
            custom_code=payload.custom_code,
            title=payload.title,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi rút gọn link: {exc}") from exc

    return {**record, "short_url": _build_short_url(request, record["code"])}


@app.get("/api/shorten/list")
async def list_short_links_api(request: Request):
    items = list_short_links(limit=25)
    return {
        "items": [{**item, "short_url": _build_short_url(request, item["code"])} for item in items]
    }


@app.delete("/api/shorten/{code}")
async def delete_short_link_api(code: str):
    ok = delete_short_link(code)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy link rút gọn.")
    return {"ok": True}


@app.get("/s/{code}")
async def redirect_short_link(code: str):
    record = get_short_link(code)
    if not record or not record.get("url"):
        raise HTTPException(status_code=404, detail="Link rút gọn không tồn tại hoặc đã bị xóa.")
    threading.Thread(target=increment_clicks, args=(code,), daemon=True).start()
    return RedirectResponse(url=record["url"], status_code=302)
