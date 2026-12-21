"""Сборка пояснительной записки (DOCX + PDF через Word)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import Config
from scripts.report.helpers import Renderer, setup_document
from scripts.report.title import build_title
from scripts.report.content_intro import blocks as intro_blocks
from scripts.report.content_ch2 import blocks as ch2_blocks
from scripts.report.content_ch3 import blocks as ch3_blocks
from scripts.report.content_end import appendix_blocks, bibliography_blocks, conclusion_blocks


def _gather_data() -> dict:
    import platform

    import psutil
    from importlib.metadata import version

    def v(pkg: str) -> str:
        try:
            return version(pkg)
        except Exception:
            return "n/a"

    return {
        "os": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "cores_logical": psutil.cpu_count(logical=True),
        "cores_physical": psutil.cpu_count(logical=False),
        "ram_gb": round(psutil.virtual_memory().total / 1024**3, 1),
        "python": platform.python_version(),
        "flask": v("Flask"),
        "sa": v("SQLAlchemy"),
        "pyyaml": v("PyYAML"),
        "msgpack": v("msgpack"),
        "crypto": v("cryptography"),
        "psutil": v("psutil"),
        "tinydb": v("tinydb"),
        "matplotlib": v("matplotlib"),
    }


def build_docx(out_path: Path) -> Path:
    doc = setup_document(author=Config.AUTHOR_NAME)
    build_title(doc, Config)

    # Оглавление (структурная страница, нумерация начинается со следующей по смыслу,
    # но физически номер страницы уже идёт; титульный — без номера)
    doc.add_paragraph("СОДЕРЖАНИЕ", style="StructHeading")
    from scripts.report.helpers import add_toc

    add_toc(doc)

    data = _gather_data()
    r = Renderer(doc, data=data)

    r.render(intro_blocks(data, Config))
    r.render(ch2_blocks(data, Config))
    r.render(ch3_blocks(data, Config))
    r.render(conclusion_blocks())
    r.render(bibliography_blocks())
    r.render(appendix_blocks())

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def export_pdf(docx_path: Path, pdf_path: Path) -> Path:
    """Экспорт DOCX -> PDF через Microsoft Word (COM)."""
    import pythoncom
    import win32com.client

    word = None
    doc = None
    pythoncom.CoInitialize()
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(str(docx_path.resolve()))
        # обновить оглавление и поля
        doc.Fields.Update()
        for toc in doc.TablesOfContents:
            toc.Update()
        doc.Repaginate()
        # 17 = wdExportFormatPDF
        doc.ExportAsFixedFormat(
            OutputFileName=str(pdf_path.resolve()),
            ExportFormat=17,
            OpenAfterExport=False,
            OptimizeFor=0,
            Range=0,
            Item=0,
            IncludeDocProps=True,
            KeepIRM=True,
            CreateBookmarks=1,
            DocStructureTags=True,
            BitmapMissingFonts=True,
            UseISO19005_1=False,
        )
        # также сохранить docx с обновлённым оглавлением
        doc.Save()
        page_count = doc.ComputeStatistics(2)  # wdStatisticPages
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
    print(f"PDF: {pdf_path}")
    print(f"Страниц (Word): {page_count}")
    return pdf_path


def main() -> None:
    out_docx = ROOT / "docs" / "ПЗ_Асир_Фойсал_Фахим_ИД23-3.docx"
    out_pdf = ROOT / "docs" / "ПЗ_Асир_Фойсал_Фахим_ИД23-3.pdf"
    print("Сборка DOCX...")
    build_docx(out_docx)
    print(f"DOCX: {out_docx}")
    try:
        print("Экспорт PDF через Word...")
        export_pdf(out_docx, out_pdf)
    except Exception as exc:
        print(f"PDF не создан: {exc}")
        print("DOCX создан успешно; откройте его в Word и сохраните как PDF.")
        sys.exit(2)


if __name__ == "__main__":
    main()
