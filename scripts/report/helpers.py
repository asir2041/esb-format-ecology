"""Формирование пояснительной записки по ГОСТ (python-docx)."""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FIG_DIR = Path(__file__).resolve().parents[2] / "docs" / "figures"

TNR = "Times New Roman"
MONO = "Consolas"


def _set_run_font(run, name=TNR, size=14, bold=False, italic=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)


def _set_style_font(style, name=TNR, size=14, bold=False):
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)


def _outline(style, level: int):
    ppr = style.element.get_or_add_pPr()
    for old in ppr.findall(qn("w:outlineLvl")):
        ppr.remove(old)
    el = OxmlElement("w:outlineLvl")
    el.set(qn("w:val"), str(level))
    ppr.append(el)


def setup_document(author: str = "") -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(2.54)
    sec.right_margin = Cm(2.54)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    _set_style_font(normal, TNR, 14)
    pf = normal.paragraph_format
    pf.line_spacing = 1.15
    pf.first_line_indent = Cm(0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(6)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for name, level, size, before, after in (("Heading 1", 0, 16, 12, 6), ("Heading 2", 1, 14, 10, 4), ("Heading 3", 2, 14, 8, 4)):
        st = doc.styles[name]
        _set_style_font(st, TNR, size, bold=True)
        st.paragraph_format.first_line_indent = Cm(0)
        st.paragraph_format.line_spacing = 1.15
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _outline(st, level)

    struct = doc.styles.add_style("StructHeading", 1)
    struct.base_style = doc.styles["Heading 1"]
    _set_style_font(struct, TNR, 16, bold=True)
    struct.paragraph_format.first_line_indent = Cm(0)
    struct.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    struct.paragraph_format.space_before = Pt(0)
    struct.paragraph_format.space_after = Pt(12)
    struct.paragraph_format.line_spacing = 1.15
    struct.paragraph_format.page_break_before = True
    struct.paragraph_format.keep_with_next = True
    _outline(struct, 0)

    caption = doc.styles.add_style("GostCaption", 1)
    _set_style_font(caption, TNR, 12)
    caption.paragraph_format.first_line_indent = Cm(0)
    caption.paragraph_format.line_spacing = 1.0
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(6)
    caption.paragraph_format.space_after = Pt(6)

    tbl = doc.styles.add_style("GostTable", 1)
    _set_style_font(tbl, TNR, 11)
    tbl.paragraph_format.first_line_indent = Cm(0)
    tbl.paragraph_format.line_spacing = 1.0
    tbl.paragraph_format.space_before = Pt(2)
    tbl.paragraph_format.space_after = Pt(2)
    tbl.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    code = doc.styles.add_style("GostCode", 1)
    _set_style_font(code, MONO, 9)
    code.paragraph_format.first_line_indent = Cm(0)
    code.paragraph_format.line_spacing = 1.0
    code.paragraph_format.space_before = Pt(0)
    code.paragraph_format.space_after = Pt(0)
    code.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    # нижний колонтитул: номер страницы по центру (титульный — без номера)
    footer = sec.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.first_line_indent = Cm(0)
    run = fp.add_run()
    _set_run_font(run, TNR, 12)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)

    first_footer = sec.first_page_footer
    first_footer.paragraphs[0].text = ""

    props = doc.core_properties
    props.author = author
    props.title = "Система сравнительной оценки форматов обмена данными интеграционной шины предприятия"
    props.subject = "Курсовой проект по дисциплине «Экология данных»"
    props.comments = "Финансовый университет, 2026"
    return doc


INLINE_CODE = re.compile(r"`([^`]+)`")
INLINE_BOLD = re.compile(r"\*\*([^*]+)\*\*")


def add_text(par, text: str, size: int = 14, name: str = TNR):
    """Добавляет текст с поддержкой `код` и **жирного**."""
    pos = 0
    pattern = re.compile(r"`[^`]+`|\*\*[^*]+\*\*")
    for m in pattern.finditer(text):
        if m.start() > pos:
            run = par.add_run(text[pos:m.start()])
            _set_run_font(run, name, size)
        token = m.group(0)
        if token.startswith("`"):
            run = par.add_run(token[1:-1])
            _set_run_font(run, MONO, max(9, size - 1))
        else:
            run = par.add_run(token[2:-2])
            _set_run_font(run, name, size, bold=True)
        pos = m.end()
    if pos < len(text):
        run = par.add_run(text[pos:])
        _set_run_font(run, name, size)


def para(doc, text: str, style: str | None = None, align=None, indent=False, size=14, bold=False):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    elif style is None:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    if bold:
        run = p.add_run(text)
        _set_run_font(run, TNR, size, bold=True)
    else:
        add_text(p, text, size=size)
    return p


def bullets(doc, items, marker="—"):
    for item in items:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0.75)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(f"{marker} ")
        _set_run_font(run, TNR, 14)
        add_text(p, item)


def add_toc(doc):
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Cm(0)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run()
    _set_run_font(run, TNR, 14)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    text_run = OxmlElement("w:t")
    text_run.text = "Оглавление обновляется при открытии документа в Word."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(sep)
    run._r.append(text_run)
    run._r.append(end)


class Renderer:
    def __init__(self, doc, data=None):
        self.doc = doc
        self.data = data or {}
        self.table_no = 0
        self.figure_no = 0
        self.formula_no = 0
        self.appendix_table = 0

    # --- элементы ---
    def struct(self, text):
        self.doc.add_paragraph(text.upper(), style="StructHeading")

    def h1(self, text):
        p = self.doc.add_paragraph(style="Heading 1")
        add_text(p, text)
        return p

    def h2(self, text):
        p = self.doc.add_paragraph(style="Heading 2")
        add_text(p, text)
        return p

    def h3(self, text):
        p = self.doc.add_paragraph(style="Heading 3")
        add_text(p, text)
        return p

    def p(self, text):
        para(self.doc, text)

    def lead(self, text):
        """Вводный абзац (после заголовка)."""
        para(self.doc, text, indent=False)

    def list(self, items):
        bullets(self.doc, items)

    def pagebreak(self):
        self.doc.add_page_break()

    def figure(self, filename, caption, width=16.0):
        path = FIG_DIR / filename
        if not path.exists():
            raise FileNotFoundError(path)
        self.figure_no += 1
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = Pt(6)
        run = p.add_run()
        run.add_picture(str(path), width=Cm(width))
        cap = self.doc.add_paragraph(style="GostCaption")
        add_text(cap, f"Рисунок {self.figure_no} – {caption}", size=12)

    def table(self, caption, headers, rows, widths=None, font_size=11, align_right_from=None):
        self.table_no += 1
        cap = self.doc.add_paragraph(style="GostCaption")
        cap.paragraph_format.keep_with_next = True
        add_text(cap, f"Таблица {self.table_no} – {caption}", size=12)

        table = self.doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = True
        hdr = table.rows[0]
        self._repeat_header(hdr)
        for i, h in enumerate(headers):
            cell = hdr.cells[i]
            cell.text = ""
            p = cell.paragraphs[0]
            p.style = self.doc.styles["GostTable"]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(str(h))
            _set_run_font(run, TNR, font_size, bold=True)
            shd = OxmlElement("w:shd")
            shd.set(qn("w:fill"), "E9F3EE")
            cell._tc.get_or_add_tcPr().append(shd)

        for row in rows:
            tr = table.add_row()
            tr_pr = tr._tr.get_or_add_trPr()
            cant = OxmlElement("w:cantSplit")
            cant.set(qn("w:val"), "1")
            tr_pr.append(cant)
            for i, val in enumerate(row):
                cell = tr.cells[i]
                cell.text = ""
                p = cell.paragraphs[0]
                p.style = self.doc.styles["GostTable"]
                if align_right_from is not None and i >= align_right_from:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                elif i > 0 and isinstance(val, (int, float)):
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(str(val))
                _set_run_font(run, TNR, font_size)
        if widths:
            for row in table.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Cm(w)
        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(0)
        spacer.paragraph_format.line_spacing = 1.0
        spacer.paragraph_format.first_line_indent = Cm(0)
        run = spacer.add_run("")
        _set_run_font(run, TNR, 6)

    @staticmethod
    def _repeat_header(row):
        trpr = row._tr.get_or_add_trPr()
        el = OxmlElement("w:tblHeader")
        el.set(qn("w:val"), "true")
        trpr.append(el)

    def formula(self, text, number_note=""):
        self.formula_no += 1
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        run = p.add_run(text)
        _set_run_font(run, TNR, 14, italic=True)
        run2 = p.add_run(f"    ({self.formula_no})")
        _set_run_font(run2, TNR, 14)
        if number_note:
            note = self.doc.add_paragraph()
            note.paragraph_format.first_line_indent = Cm(0)
            note.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_text(note, number_note, size=12)

    def code(self, text, caption=None, font_size=8.5):
        if caption:
            cap = self.doc.add_paragraph(style="GostCaption")
            cap.paragraph_format.keep_with_next = True
            add_text(cap, caption, size=12)
        for line in text.rstrip("\n").split("\n"):
            p = self.doc.add_paragraph(style="GostCode")
            run = p.add_run(line if line else " ")
            _set_run_font(run, MONO, font_size)
        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.line_spacing = 1.0
        spacer.paragraph_format.first_line_indent = Cm(0)
        run = spacer.add_run("")
        _set_run_font(run, TNR, 6)

    def render(self, blocks):
        for block in blocks:
            kind = block[0]
            if kind == "struct":
                self.struct(block[1])
            elif kind == "h1":
                self.h1(block[1])
            elif kind == "h2":
                self.h2(block[1])
            elif kind == "h3":
                self.h3(block[1])
            elif kind == "p":
                self.p(block[1])
            elif kind == "lead":
                self.lead(block[1])
            elif kind == "list":
                self.list(block[1])
            elif kind == "figure":
                self.figure(block[1], block[2], block[3] if len(block) > 3 else 16.0)
            elif kind == "table":
                _, caption, headers, rows = block[:4]
                widths = block[4] if len(block) > 4 else None
                font_size = block[5] if len(block) > 5 else 11
                self.table(caption, headers, rows, widths, font_size)
            elif kind == "formula":
                self.formula(block[1], block[2] if len(block) > 2 else "")
            elif kind == "code":
                self.code(block[1], block[2] if len(block) > 2 else None)
            elif kind == "pagebreak":
                self.pagebreak()
            elif kind == "toc":
                add_toc(self.doc)
            else:
                raise ValueError(f"Неизвестный блок: {kind}")
