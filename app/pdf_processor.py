"""Chunked PDF & Image conversion using Gemini API with real progress and cleanup."""

import os
import re
import time
import tempfile
from typing import Callable, Optional
import pymupdf as fitz
from google import genai

from app.prompts import PromptMode, get_prompt

WATERMARK_REGEX = re.compile(
    r"[a-zA-Z0-9_.]+_[A-Za-z0-9]+_\d{2}:\d{2}\s+\d{2}/\d{2}/\d{4}"
)
EOFFICE_FOOTER_REGEX = re.compile(
    r"^ID:\s*\d+_\d+\s*[–-]\s*Hệ thống Quản lý văn bản.*$",
    re.MULTILINE | re.IGNORECASE,
)


def normalize_math_formulas(text: str) -> str:
    """Normalize common Unicode math symbols inside $...$ and $$...$$."""

    def _clean_math(content: str) -> str:
        content = content.replace("π", r"\pi ")
        content = content.replace("≠", r"\neq ")
        content = content.replace("≤", r"\leq ")
        content = content.replace("≥", r"\geq ")
        content = content.replace("×", r"\times ")
        content = content.replace("÷", r"\div ")
        content = re.sub(r"√(\d+)", r"\\sqrt{\1}", content)
        content = re.sub(r"√\{([^}]+)\}", r"\\sqrt{\1}", content)
        return content.strip()

    # Display math $$...$$ first
    text = re.sub(
        r"\$\$(.+?)\$\$",
        lambda m: f"$${_clean_math(m.group(1))}$$",
        text,
        flags=re.DOTALL,
    )
    # Inline math $...$
    text = re.sub(
        r"(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)",
        lambda m: f"${_clean_math(m.group(1))}$",
        text,
        flags=re.DOTALL,
    )
    return text


def clean_extracted_text(text: str) -> str:
    """Post-process Gemini output to remove fences, stray watermarks, and normalize math."""
    text = text.strip()
    # Strip markdown code fences if model wrapped output
    if text.startswith("```"):
        text = re.sub(r"^```(?:markdown|md|html)?\s*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)

    # Remove any leaked diagonal watermarks or eOffice system footers
    text = WATERMARK_REGEX.sub("", text)
    text = EOFFICE_FOOTER_REGEX.sub("", text)

    # Normalize private-use Wingdings bullet (\uf02b) if any slipped through
    text = text.replace("\uf02b", "- ")
    text = text.replace("\uf0fc", "✓")
    text = text.replace("\uf0f0", "→")

    text = normalize_math_formulas(text)
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def get_pdf_page_count(pdf_path: str) -> int:
    """Return total number of pages in a PDF."""
    with fitz.open(pdf_path) as doc:
        return len(doc)


def split_pdf_to_chunks(pdf_path: str, chunk_size: int = 3, temp_dir: str = "") -> list[tuple[int, int, str]]:
    """Split PDF into temporary chunk files of `chunk_size` pages.

    Returns list of (start_page_1based, end_page_1based, chunk_pdf_path).
    """
    chunks: list[tuple[int, int, str]] = []
    with fitz.open(pdf_path) as src_doc:
        total = len(src_doc)
        for start in range(0, total, chunk_size):
            end = min(start + chunk_size - 1, total - 1)
            chunk_doc = fitz.open()
            chunk_doc.insert_pdf(src_doc, from_page=start, to_page=end)
            fd, chunk_path = tempfile.mkstemp(
                suffix=f"_p{start+1}_{end+1}.pdf",
                dir=temp_dir or None,
            )
            os.close(fd)
            chunk_doc.save(chunk_path)
            chunk_doc.close()
            chunks.append((start + 1, end + 1, chunk_path))
    return chunks


def _generate_with_retry(
    client: genai.Client,
    model: str,
    contents: list,
    max_retries: int = 3,
    retry_delay: int = 15,
    on_status: Optional[Callable[[str], None]] = None,
) -> str:
    """Call Gemini generate_content with 429 rate-limit retry."""
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
            )
            return response.text or ""
        except Exception as exc:
            err_str = str(exc)
            if ("429" in err_str or "RESOURCE_EXHAUSTED" in err_str) and attempt < max_retries - 1:
                wait_sec = retry_delay * (attempt + 1)
                if on_status:
                    on_status(f"Chạm giới hạn tốc độ (429), thử lại sau {wait_sec}s...")
                time.sleep(wait_sec)
            else:
                raise
    return ""


def convert_pdf_with_gemini(
    api_key: str,
    pdf_path: str,
    mode: PromptMode = "auto",
    model: str = "gemini-3.5-flash-lite",
    chunk_size: int = 3,
    custom_instruction: str = "",
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict:
    """Convert a PDF to structured Markdown+HTML using chunked Gemini calls."""
    client = genai.Client(api_key=api_key)
    total_pages = get_pdf_page_count(pdf_path)

    if on_progress:
        on_progress(5, f"Đang tách PDF ({total_pages} trang) thành các phần {chunk_size} trang...")

    with tempfile.TemporaryDirectory() as tmp_dir:
        chunks = split_pdf_to_chunks(pdf_path, chunk_size=chunk_size, temp_dir=tmp_dir)
        total_chunks = len(chunks)
        results: list[str] = []

        for idx, (p_start, p_end, chunk_path) in enumerate(chunks, start=1):
            base_pct = int(((idx - 1) / total_chunks) * 90) + 5
            if on_progress:
                on_progress(base_pct, f"Đang tải lên & nhận diện trang {p_start}–{p_end}/{total_pages}...")

            uploaded = None
            try:
                uploaded = client.files.upload(file=chunk_path)
                page_hint = (
                    f"Đây là trang {p_start} đến {p_end} trong tổng số {total_pages} trang của tài liệu. "
                    f"Nếu bảng bị cắt tiếp từ trang trước, hãy giữ nguyên cấu trúc cột để dễ ghép."
                )
                prompt = get_prompt(mode=mode, custom_instruction=custom_instruction, page_hint=page_hint)
                raw_text = _generate_with_retry(
                    client,
                    model=model,
                    contents=[uploaded, prompt],
                    on_status=lambda msg: on_progress(base_pct, msg) if on_progress else None,
                )
                results.append(clean_extracted_text(raw_text))
            finally:
                if uploaded is not None:
                    try:
                        client.files.delete(name=uploaded.name)
                    except Exception:
                        pass

            done_pct = int((idx / total_chunks) * 90) + 5
            if on_progress:
                on_progress(done_pct, f"Đã hoàn thành trang {p_start}–{p_end}/{total_pages}")

    merged = "\n\n".join(part for part in results if part)
    if on_progress:
        on_progress(100, f"Hoàn tất trích xuất {total_pages} trang!")

    return {
        "text": merged,
        "total_pages": total_pages,
        "chunks": total_chunks,
        "model": model,
        "mode": mode,
    }


def convert_images_with_gemini(
    api_key: str,
    image_paths: list[str],
    mode: PromptMode = "auto",
    model: str = "gemini-3.5-flash-lite",
    custom_instruction: str = "",
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict:
    """Convert one or more images to structured Markdown+HTML using Gemini."""
    client = genai.Client(api_key=api_key)
    total = len(image_paths)
    uploaded_files = []

    try:
        for idx, path in enumerate(image_paths, start=1):
            pct = int(((idx - 1) / max(total, 1)) * 40) + 5
            if on_progress:
                on_progress(pct, f"Đang tải ảnh {idx}/{total} lên Gemini...")
            uploaded_files.append(client.files.upload(file=path))

        if on_progress:
            on_progress(55, f"Đang nhận diện nội dung {total} ảnh bằng {model}...")

        prompt = get_prompt(
            mode=mode,
            custom_instruction=custom_instruction,
            page_hint=f"Tài liệu gồm {total} hình ảnh theo đúng thứ tự tải lên.",
        )
        raw_text = _generate_with_retry(
            client,
            model=model,
            contents=uploaded_files + [prompt],
            on_status=lambda msg: on_progress(65, msg) if on_progress else None,
        )
        cleaned = clean_extracted_text(raw_text)
        if on_progress:
            on_progress(100, f"Hoàn tất nhận diện {total} ảnh!")

        return {
            "text": cleaned,
            "total_images": total,
            "model": model,
            "mode": mode,
        }
    finally:
        for uf in uploaded_files:
            try:
                client.files.delete(name=uf.name)
            except Exception:
                pass
