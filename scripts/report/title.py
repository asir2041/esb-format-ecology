"""Титульный лист пояснительной записки (по шаблону Финансового университета)."""
from __future__ import annotations

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from .helpers import TNR, _set_run_font


def build_title(doc, cfg) -> None:
    def line(text, size=12, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, before=0, after=0):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        run = p.add_run(text)
        _set_run_font(run, TNR, size, bold=bold)
        return p

    line("Федеральное государственное образовательное бюджетное учреждение", 12)
    line("высшего образования", 12)
    line("«ФИНАНСОВЫЙ УНИВЕРСИТЕТ ПРИ ПРАВИТЕЛЬСТВЕ", 12, bold=True)
    line("РОССИЙСКОЙ ФЕДЕРАЦИИ»", 12, bold=True)
    line("(Финансовый университет)", 12)
    line(cfg.AUTHOR_DEPARTMENT, 12, before=16)

    line("", 12, before=70)
    line("ПОЯСНИТЕЛЬНАЯ ЗАПИСКА", 18, bold=True)
    line("к курсовой работе", 14, before=6)
    line("по дисциплине «Экология данных»", 14, before=4)
    line("на тему:", 14, before=16)
    line("«СИСТЕМА СРАВНИТЕЛЬНОЙ ОЦЕНКИ ФОРМАТОВ", 14, bold=True, before=4)
    line("ОБМЕНА ДАННЫМИ ИНТЕГРАЦИОННОЙ ШИНЫ", 14, bold=True)
    line("ПРЕДПРИЯТИЯ»", 14, bold=True)

    line("", 12, before=60)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.first_line_indent = Cm(7.5)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    for text in (
        "Выполнил:",
        f"студент группы {cfg.AUTHOR_GROUP}",
        cfg.AUTHOR_NAME,
        "",
        f"Научный руководитель: {cfg.AUTHOR_SUPERVISOR}",
    ):
        run = p.add_run(text + "\n")
        _set_run_font(run, TNR, 13)

    line("", 12, before=90)
    line(f"{cfg.AUTHOR_CITY}, 2026", 13, bold=True)
