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


def _set_cell_width(cell, width_mm: float) -> None:
    cell.width = Mm(width_mm)
    tcPr = cell._tc.get_or_add_tcPr()
    tcW = tcPr.find(qn("w:tcW"))
    if tcW is None:
        tcW = OxmlElement("w:tcW")
        tcPr.append(tcW)
    tcW.set(qn("w:w"), str(int(round(width_mm * 56.6929))))
    tcW.set(qn("w:type"), "dxa")


def _set_run_font(run, font_name: str = "Times New Roman", font_size: float = 13) -> None:
    run.font.name = font_name
    run.font.size = Pt(font_size)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:cs"), font_name)


def _add_run_styled(
    paragraph,
    text: str,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    font_size: float = 13,
):
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.underline = underline
    _set_run_font(run, "Times New Roman", font_size)
    return run


_INLINE_TOKEN_RE = re.compile(
    r"("
    r"\$(?!\$)[^$\n]+?\$"
    r"|<(u|b|strong|i|em)>(.*?)</\2>"
    r"|\*\*\*[^*\n]+?\*\*\*"
    r"|\*\*[^*\n]+?\*\*"
    r"|\*[^*\n]+?\*"
    r"|`[^`\n]+?`"
    r")",
    re.IGNORECASE,
)


def add_inline_content(
    paragraph,
    text: str,
    base_bold: bool = False,
    base_italic: bool = False,
    base_underline: bool = False,
    font_size: float = 13,
) -> None:
    """Parse inline **bold**, *italic*, ***bold+italic***, <u>/<b>/<i>, `code`, and $latex$ math."""
    pos = 0
    for match in _INLINE_TOKEN_RE.finditer(text):
        if match.start() > pos:
            _add_run_styled(
                paragraph,
                text[pos:match.start()],
                bold=base_bold,
                italic=base_italic,
                underline=base_underline,
                font_size=font_size,
            )

        tok = match.group(0)
        html_tag = match.group(2)
        html_inner = match.group(3)

        if tok.startswith("$") and tok.endswith("$"):
            latex_expr = tok[1:-1]
            omml = latex_to_omml_element(latex_expr)
            if omml is not None:
                paragraph._p.append(omml)
            else:
                _add_run_styled(paragraph, tok, base_bold, True, base_underline, font_size)
        elif html_tag is not None:
            t_low = html_tag.lower()
            add_inline_content(
                paragraph,
                html_inner,
                base_bold=base_bold or t_low in ("b", "strong"),
                base_italic=base_italic or t_low in ("i", "em"),
                base_underline=base_underline or t_low == "u",
                font_size=font_size,
            )
        elif tok.startswith("***") and tok.endswith("***"):
            add_inline_content(paragraph, tok[3:-3], True, True, base_underline, font_size)
        elif tok.startswith("**") and tok.endswith("**"):
            add_inline_content(paragraph, tok[2:-2], True, base_italic, base_underline, font_size)
        elif tok.startswith("*") and tok.endswith("*"):
            add_inline_content(paragraph, tok[1:-1], base_bold, True, base_underline, font_size)
        elif tok.startswith("`") and tok.endswith("`"):
            run = paragraph.add_run(tok[1:-1])
            run.bold = base_bold
            run.italic = base_italic
            run.underline = base_underline
            _set_run_font(run, "Consolas", max(font_size - 1, 10))
        pos = match.end()

    if pos < len(text):
        _add_run_styled(
            paragraph,
            text[pos:],
            bold=base_bold,
            italic=base_italic,
            underline=base_underline,
            font_size=font_size,
        )


def _render_html_cell_into_paragraph(
    paragraph,
    node,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    font_size: float = 12,
) -> None:
    """Recursively render HTML inline tags (<b>, <i>, <u>, <br>, text) into a Word paragraph."""
    if isinstance(node, NavigableString):
        txt = str(node)
        if txt:
            add_inline_content(
                paragraph,
                txt,
                base_bold=bold,
                base_italic=italic,
                base_underline=underline,
                font_size=font_size,
            )
        return

    if not isinstance(node, Tag):
        return

    tag = node.name.lower()
    if tag == "br":
        paragraph.add_run("\n")
        return

    is_bold = bold or tag in ("b", "strong")
    is_italic = italic or tag in ("i", "em")
    is_underline = underline or tag == "u"

    for child in node.children:
        _render_html_cell_into_paragraph(
            paragraph, child, is_bold, is_italic, is_underline, font_size
        )


def _extract_styled_lines(cell_tag: Tag) -> list[list[tuple[str, bool, bool, bool]]]:
    """Flatten an HTML cell into logical lines of (text, bold, italic, underline) segments."""
    lines: list[list[tuple[str, bool, bool, bool]]] = [[]]

    def _walk(node, b: bool, it: bool, u: bool) -> None:
        if isinstance(node, NavigableString):
            txt = str(node).replace("\r\n", "\n").replace("\r", "\n")
            if not txt:
                return
            parts = txt.split("\n")
            for idx, part in enumerate(parts):
                if idx > 0:
                    lines.append([])
                if part:
                    lines[-1].append((part, b, it, u))
            return

        if not isinstance(node, Tag):
            return

        tag = node.name.lower()
        if tag == "br":
            lines.append([])
            return

        is_block = tag in ("p", "div", "li")
        if is_block and lines[-1]:
            lines.append([])

        nb = b or tag in ("b", "strong")
        ni = it or tag in ("i", "em")
        nu = u or tag == "u"

        for child in node.children:
            _walk(child, nb, ni, nu)

        if is_block:
            lines.append([])

    _walk(cell_tag, False, False, False)

    # Clean whitespace per line while preserving intentional empty lines (e.g. signature gap)
    cleaned: list[list[tuple[str, bool, bool, bool]]] = []
    for segs in lines:
        raw = "".join(s[0] for s in segs)
        if not raw.strip():
            cleaned.append([])
        else:
            # Trim leading whitespace on first segment and trailing whitespace on last segment
            norm = list(segs)
            t0, b0, i0, u0 = norm[0]
            norm[0] = (t0.lstrip(), b0, i0, u0)
            tl, bl, il, ul = norm[-1]
            norm[-1] = (tl.rstrip(), bl, il, ul)
            cleaned.append([s for s in norm if s[0]])

    # Strip leading/trailing completely empty lines
    while cleaned and not cleaned[0]:
        cleaned.pop(0)
    while cleaned and not cleaned[-1]:
        cleaned.pop()
    return cleaned


def _render_styled_line(
    paragraph,
    segs: list[tuple[str, bool, bool, bool]],
    font_size: float = 13,
    force_bold: Optional[bool] = None,
    force_italic: Optional[bool] = None,
) -> None:
    for txt, b, it, u in segs:
        add_inline_content(
            paragraph,
            txt,
            base_bold=b if force_bold is None else force_bold,
            base_italic=it if force_italic is None else force_italic,
            base_underline=u,
            font_size=font_size,
        )


def _set_table_fixed_widths(table, col_widths_mm: tuple[float, ...]) -> None:
    """Force fixed table layout and explicit tblGrid/tblW so Word honors exact column widths."""
    tbl = table._tbl
    tblPr = tbl.tblPr
    total_dxa = sum(int(round(w * 56.6929)) for w in col_widths_mm)

    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(total_dxa))
    tblW.set(qn("w:type"), "dxa")

    tblLayout = tblPr.find(qn("w:tblLayout"))
    if tblLayout is None:
        tblLayout = OxmlElement("w:tblLayout")
        tblPr.append(tblLayout)
    tblLayout.set(qn("w:type"), "fixed")

    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    for w_mm in col_widths_mm:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(int(round(w_mm * 56.6929))))
        new_grid.append(gc)
    tblPr.addnext(new_grid)


def _add_centered_rule(cell, indent_mm: float = 18.0, space_after_pt: float = 4.0) -> None:
    """Add a tight, crisp centered horizontal divider line directly under header text."""
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.left_indent = Mm(indent_mm)
    p.paragraph_format.right_indent = Mm(indent_mm)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after_pt)
    pPr = p._p.get_or_add_pPr()
    spacing = pPr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        pPr.append(spacing)
    spacing.set(qn("w:line"), "60")  # 3pt exact height so the line sits snugly under text
    spacing.set(qn("w:lineRule"), "exact")
    r = p.add_run("")
    _set_run_font(r, "Times New Roman", 2)
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        "</w:pBdr>"
    )
    pPr.append(pBdr)


def _normalize_header_blank_spaces(text: str) -> str:
    """Preserve blank fill-in spaces in 'Số:       /VNPT...' and 'ngày      tháng ...'."""
    text = re.sub(r"\b(Số\s*:)\s*(/)", r"\1        \2", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(ngày)\s+(tháng)\b", r"\1      \2", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(tháng)\s+(năm)\b", r"\1      \2", text, flags=re.IGNORECASE)
    return text


def _add_page_number_footer(section) -> None:
    """Add centered page numbering in the footer starting from page 2 (VNPT standard)."""
    section.different_first_page_header_footer = True
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(0)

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
    _set_run_font(run_num, "Times New Roman", 12)

    run_end = p.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def _render_header_nd30(doc: Document, table_tag: Tag) -> None:
    """Render VNPT / ND30 2-column administrative header with exact fixed widths and tight rules."""
    tr_tags = table_tag.find_all("tr")
    if not tr_tags:
        return

    # Normalize into top row (agency / national motto) and optional bottom row (Số/V/v / date)
    top_left: list[list[tuple[str, bool, bool, bool]]] = []
    top_right: list[list[tuple[str, bool, bool, bool]]] = []
    bot_left: list[list[tuple[str, bool, bool, bool]]] = []
    bot_right: list[list[tuple[str, bool, bool, bool]]] = []

    if len(tr_tags) >= 2:
        c_top = tr_tags[0].find_all(["td", "th"])
        c_bot = tr_tags[1].find_all(["td", "th"])
        if len(c_top) >= 1:
            top_left = _extract_styled_lines(c_top[0])
        if len(c_top) >= 2:
            top_right = _extract_styled_lines(c_top[1])
        if len(c_bot) >= 1:
            bot_left = _extract_styled_lines(c_bot[0])
        if len(c_bot) >= 2:
            bot_right = _extract_styled_lines(c_bot[1])
    else:
        cells = tr_tags[0].find_all(["td", "th"])
        if len(cells) >= 1:
            left_lines = _extract_styled_lines(cells[0])
            in_bot = False
            for line in left_lines:
                txt = "".join(s[0] for s in line).strip()
                if not txt:
                    continue
                if re.match(r"^(Số\s*:|V/v\b)", txt, re.IGNORECASE):
                    in_bot = True
                (bot_left if in_bot else top_left).append(line)
        if len(cells) >= 2:
            right_lines = _extract_styled_lines(cells[1])
            in_bot = False
            for line in right_lines:
                txt = "".join(s[0] for s in line).strip()
                if not txt:
                    continue
                if re.search(r"ngày\s+.*tháng|năm\s+20\d\d", txt, re.IGNORECASE):
                    in_bot = True
                (bot_right if in_bot else top_right).append(line)

    # Merge multi-line V/v lines into a single smooth paragraph so Word wraps naturally without orphan words
    merged_bot_left: list[list[tuple[str, bool, bool, bool]]] = []
    in_vv = False
    for line in bot_left:
        if not line:
            continue
        txt = "".join(s[0] for s in line).strip()
        if re.match(r"^V/v\b", txt, re.IGNORECASE):
            in_vv = True
            merged_bot_left.append(list(line))
        elif in_vv and merged_bot_left:
            merged_bot_left[-1].append((" ", False, False, False))
            merged_bot_left[-1].extend(line)
        else:
            merged_bot_left.append(list(line))
    bot_left = merged_bot_left

    has_bot = bool(bot_left or bot_right)
    num_rows = 2 if has_bot else 1
    word_table = doc.add_table(rows=num_rows, cols=2)
    word_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    word_table.autofit = False
    _remove_table_borders(word_table)

    # Left 64mm, Right 98mm (Total 162mm) — guarantees 1-line Quốc hiệu matching VNPT Word templates
    col_widths = (64.0, 98.0)
    _set_table_fixed_widths(word_table, col_widths)

    # Row 0: Issuing Agency (Left, 12pt) & Quốc hiệu (12pt Bold) / Tiêu ngữ (13pt Bold) (Right)
    for c_idx, lines_data in enumerate((top_left, top_right)):
        w_cell = word_table.cell(0, c_idx)
        _set_cell_width(w_cell, col_widths[c_idx])
        w_cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_margins(w_cell, top=0, bottom=0, left=20, right=20)

        non_empty = [ln for ln in lines_data if ln]
        for l_idx, segs in enumerate(non_empty):
            p = w_cell.paragraphs[0] if l_idx == 0 else w_cell.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.05
            line_txt = "".join(s[0] for s in segs).strip()
            if c_idx == 1 and re.search(r"Độc\s+lập", line_txt, re.IGNORECASE):
                _render_styled_line(p, segs, font_size=13, force_bold=True)
            elif c_idx == 1 and re.search(r"CỘNG\s+H[ÒO]A", line_txt, re.IGNORECASE):
                _render_styled_line(p, segs, font_size=12, force_bold=True)
            else:
                _render_styled_line(p, segs, font_size=12)

        # Centered horizontal divider snugly under agency name (~32mm) and under Tiêu ngữ (~54mm)
        if non_empty:
            _add_centered_rule(w_cell, indent_mm=16.0 if c_idx == 0 else 22.0, space_after_pt=4.0)

    # Row 1: Số (13pt) & V/v (12pt) (Left) | Địa danh, ngày tháng năm (13pt Italic) (Right)
    if has_bot:
        for c_idx, lines_data in enumerate((bot_left, bot_right)):
            w_cell = word_table.cell(1, c_idx)
            _set_cell_width(w_cell, col_widths[c_idx])
            w_cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_margins(w_cell, top=20, bottom=0, left=20, right=20)

            non_empty = [ln for ln in lines_data if ln]
            for l_idx, segs in enumerate(non_empty):
                p = w_cell.paragraphs[0] if l_idx == 0 else w_cell.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(2 if l_idx == 0 else 2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.12
                norm_segs = [(_normalize_header_blank_spaces(t), b, it, u) for t, b, it, u in segs]
                line_txt = "".join(s[0] for s in norm_segs).strip()
                if c_idx == 0 and re.match(r"^V/v\b", line_txt, re.IGNORECASE):
                    _render_styled_line(p, norm_segs, font_size=12)
                elif c_idx == 1:
                    _render_styled_line(p, norm_segs, font_size=13, force_italic=True)
                else:
                    _render_styled_line(p, norm_segs, font_size=13)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _render_sign_nd30(doc: Document, table_tag: Tag) -> None:
    """Render VNPT / ND30 2-column Nơi nhận (left) and Signature block (right)."""
    tr_tags = table_tag.find_all("tr")
    if not tr_tags:
        return

    word_table = doc.add_table(rows=len(tr_tags), cols=2)
    word_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    word_table.autofit = False
    _remove_table_borders(word_table)

    col_widths = (90.0, 72.0)  # Wider left column for Nơi nhận per VNPT templates
    _set_table_fixed_widths(word_table, col_widths)

    for r_idx, tr in enumerate(tr_tags):
        cells = tr.find_all(["td", "th"])
        for c_idx in range(min(2, len(cells))):
            w_cell = word_table.cell(r_idx, c_idx)
            _set_cell_width(w_cell, col_widths[c_idx])
            w_cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_margins(w_cell, top=40, bottom=20, left=30, right=30)

            lines_data = _extract_styled_lines(cells[c_idx])
            if not lines_data:
                continue

            if c_idx == 0:
                # Left column: Nơi nhận (12pt Bold+Italic), recipients (11pt Regular hanging), Số eOffice (11pt Bold)
                p_idx = 0
                for segs in lines_data:
                    if not segs:
                        continue
                    p = w_cell.paragraphs[0] if p_idx == 0 else w_cell.add_paragraph()
                    p_idx += 1
                    line_txt = "".join(s[0] for s in segs).strip()

                    if re.match(r"^Nơi\s+nhận\s*:?", line_txt, re.IGNORECASE):
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        p.paragraph_format.space_before = Pt(0)
                        p.paragraph_format.space_after = Pt(2)
                        p.paragraph_format.line_spacing = 1.1
                        _render_styled_line(p, segs, font_size=12, force_bold=True, force_italic=True)
                    elif re.match(r"^Số\s+e?of", line_txt, re.IGNORECASE):
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        p.paragraph_format.space_before = Pt(4)
                        p.paragraph_format.space_after = Pt(0)
                        p.paragraph_format.line_spacing = 1.1
                        _render_styled_line(p, segs, font_size=11, force_bold=True)
                    else:
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        p.paragraph_format.space_before = Pt(0)
                        p.paragraph_format.space_after = Pt(1)
                        p.paragraph_format.line_spacing = 1.1
                        if line_txt.startswith(("-", "+", "•")):
                            p.paragraph_format.left_indent = Mm(5)
                            p.paragraph_format.first_line_indent = Mm(-3)
                        _render_styled_line(p, segs, font_size=11)
            else:
                # Right column: Signer title (13pt Bold CENTER), signing space, signer name (13pt Bold CENTER)
                for l_idx, segs in enumerate(lines_data):
                    p = w_cell.paragraphs[0] if l_idx == 0 else w_cell.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(1.5)
                    p.paragraph_format.line_spacing = 1.1
                    if not segs:
                        r = p.add_run("")
                        _set_run_font(r, "Times New Roman", 13)
                    else:
                        _render_styled_line(p, segs, font_size=13)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _render_layout_2col(doc: Document, table_tag: Tag) -> None:
    """Dispatch borderless 2-column ND30/VNPT header or signature/Nơi nhận block."""
    classes = table_tag.get("class") or []
    raw_text = table_tag.get_text(" ", strip=True).upper()
    is_header_nd30 = "header-nd30" in classes or (
        "CỘNG HÒA XÃ HỘI" in raw_text or "CỘNG HOÀ XÃ HỘI" in raw_text or "ĐỘC LẬP" in raw_text
    )
    if is_header_nd30:
        _render_header_nd30(doc, table_tag)
    else:
        _render_sign_nd30(doc, table_tag)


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
        trPr = word_table.rows[r_idx]._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        row_has_th = any(
            grid[r_idx][c] is not None and grid[r_idx][c]["is_header"]
            for c in range(min(max_cols, len(grid[r_idx])))
        )
        if row_has_th and r_idx <= 1:
            trPr.append(OxmlElement("w:tblHeader"))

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
            p.paragraph_format.line_spacing = 1.1

            if info["is_header"]:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _set_cell_shading(target_cell, "EEF2F6")
                _render_html_cell_into_paragraph(p, info["tag"], bold=True, font_size=12)
            else:
                _render_html_cell_into_paragraph(p, info["tag"], bold=False, font_size=12)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _merge_adjacent_html_tables(text: str) -> str:
    """Merge consecutive data <table> blocks separated only by whitespace if headers match."""
    pattern = re.compile(r"(<table\b[^>]*>.*?</table>)\s*(<table\b[^>]*>.*?</table>)", re.DOTALL | re.IGNORECASE)

    def _try_merge(match: re.Match) -> str:
        t1_html, t2_html = match.group(1), match.group(2)
        if "layout-2col" in t1_html or "layout-2col" in t2_html:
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
        trPr = table.rows[r_idx]._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            _set_cell_margins(cell, top=50, bottom=50, left=80, right=80)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.1
            is_header = r_idx == 0
            if is_header:
                _set_cell_shading(cell, "EEF2F6")
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_inline_content(p, val, base_bold=is_header, font_size=12)

    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def export_markdown_to_docx(
    content: str,
    output_path: str,
    image_paths: Optional[list[str]] = None,
    include_original_images: bool = False,
) -> str:
    """Export structured Markdown + HTML tables + LaTeX math into a formatted .docx file."""
    doc = Document()

    # Standard A4 page setup matching VNPT administrative Word templates (Top/Bottom/Right 2cm, Left 3cm)
    for section in doc.sections:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.top_margin = Mm(20)
        section.bottom_margin = Mm(20)
        section.left_margin = Mm(30)
        section.right_margin = Mm(20)
        _add_page_number_footer(section)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(13)
    norm_rPr = normal_style._element.get_or_add_rPr()
    norm_rFonts = norm_rPr.find(qn("w:rFonts"))
    if norm_rFonts is None:
        norm_rFonts = OxmlElement("w:rFonts")
        norm_rPr.insert(0, norm_rFonts)
    norm_rFonts.set(qn("w:ascii"), "Times New Roman")
    norm_rFonts.set(qn("w:hAnsi"), "Times New Roman")
    norm_rFonts.set(qn("w:cs"), "Times New Roman")

    if include_original_images and image_paths:
        h = doc.add_heading("Hình ảnh gốc", level=1)
        for run in h.runs:
            _set_run_font(run, "Times New Roman", 14)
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
                p.paragraph_format.line_spacing = 1.15
                if level == 1:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    add_inline_content(p, title_text, base_bold=True, font_size=14)
                elif level == 2:
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    p.paragraph_format.first_line_indent = Mm(10)
                    add_inline_content(p, title_text, base_bold=True, font_size=13)
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    p.paragraph_format.first_line_indent = Mm(10)
                    add_inline_content(p, title_text, base_bold=True, font_size=13)
                i += 1
                continue

            # Kính gửi line (centered 14pt per VNPT administrative templates)
            if re.match(r"^(\*{0,3}|<[^>]+>)*Kính\s+gửi\s*:", line, re.IGNORECASE):
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(6)
                p.paragraph_format.line_spacing = 1.2
                add_inline_content(p, line, font_size=14)
                i += 1
                continue

            # Bullet list (- , + , * , • )
            bullet_match = re.match(r"^([-+*•])\s+(.+)$", line)
            if bullet_match:
                marker = "+" if bullet_match.group(1) == "+" else "-"
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.left_indent = Mm(10)
                p.paragraph_format.first_line_indent = Mm(-4)
                p.paragraph_format.space_before = Pt(1.5)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.15
                _add_run_styled(p, f"{marker} ", font_size=13)
                add_inline_content(p, bullet_match.group(2), font_size=13)
                i += 1
                continue

            # Regular body paragraph (VNPT standard: 13pt Times New Roman, Justify, 1.0cm first-line indent, 1.15 spacing)
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.first_line_indent = Mm(10)
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            add_inline_content(p, line, font_size=13)
            i += 1

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    doc.save(output_path)
    return output_path
