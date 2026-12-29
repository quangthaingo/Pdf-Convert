"""Phase 1 training & verification script for PDF-to-Word prompt + DOCX exporter."""

import argparse
import os
import sys

# Ensure project root is on sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
from app.pdf_processor import clean_extracted_text, convert_pdf_with_gemini, get_pdf_page_count
from app.docx_exporter import export_markdown_to_docx, latex_to_omml_element

SAMPLE_ADMIN_AND_MATH = """
<table class="layout-2col">
<tr>
<td><b>VIỄN THÔNG CÀ MAU<br>VNPT GIÁ RAI</b><br>Số: 03/BC-VNPT GRI</td>
<td><b>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM<br>Độc lập – Tự do – Hạnh phúc</b><br><i>Giá Rai, ngày 29 tháng 04 năm 2026</i></td>
</tr>
</table>

# BÁO CÁO
*(Về việc khảo sát trực tiếp hiện trạng, đánh giá cơ hội kinh doanh các CSHT dự kiến phát triển mới năm 2026)*

**Kính gửi:**
- Ban Giám đốc Viễn thông Cà Mau;
- Phòng Điều hành Kinh doanh.

<table>
<thead>
<tr>
<th rowspan="2">STT</th>
<th rowspan="2">Tiêu chí</th>
<th colspan="2">VNPT Money</th>
</tr>
<tr>
<th>Ví VNPT Pay</th>
<th>Mobile Money</th>
</tr>
</thead>
<tbody>
<tr>
<td>1</td>
<td>Thời gian đăng ký TK</td>
<td colspan="2">NĐGT là cá nhân đăng ký mới lần đầu tài khoản VNPT Money</td>
</tr>
<tr>
<td>2</td>
<td>Công thức kiểm tra</td>
<td>Mức hưởng: $20.000\\text{ đ}$</td>
<td>Thuế TNCN: $T = \\frac{10}{100} \\times S$ nếu $S \\geq 2.000.000$</td>
</tr>
</tbody>
</table>

$$x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$$

thainq.cmu.new_NgoQuangThai_08:01 08/12/2026
ID: 2039821_2107 – Hệ thống Quản lý văn bản và điều hành eoffice.vnpt.vn – Tập đoàn Bưu chính viễn thông Việt Nam

<table class="layout-2col">
<tr>
<td><i><b>Nơi nhận:</b></i><br>- Như b/c;<br>- Lưu: VNPT GRI.<br><b>Số eOffice: 292546/VBKS</b></td>
<td><b>VNPT GIÁ RAI<br>GIÁM ĐỐC</b><br><br><b>Bùi Trung Hiếu</b></td>
</tr>
</table>
"""


def run_offline_self_test(out_dir: str) -> None:
    """Verify watermark stripping, merged tables, 2-col layout, and OMML math."""
    cleaned = clean_extracted_text(SAMPLE_ADMIN_AND_MATH)
    assert "NgoQuangThai" not in cleaned, "Watermark leaked!"
    assert "eoffice.vnpt.vn" not in cleaned, "eOffice footer leaked!"

    omml = latex_to_omml_element(r"\frac{a}{b} + \sqrt{2}")
    print(f"[Offline Check] OMML equation conversion: {'OK (native Word OMML)' if omml is not None else 'FALLBACK (no MML2OMML.XSL)'}")

    out_docx = os.path.join(out_dir, "offline_training_test.docx")
    export_markdown_to_docx(cleaned, out_docx)
    print(f"[Offline Check] Exported sample DOCX -> {out_docx} ({os.path.getsize(out_docx)} bytes)")


def main() -> None:
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
    parser = argparse.ArgumentParser(description="Test PDF-to-Word extraction and DOCX export.")
    parser.add_argument("--pdf", default="", help="Path to a PDF file to test with Gemini.")
    parser.add_argument("--mode", default="admin_vn", choices=["auto", "admin_vn", "academic_math"])
    parser.add_argument("--api-key", default=os.getenv("GEMINI_API_KEY", ""), help="Gemini API Key.")
    parser.add_argument("--chunk-size", type=int, default=3, help="Pages per Gemini request.")
    args = parser.parse_args()

    out_dir = os.path.join(PROJECT_ROOT, "output")
    os.makedirs(out_dir, exist_ok=True)

    run_offline_self_test(out_dir)

    if args.pdf:
        if not os.path.exists(args.pdf):
            print(f"[Error] PDF not found: {args.pdf}")
            sys.exit(1)
        pages = get_pdf_page_count(args.pdf)
        print(f"[PDF Info] {os.path.basename(args.pdf)} -> {pages} pages")
        if not args.api_key:
            print("[Skip Gemini] No GEMINI_API_KEY provided. Pass --api-key or set GEMINI_API_KEY in .env.")
            return

        result = convert_pdf_with_gemini(
            api_key=args.api_key,
            pdf_path=args.pdf,
            mode=args.mode,
            chunk_size=args.chunk_size,
            on_progress=lambda pct, msg: print(f"  [{pct:3d}%] {msg}"),
        )
        base_name = os.path.splitext(os.path.basename(args.pdf))[0]
        md_path = os.path.join(out_dir, f"{base_name}.md")
        docx_path = os.path.join(out_dir, f"{base_name}.docx")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(result["text"])
        export_markdown_to_docx(result["text"], docx_path)
        print(f"[Done] Markdown -> {md_path}")
        print(f"[Done] Word     -> {docx_path}")


if __name__ == "__main__":
    main()
