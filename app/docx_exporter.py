"""Rich DOCX exporter supporting Vietnamese admin layouts, merged HTML tables, and native Word OMML equations."""

import os
import re
from typing import Optional
from bs4 import BeautifulSoup, Tag, NavigableString
from docx import Document
from docx.shared import Inches, Pt, Mm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls
import latex2mathml.converter
from lxml import etree

# Standard Office MathML-to-OMML XSLT paths on Windows
_MML2OMML_CANDIDATES = [
    r"C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL",
    r"C:\Program Files (x86)\Microsoft Office\root\Office16\MML2OMML.XSL",
    r"C:\Program Files\Microsoft Office\Office16\MML2OMML.XSL",
    r"C:\Program Files\Microsoft Office\root\Office15\MML2OMML.XSL",
]

_XSLT_TRANSFORM: Optional[etree.XSLT] = None
for _path in _MML2OMML_CANDIDATES:
    if os.path.exists(_path):
        try:
            _XSLT_TRANSFORM = etree.XSLT(etree.parse(_path))
            break
        except Exception:
            pass


def latex_to_omml_element(latex_expr: str) -> Optional[etree._Element]:
    """Convert a LaTeX math expression into a Word OMML (<m:oMath>) XML element."""
    if _XSLT_TRANSFORM is None:
        return None
    try:
        mathml_str = latex2mathml.converter.convert(latex_expr.strip())
        mathml_tree = etree.fromstring(mathml_str.encode("utf-8"))
        omml_tree = _XSLT_TRANSFORM(mathml_tree)
        return omml_tree.getroot()
    except Exception:
        return None


def _set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _remove_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def _set_cell_margins(cell, top=60, bottom=60, left=100, right=100) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _add_run_styled(paragraph, text: str, bold: bool = False, italic: bool = False, font_size: int = 13):
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.name = "Times New Roman"
    run.font.size = Pt(font_size)
    return run


def add_inline_content(paragraph, text: str, base_bold: bool = False, base_italic: bool = False, font_size: int = 13) -> None:
    """Parse inline **bold**, *italic*, `code`, and $latex$ math into a Word paragraph."""
    # Tokenize math ($...$), bold (**...**), italic (*...*)
    token_pattern = re.compile(
        r"(\$(?!\$)[^$\n]+?\$|\*\*[^*\n]+?\*\*|\*[^*\n]+?\*|`[^`\n]+?`)"
    )
    pos = 0
    for match in token_pattern.finditer(text):
        if match.start() > pos:
            _add_run_styled(paragraph, text[pos:match.start()], base_bold, base_italic, font_size)

        tok = match.group(0)
        if tok.startswith("$") and tok.endswith("$"):
            latex_expr = tok[1:-1]
            omml = latex_to_omml_element(latex_expr)
            if omml is not None:
                paragraph._p.append(omml)
            else:
                _add_run_styled(paragraph, tok, base_bold, True, font_size)
        elif tok.startswith("**") and tok.endswith("**"):
            _add_run_styled(paragraph, tok[2:-2], True, base_italic, font_size)
        elif tok.startswith("*") and tok.endswith("*"):
            _add_run_styled(paragraph, tok[1:-1], base_bold, True, font_size)
        elif tok.startswith("`") and tok.endswith("`"):
            run = paragraph.add_run(tok[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(max(font_size - 1, 10))
        pos = match.end()

    if pos < len(text):
        _add_run_styled(paragraph, text[pos:], base_bold, base_italic, font_size)


def _render_html_cell_into_paragraph(paragraph, node, bold: bool = False, italic: bool = False, font_size: int = 11) -> None:
    """Recursively render HTML inline tags (<b>, <i>, <br>, text) into a Word paragraph."""
    if isinstance(node, NavigableString):
        txt = str(node)
        if txt:
            add_inline_content(paragraph, txt, base_bold=bold, base_italic=italic, font_size=font_size)
        return

    if not isinstance(node, Tag):
        return

    tag = node.name.lower()
    if tag == "br":
        paragraph.add_run("\n")
        return

    is_bold = bold or tag in ("b", "strong")
    is_italic = italic or tag in ("i", "em")

    for child in node.children:
        _render_html_cell_into_paragraph(paragraph, child, is_bold, is_italic, font_size)


def _add_page_number_header(section) -> None:
    """Add centered page numbering in the top header starting from page 2 (ND30/2020)."""
    section.different_first_page_header_footer = True
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)

    run_begin = p.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    run_instr._r.append(instr)

    run_sep = p.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    run_num = p.add_run("2")
    run_num.font.name = "Times New Roman"
    run_num.font.size = Pt(13)

    run_end = p.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def _render_layout_2col(doc: Document, table_tag: Tag) -> None:
    """Render a borderless 2-column ND30/QD255 administrative header or signature block."""
    rows = table_tag.find_all("tr")
    if not rows:
        return

    classes = table_tag.get("class") or []
    raw_text = table_tag.get_text(" ", strip=True).upper()
    is_header_nd30 = "header-nd30" in classes or ("CỘNG HÒA XÃ HỘI" in raw_text or "ĐỘC LẬP" in raw_text)

    word_table = doc.add_table(rows=len(rows), cols=2)
    word_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    word_table.autofit = False
    _remove_table_borders(word_table)

    col_widths = (Mm(68), Mm(97)) if is_header_nd30 else (Mm(82), Mm(83))

    for r_idx, tr in enumerate(rows):
        cells = tr.find_all(["td", "th"])
        for c_idx in range(min(2, len(cells))):
            w_cell = word_table.cell(r_idx, c_idx)
            w_cell.width = col_widths[c_idx]
            w_cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_margins(w_cell, top=20, bottom=20, left=30, right=30)
            p = w_cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            if is_header_nd30:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                font_sz = 13
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx == 1 else WD_ALIGN_PARAGRAPH.LEFT
                font_sz = 13 if c_idx == 1 else 12
            _render_html_cell_into_paragraph(p, cells[c_idx], font_size=font_sz)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(6)


def _render_html_table(doc: Document, table_tag: Tag) -> None:
    """Render an HTML <table> with full colspan and rowspan support."""
    tr_tags = table_tag.find_all("tr")
    if not tr_tags:
        return

    # Build a 2D occupancy grid to resolve rowspan/colspan
    grid: list[list[Optional[dict]]] = []
    max_cols = 0

    for r_idx, tr in enumerate(tr_tags):
        while len(grid) <= r_idx:
            grid.append([])

        c_idx = 0
        for cell_tag in tr.find_all(["td", "th"]):
            while c_idx < len(grid[r_idx]) and grid[r_idx][c_idx] is not None:
                c_idx += 1

            colspan = max(1, int(cell_tag.get("colspan", 1) or 1))
            rowspan = max(1, int(cell_tag.get("rowspan", 1) or 1))
            is_header = cell_tag.name.lower() == "th"

            for dr in range(rowspan):
                while len(grid) <= r_idx + dr:
                    grid.append([])
                while len(grid[r_idx + dr]) < c_idx + colspan:
                    grid[r_idx + dr].append(None)
                for dc in range(colspan):
                    grid[r_idx + dr][c_idx + dc] = {
                        "tag": cell_tag,
                        "is_origin": (dr == 0 and dc == 0),
                        "rowspan": rowspan,
                        "colspan": colspan,
                        "is_header": is_header,
                    }

            max_cols = max(max_cols, c_idx + colspan)
            c_idx += colspan

    num_rows = len(grid)
    if num_rows == 0 or max_cols == 0:
        return

    word_table = doc.add_table(rows=num_rows, cols=max_cols)
    word_table.style = "Table Grid"
    word_table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for r_idx in range(num_rows):
        for c_idx in range(max_cols):
            if c_idx >= len(grid[r_idx]):
                continue
            info = grid[r_idx][c_idx]
            if info is None or not info["is_origin"]:
                continue

            rs = info["rowspan"]
            cs = info["colspan"]
            target_cell = word_table.cell(r_idx, c_idx)
            if rs > 1 or cs > 1:
                end_r = min(r_idx + rs - 1, num_rows - 1)
                end_c = min(c_idx + cs - 1, max_cols - 1)
                target_cell.merge(word_table.cell(end_r, end_c))

            target_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_margins(target_cell, top=50, bottom=50, left=80, right=80)

            p = target_cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)

            if info["is_header"]:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _set_cell_shading(target_cell, "EEF2F6")
                _render_html_cell_into_paragraph(p, info["tag"], bold=True, font_size=11)
            else:
                _render_html_cell_into_paragraph(p, info["tag"], bold=False, font_size=11)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _merge_adjacent_html_tables(text: str) -> str:
    """Merge consecutive data <table> blocks separated only by whitespace if headers match."""
    pattern = re.compile(r"(<table\b[^>]*>.*?</table>)\s*(<table\b[^>]*>.*?</table>)", re.DOTALL | re.IGNORECASE)

    def _try_merge(match: re.Match) -> str:
        t1_html, t2_html = match.group(1), match.group(2)
        if 'class="layout-2col"' in t1_html or 'class="layout-2col"' in t2_html:
            return match.group(0)

        s1 = BeautifulSoup(t1_html, "lxml").find("table")
        s2 = BeautifulSoup(t2_html, "lxml").find("table")
        if not s1 or not s2:
            return match.group(0)

        rows1 = s1.find_all("tr")
        rows2 = s2.find_all("tr")
        if not rows1 or not rows2:
            return match.group(0)

        cols1 = len(rows1[0].find_all(["th", "td"]))
        cols2 = len(rows2[0].find_all(["th", "td"]))
        if cols1 != cols2:
            return match.group(0)

        # If first row of table 2 equals first row of table 1 (repeated header), drop it
        h1 = [c.get_text(strip=True) for c in rows1[0].find_all(["th", "td"])]
        h2 = [c.get_text(strip=True) for c in rows2[0].find_all(["th", "td"])]
        data_rows2 = rows2[1:] if h1 == h2 else rows2

        tbody1 = s1.find("tbody") or s1
        for r in data_rows2:
            tbody1.append(r)
        return str(s1)

    # Repeat until no more merges
    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(_try_merge, text)
    return text


def _render_markdown_table(doc: Document, table_lines: list[str]) -> None:
    """Fallback renderer for Markdown |...| tables."""
    rows_data: list[list[str]] = []
    for line in table_lines:
        if re.match(r"^\s*\|[\s\-:]+\|\s*$", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells:
            rows_data.append(cells)

    if not rows_data:
        return

    num_cols = max(len(r) for r in rows_data)
    table = doc.add_table(rows=len(rows_data), cols=num_cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for r_idx, row in enumerate(rows_data):
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            _set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            is_header = r_idx == 0
            if is_header:
                _set_cell_shading(cell, "EEF2F6")
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_inline_content(p, val, base_bold=is_header, font_size=11)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def export_markdown_to_docx(
    content: str,
    output_path: str,
    image_paths: Optional[list[str]] = None,
    include_original_images: bool = False,
) -> str:
    """Export structured Markdown + HTML tables + LaTeX math into a formatted .docx file."""
    doc = Document()

    # Standard A4 page setup per Nghị định 30/2020/NĐ-CP & QĐ 255 VNPT
    for section in doc.sections:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.top_margin = Mm(20)
        section.bottom_margin = Mm(20)
        section.left_margin = Mm(30)
        section.right_margin = Mm(15)
        _add_page_number_header(section)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(14)

    if include_original_images and image_paths:
        h = doc.add_heading("Hình ảnh gốc", level=1)
        for run in h.runs:
            run.font.name = "Times New Roman"
        for idx, img_path in enumerate(image_paths, start=1):
            if os.path.exists(img_path):
                doc.add_paragraph(f"Ảnh {idx}: {os.path.basename(img_path)}")
                doc.add_picture(img_path, width=Inches(5.8))
        doc.add_page_break()

    content = _merge_adjacent_html_tables(content)

    # Split content by HTML <table ...>...</table> blocks first
    table_split_re = re.compile(r"(<table\b[^>]*>.*?</table>)", re.DOTALL | re.IGNORECASE)
    segments = table_split_re.split(content)

    for seg in segments:
        if not seg.strip():
            continue

        if seg.lstrip().lower().startswith("<table"):
            soup = BeautifulSoup(seg, "lxml")
            table_tag = soup.find("table")
            if table_tag:
                classes = table_tag.get("class") or []
                if "layout-2col" in classes:
                    _render_layout_2col(doc, table_tag)
                else:
                    _render_html_table(doc, table_tag)
            continue

        # Process non-table Markdown segment line by line
        lines = seg.splitlines()
        i = 0
        while i < len(lines):
            raw_line = lines[i]
            line = raw_line.strip()
            if not line:
                i += 1
                continue

            # Display math block $$...$$
            if line.startswith("$$"):
                math_lines = [line]
                if not (line.endswith("$$") and len(line) > 4):
                    i += 1
                    while i < len(lines):
                        math_lines.append(lines[i].strip())
                        if lines[i].strip().endswith("$$"):
                            break
                        i += 1
                expr = "\n".join(math_lines).strip().strip("$").strip()
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                omml = latex_to_omml_element(expr)
                if omml is not None:
                    omath_para = OxmlElement("m:oMathPara")
                    omath_para.append(omml)
                    p._p.append(omath_para)
                else:
                    _add_run_styled(p, f"$${expr}$$", italic=True, font_size=13)
                i += 1
                continue

            # Markdown table fallback
            if "|" in line and len(line.split("|")) >= 3:
                md_table_lines = []
                while i < len(lines) and "|" in lines[i]:
                    md_table_lines.append(lines[i])
                    i += 1
                _render_markdown_table(doc, md_table_lines)
                continue

            # Headings
            heading_match = re.match(r"^(#{1,4})\s+(.+)$", line)
            if heading_match:
                level = len(heading_match.group(1))
                title_text = heading_match.group(2).strip()
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(4)
                if level == 1:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    add_inline_content(p, title_text, base_bold=True, font_size=15)
                elif level == 2:
                    add_inline_content(p, title_text, base_bold=True, font_size=14)
                else:
                    add_inline_content(p, title_text, base_bold=True, font_size=13)
                i += 1
                continue

            # Bullet list
            bullet_match = re.match(r"^[-+*•]\s+(.+)$", line)
            if bullet_match:
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Mm(6)
                p.paragraph_format.first_line_indent = Mm(-4)
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(2)
                _add_run_styled(p, "- ", font_size=13)
                add_inline_content(p, bullet_match.group(1), font_size=13)
                i += 1
                continue

            # Regular paragraph (ND30: 14pt Times New Roman, 1.15 spacing)
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            add_inline_content(p, line, font_size=14)
            i += 1

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    doc.save(output_path)
    return output_path
