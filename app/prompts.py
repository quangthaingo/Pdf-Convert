"""Prompt templates tuned for Vietnamese administrative docs, complex tables, and math formulas."""

from typing import Literal

PromptMode = Literal["auto", "admin_vn", "academic_math"]

COMMON_CLEANUP_RULES = """
[QUY TẮC LÀM SẠCH BẮT BUỘC]:
1. BỎ QUA HOÀN TOÀN các watermark chạy chéo trên trang (ví dụ: `thainq.cmu.new_...`, `trangdtt.khcn.new_...`, chuỗi `tài_khoản_Tên_HH:MM DD/MM/YYYY`). Tuyệt đối không chèn watermark vào văn bản.
2. BỎ QUA dòng chân trang hệ thống eOffice (ví dụ: `ID: ... – Hệ thống Quản lý văn bản và điều hành eoffice.vnpt.vn ...`) và số trang đứng riêng lẻ ở đầu/cuối trang.
3. BỎ QUA con dấu đỏ tròn và chữ ký viết tay dạng ảnh, nhưng GIỮ NGUYÊN phần chữ chức danh và họ tên người ký.
4. Sửa các từ bị ngắt dòng bằng dấu gạch nối mềm hoặc xuống dòng giữa câu trong PDF để thành câu liền mạch tự nhiên; giữ nguyên link URL liền mạch trên 1 dòng.
5. CHỈ trích xuất nội dung có trong tài liệu, KHÔNG tự bịa thêm, KHÔNG bình luận hay giải thích ngoài nội dung tài liệu.
"""

TABLE_RULES = """
[QUY TẮC BẢNG BIỂU]:
- Mọi bảng biểu PHẢI xuất dưới dạng HTML `<table>` chuẩn (có `<tr>`, `<th>`, `<td>`).
- Nếu bảng có ô gộp ngang hoặc gộp dọc, BẮT BUỘC dùng thuộc tính `colspan="..."` và `rowspan="..."` chính xác theo ảnh gốc.
- Trong ô bảng có nhiều dòng hoặc gạch đầu dòng, dùng `<br>` để ngắt dòng trong `<td>`.
- Giữ nguyên toàn bộ số liệu, tọa độ, mã trạm, đơn vị, ngày tháng chính xác tuyệt đối.
"""

ADMIN_LAYOUT_RULES = """
[QUY TẮC BỐ CỤC CHUẨN NGHỊ ĐỊNH 30/2020/NĐ-CP & PHỤ LỤC I - QĐ 255 VNPT]:
- Phần Quốc hiệu / Tiêu ngữ ở đầu văn bản (cột trái: Cơ quan chủ quản, Cơ quan ban hành, Số ký hiệu, Trích yếu V/v nếu là công văn; cột phải: CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM, Độc lập – Tự do – Hạnh phúc, Địa danh ngày tháng năm) BẮT BUỘC bọc trong:
  `<table class="layout-2col header-nd30"><tr><td>...cột trái...</td><td>...cột phải...</td></tr></table>`
  (cơ quan chủ quản dùng chữ thường không đậm, cơ quan ban hành dùng `<b>`, Quốc hiệu và Tiêu ngữ dùng `<b>`, Địa danh ngày tháng dùng `<i>`, `<br>` để xuống dòng).
- Phần cuối văn bản (cột trái: `<i><b>Nơi nhận:</b></i><br>- ...`; cột phải: Chức vụ ký `<b>...</b><br><br><br><b>Họ tên</b>`) BẮT BUỘC bọc trong:
  `<table class="layout-2col sign-nd30"><tr><td>...</td><td>...</td></tr></table>`.
- Tên loại văn bản chính (ví dụ: `BÁO CÁO`, `QUYẾT ĐỊNH`, `THÔNG BÁO`, `PHỤ LỤC`) dùng `# ` (căn giữa, in hoa, đậm).
- Trích yếu dưới tên loại văn bản dùng `**...**` (hoặc `*...*` nếu in nghiêng).
- Các mục lớn (`I.`, `II.`, `1.`, `2.1.`) giữ nguyên đánh số và in đậm đúng theo văn bản gốc.
- Chuẩn hóa các ký hiệu đầu dòng đặc biệt: dấu chấm/vuông/hoa thị lạ (``) đổi thành `- ` hoặc `+ `; giữ nguyên dấu tích `✓` nếu nằm trong bảng tiêu chí.
"""

MATH_RULES = """
[QUY TẮC CÔNG THỨC TOÁN HỌC]:
- MỌI công thức toán học, ký hiệu toán (phân số, căn thức, tích phân, tổng, ma trận, chỉ số trên/dưới, ký tự Hy Lạp $\\alpha, \\beta, \\pi$, $\\neq, \\leq, \\geq$) BẮT BUỘC viết bằng LaTeX chuẩn:
  - Công thức cùng dòng: bọc trong `$ ... $` (ví dụ: `$x^2 + \\frac{1}{2}$`).
  - Công thức đứng riêng dòng: bọc trong `$$ ... $$`.
- KHÔNG dùng ký tự Unicode thô cho căn thức hoặc phân số nếu có thể viết bằng LaTeX (`\\sqrt{...}`, `\\frac{a}{b}`).
"""

PROMPTS: dict[PromptMode, str] = {
    "auto": (
        "Hãy chuyển đổi chính xác toàn bộ nội dung các trang tài liệu đính kèm sang Markdown chuẩn.\n"
        + COMMON_CLEANUP_RULES
        + TABLE_RULES
        + ADMIN_LAYOUT_RULES
        + MATH_RULES
        + "\n[ĐẦU RA]: Chỉ trả về nội dung Markdown + HTML `<table>` đã làm sạch, không bọc trong ```markdown."
    ),
    "admin_vn": (
        "Bạn là chuyên gia số hóa văn bản hành chính Việt Nam. Hãy chuyển đổi chính xác toàn bộ nội dung các trang tài liệu đính kèm sang định dạng Markdown kết hợp HTML table.\n"
        + COMMON_CLEANUP_RULES
        + TABLE_RULES
        + ADMIN_LAYOUT_RULES
        + "\n[ĐẦU RA]: Chỉ trả về nội dung văn bản đã trích xuất, không thêm lời mở đầu hay kết luận, không bọc trong ```markdown."
    ),
    "academic_math": (
        "Hãy nhận diện và gõ lại CHÍNH XÁC toàn bộ nội dung tài liệu (văn bản, bảng biểu, công thức toán học) sang Markdown.\n"
        + COMMON_CLEANUP_RULES
        + TABLE_RULES
        + MATH_RULES
        + "\n[ĐẦU RA]: Chỉ trả về nội dung Markdown + LaTeX + HTML `<table>`, không bọc trong ```markdown."
    ),
}


def get_prompt(mode: PromptMode = "auto", custom_instruction: str = "", page_hint: str = "") -> str:
    """Build the final prompt for Gemini."""
    base = PROMPTS.get(mode, PROMPTS["auto"])
    parts = [base]
    if page_hint:
        parts.append(f"\n[NGỮ CẢNH PHÂN ĐOẠN]: {page_hint}")
    if custom_instruction.strip():
        parts.append(f"\n[YÊU CẦU BỔ SUNG TỪ NGƯỜI DÙNG]: {custom_instruction.strip()}")
    return "\n".join(parts)
