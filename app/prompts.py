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
- Giữ nguyên định dạng in đậm (`<b>`), in nghiêng (`<i>`), gạch chân (`<u>`) bên trong từng ô bảng đúng như văn bản gốc.
- Giữ nguyên toàn bộ số liệu, tọa độ, mã trạm, cú pháp tin nhắn, đơn vị, ngày tháng chính xác tuyệt đối.
"""

ADMIN_LAYOUT_RULES = """
[QUY TẮC BỐ CỤC & ĐỊNH DẠNG CHUẨN NGHỊ ĐỊNH 30/2020/NĐ-CP & MẪU VĂN BẢN VNPT]:
1. **Phần đầu văn bản (Quốc hiệu, Tiêu ngữ, Cơ quan ban hành, Số/Ký hiệu, Trích yếu, Địa danh ngày tháng)** BẮT BUỘC bọc trong bảng 2 hàng × 2 cột:
   ```html
   <table class="layout-2col header-nd30">
     <tr>
       <td>TẬP ĐOÀN<br>BƯU CHÍNH VIỄN THÔNG<br>VIỆT NAM<br><b>TỔNG CÔNG TY<br>DỊCH VỤ VIỄN THÔNG</b></td>
       <td><b>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</b><br><b>Độc lập - Tự do - Hạnh phúc</b></td>
     </tr>
     <tr>
       <td>Số: .../VNPT VNP-...<br>V/v: ...</td>
       <td><i>Hà Nội, ngày ... tháng ... năm ...</i></td>
     </tr>
   </table>
   ```
   - Cơ quan chủ quản: chữ IN HOA, thường (KHÔNG đậm).
   - Cơ quan ban hành: chữ IN HOA, in đậm `<b>...</b>`.
   - Quốc hiệu (`CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM`) và Tiêu ngữ (`Độc lập - Tự do - Hạnh phúc`): in đậm `<b>...</b>`.
   - `Số: ...` và `V/v: ...`: chữ thường (không đậm, không nghiêng). **TUYỆT ĐỐI KHÔNG** chèn `<br>` ngắt dòng thủ công bên trong nội dung `V/v ...` (viết liền 1 dòng để Word tự xuống dòng đẹp). Nếu số văn bản hoặc ngày đang để trống, giữ nguyên khoảng trắng giữa `Số:` và `/` hoặc giữa `ngày` và `tháng`.
   - Địa danh, ngày tháng năm: in nghiêng `<i>...</i>` (không đậm).
   - Nếu là văn bản có tên loại riêng (QUYẾT ĐỊNH, THÔNG BÁO, BÁO CÁO, TỜ TRÌNH, PHỤ LỤC) thì hàng 2 cột trái chỉ ghi `Số: ...`, còn tên loại văn bản đặt bên dưới bảng bằng `# TÊN LOẠI VĂN BẢN` và trích yếu ở dòng ngay dưới bằng `**...**`.

2. **Dòng Kính gửi:** Giữ nguyên dòng bắt đầu bằng `Kính gửi: ...` đứng riêng một đoạn (không in đậm nếu bản gốc không đậm).

3. **Định dạng in đậm, in nghiêng, gạch chân trong thân văn bản:**
   - PHẢI bảo toàn chính xác định dạng của văn bản gốc:
     - In đậm: `**nội dung**`
     - In nghiêng: `*nội dung*`
     - Vừa in đậm vừa in nghiêng: `***nội dung***`
     - Gạch chân: `<u>nội dung</u>` (có thể kết hợp `<u>**Lưu ý:**</u>`, `<u>*Ví dụ:*</u>`)
   - Các mục lớn (`I.`, `II.`, `1.`, `1.1.`, `2.`, tiêu đề mục) giữ nguyên đánh số và in đậm đúng theo bản gốc.
   - Chuẩn hóa các ký hiệu đầu dòng đặc biệt (``, `▪`, ``) thành `- ` hoặc `+ `; giữ nguyên dấu tích `✓` nếu nằm trong bảng tiêu chí.

4. **Phần chân trang / Nơi nhận và Chữ ký ở cuối văn bản** BẮT BUỘC bọc trong bảng 1 hàng × 2 cột:
   ```html
   <table class="layout-2col sign-nd30">
     <tr>
       <td><b><i>Nơi nhận:</i></b><br>- Như trên;<br>- ... (để b/c);<br>- ... (để p/h);<br>- Lưu: VT, ...<br><b>Số eOffice: .../VBĐT.</b></td>
       <td><b>TUQ. TỔNG GIÁM ĐỐC</b><br><b>KT. GIÁM ĐỐC ...</b><br><b>PHÓ GIÁM ĐỐC</b><br><br><br><br><b>Họ và Tên</b></td>
     </tr>
   </table>
   ```
   - Cột trái: `<b><i>Nơi nhận:</i></b>` (đậm + nghiêng), mỗi nơi nhận một dòng bắt đầu bằng `- ` (chữ thường), nếu văn bản gốc có dòng `Số eOffice: ...` ở dưới cùng cột trái thì giữ nguyên và bọc trong `<b>...</b>` (chỉ bỏ dòng footer hệ thống dài `ID: ... – Hệ thống Quản lý văn bản...`).
   - Cột phải: chức danh ký và họ tên người ký in đậm `<b>...</b>`, ngăn cách nhau bằng `<br><br><br><br>`.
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
