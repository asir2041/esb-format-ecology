"""Generate a small defense PPTX without external pptx libraries."""
from __future__ import annotations

from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Defense_Presentation_Asir_ID23-3.pptx"

SLIDES = [
    ("Система сравнительной оценки форматов обмена данными интеграционной шины предприятия",
     "Курсовой проект по дисциплине «Экология данных»\nАсир Фойсал Фахим М. Д., группа ИД23-3\nНаучный руководитель: Эбрахим А.\nМосква, 2026"),
    ("Проблема и цель",
     "• Формат обмена в ESB часто выбирают «по привычке»\n• Лишние байты × миллионы сообщений = стоимость, CPU, энергия\n• Цель: веб-система для измеримой сравнительной оценки форматов\n• Форматы: JSON, XML, YAML, CSV, MessagePack"),
    ("Объект, предмет, задачи",
     "• Объект: обмен данными через интеграционную шину предприятия\n• Предмет: характеристики форматов и их влияние на хранение/обработку\n• Задачи: метрики, интегральный индекс, каталог данных, роли,\n  жизненный цикл, backup, аудит, рекомендации, отчёт"),
    ("Архитектура решения",
     "• Python 3.11 + Flask + Jinja2 + Bootstrap/Chart.js (локально)\n• SQLite/SQLAlchemy (реляционная модель)\n• TinyDB (документное NoSQL для сырых замеров)\n• Сервисы: inventory, benchmark, metrics, lifecycle, backup, audit\n• Безопасность: PBKDF2, CSRF, CSP, ORM, шифрование полей"),
    ("Методика оценки",
     "• Одна каноническая модель: list[dict] для всех форматов\n• 5 прогревочных + 40 измерительных повторов, p95\n• Метрики: размер, gzip, ser/deser, CPU, память, round-trip\n• Индекс I = 100·(Σ wj·sj - 0.5·wкомп·min(1;2θ)), Σw=1\n• Веса: компактность 0.20, скорость 0.32, CPU 0.10, память 0.08,\n  типобезопасность 0.10, читаемость 0.06, инструменты 0.06, сжатие 0.08"),
    ("Экспериментальные данные",
     "• Заказы (JSON, 600 записей, вложенные)\n• Счета поставщиков (XML, 450 записей)\n• Справочник клиентов (CSV, 350 записей, плоский)\n• Дубликат + дефекты качества + «тёмные» поля\n• Среда: Windows, Python 3.11.5, 8 лог. ядер, 15.7 ГБ RAM"),
    ("Результаты замеров",
     "Интегральный индекс (лучше — выше):\n• Заказы: MessagePack 68.75; JSON 64.63; CSV 46.27; XML 30.94; YAML 28.77\n• Счета:  MessagePack 71.68; CSV 46.14; JSON 34.31; XML 28.88; YAML 26.51\n• Клиенты: MessagePack 72.79; CSV 49.78; JSON 47.67; XML 31.58; YAML 27.92\nВывод: MessagePack — лидер; YAML медленный; CSV компактен, но не сохраняет вложенность."),
    ("Экономика и качество данных",
     "• Переход XML→MessagePack (заказы): -40.6% объёма\n  экономия 7.19 ₽/год и 0.045 кВт·ч/год (1 млн сообщений/мес);\n  ×1000 при потоке 1 млрд/мес: ≈7 190 ₽/год и ≈45 кВт·ч/год\n• YAML потребляет CPU в ~443 раза больше MessagePack (заказы)\n• «Тёмные» данные: 27–40% значений вне контракта; дефекты: ~2–3%\n• Обнаружен SHA-256 дубликат, создана заявка на архивирование"),
    ("Реализованные функции (демо)",
     "• Каталог источников, CRUD, поиск/сортировка, SHA-256\n• Прогоны сравнения + графики + история\n• Роли: владелец / дата-стюард / администратор / аудитор\n• Правила хранения, заявки, архив/безопасное удаление\n• Backup full/incremental, SHA-256 проверка, restore + integrity_check\n• Аудит, отчёты, CSV-экспорт, страница «Об авторе»"),
    ("Выводы",
     "• Создана рабочая веб-система сравнительной оценки форматов ESB\n• Решение основано на измерениях и сохраняет историю прогонов\n• MessagePack — лучший для внутренних высоконагруженных потоков\n• JSON — компромисс для API; CSV — для плоских выгрузок\n• Репозиторий: https://github.com/asir2041/esb-format-ecology\n• Спасибо за внимание!"),
]


def esc(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def slide_xml(title: str, body: str) -> str:
    paras = []
    for line in body.split("\n"):
        paras.append(
            "<a:p><a:r><a:rPr lang=\"ru-RU\" sz=\"1800\" dirty=\"0\">"
            "<a:latin typeface=\"Arial\"/><a:cs typeface=\"Arial\"/></a:rPr>"
            f"<a:t>{esc(line)}</a:t></a:r></a:p>"
        )
    body_xml = "".join(paras)
    return f"""<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<p:sld xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\">
<p:cSld>
<p:spTree>
<p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr/>
<p:sp>
<p:nvSpPr><p:cNvPr id=\"2\" name=\"Title 1\"/><p:cNvSpPr><a:spLocks noGrp=\"1\"/></p:cNvSpPr><p:nvPr><p:ph type=\"title\"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x=\"457200\" y=\"274638\"/><a:ext cx=\"8229600\" cy=\"1143000\"/></a:xfrm></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang=\"ru-RU\" sz=\"3000\" b=\"1\" dirty=\"0\"><a:solidFill><a:srgbClr val=\"1F4E79\"/></a:solidFill><a:latin typeface=\"Arial\"/><a:cs typeface=\"Arial\"/></a:rPr><a:t>{esc(title)}</a:t></a:r></a:p></p:txBody>
</p:sp>
<p:sp>
<p:nvSpPr><p:cNvPr id=\"3\" name=\"Content 2\"/><p:cNvSpPr><a:spLocks noGrp=\"1\"/></p:cNvSpPr><p:nvPr><p:ph idx=\"1\"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x=\"457200\" y=\"1600200\"/><a:ext cx=\"8229600\" cy=\"4525963\"/></a:xfrm></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/>{body_xml}</p:txBody>
</p:sp>
</p:spTree>
</p:cSld>
<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>"""


def content_types(n: int) -> str:
    overrides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, n + 1)
    )
    return f"""<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">
<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>
<Default Extension=\"xml\" ContentType=\"application/xml\"/>
<Override PartName=\"/ppt/presentation.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml\"/>
{overrides}
<Override PartName=\"/ppt/slideLayouts/slideLayout1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml\"/>
<Override PartName=\"/ppt/slideMasters/slideMaster1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml\"/>
<Override PartName=\"/ppt/theme/theme1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.theme+xml\"/>
<Override PartName=\"/docProps/core.xml\" ContentType=\"application/vnd.openxmlformats-package.core-properties+xml\"/>
<Override PartName=\"/docProps/app.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.extended-properties+xml\"/>
</Types>"""


def root_rels() -> str:
    return """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"ppt/presentation.xml\"/>
<Relationship Id=\"rId2\" Type=\"http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties\" Target=\"docProps/core.xml\"/>
<Relationship Id=\"rId3\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties\" Target=\"docProps/app.xml\"/>
</Relationships>"""


def presentation_xml(n: int) -> str:
    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>' for i in range(n))
    return f"""<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<p:presentation xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\" saveSubsetFonts=\"1\">
<p:sldMasterIdLst><p:sldMasterId id=\"2147483648\" r:id=\"rId1\"/></p:sldMasterIdLst>
<p:sldIdLst>{sld_ids}</p:sldIdLst>
<p:sldSz cx=\"9144000\" cy=\"6858000\" type=\"screen4x3\"/>
<p:notesSz cx=\"6858000\" cy=\"9144000\"/>
</p:presentation>"""


def presentation_rels(n: int) -> str:
    rels = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]
    for i in range(n):
        rels.append(
            f'<Relationship Id="rId{i + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i + 1}.xml"/>'
        )
    rels.append(
        f'<Relationship Id="rId{n + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>'
    )
    return "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">" + "".join(rels) + "</Relationships>"


SLIDE_RELS = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout\" Target=\"../slideLayouts/slideLayout1.xml\"/>
</Relationships>"""

SLIDE_MASTER = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<p:sldMaster xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\">
<p:cSld><p:bg><p:bgRef idx=\"1001\"><a:schemeClr val=\"bg1\"/></p:bgRef></p:bg><p:spTree>
<p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>
</p:spTree></p:cSld>
<p:clrMap bg1=\"lt1\" tx1=\"dk1\" bg2=\"lt2\" tx2=\"dk2\" accent1=\"accent1\" accent2=\"accent2\" accent3=\"accent3\" accent4=\"accent4\" accent5=\"accent5\" accent6=\"accent6\" hlink=\"hlink\" folHlink=\"folHlink\"/>
<p:sldLayoutIdLst><p:sldLayoutId id=\"2147483649\" r:id=\"rId1\"/></p:sldLayoutIdLst>
</p:sldMaster>"""

SLIDE_MASTER_RELS = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout\" Target=\"../slideLayouts/slideLayout1.xml\"/>
<Relationship Id=\"rId2\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme\" Target=\"../theme/theme1.xml\"/>
</Relationships>"""

SLIDE_LAYOUT = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<p:sldLayout xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\" type=\"obj\" preserve=\"1\">
<p:cSld name=\"Title and Content\"><p:spTree>
<p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>
</p:spTree></p:cSld>
<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""

SLIDE_LAYOUT_RELS = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">
<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster\" Target=\"../slideMasters/slideMaster1.xml\"/>
</Relationships>"""

THEME = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<a:theme xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" name=\"Office Theme\">
<a:themeElements>
<a:clrScheme name=\"Office\"><a:dk1><a:sysClr val=\"windowText\" lastClr=\"000000\"/></a:dk1><a:lt1><a:sysClr val=\"window\" lastClr=\"FFFFFF\"/></a:lt1><a:dk2><a:srgbClr val=\"1F497D\"/></a:dk2><a:lt2><a:srgbClr val=\"EEECE1\"/></a:lt2><a:accent1><a:srgbClr val=\"4F81BD\"/></a:accent1><a:accent2><a:srgbClr val=\"C0504D\"/></a:accent2><a:accent3><a:srgbClr val=\"9BBB59\"/></a:accent3><a:accent4><a:srgbClr val=\"8064A2\"/></a:accent4><a:accent5><a:srgbClr val=\"4BACC6\"/></a:accent5><a:accent6><a:srgbClr val=\"F79646\"/></a:accent6><a:hlink><a:srgbClr val=\"0000FF\"/></a:hlink><a:folHlink><a:srgbClr val=\"800080\"/></a:folHlink></a:clrScheme>
<a:fontScheme name=\"Office\"><a:majorFont><a:latin typeface=\"Calibri\"/><a:ea typeface=\"\"/><a:cs typeface=\"\"/></a:majorFont><a:minorFont><a:latin typeface=\"Calibri\"/><a:ea typeface=\"\"/><a:cs typeface=\"\"/></a:minorFont></a:fontScheme>
<a:fmtScheme name=\"Office\"><a:fillStyleLst><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w=\"9525\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln><a:ln w=\"25400\"><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill><a:solidFill><a:schemeClr val=\"phClr\"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>
</a:themeElements>
</a:theme>"""

CORE = """<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<cp:coreProperties xmlns:cp=\"http://schemas.openxmlformats.org/package/2006/metadata/core-properties\" xmlns:dc=\"http://purl.org/dc/elements/1.1/\" xmlns:dcterms=\"http://purl.org/dc/terms/\" xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\">
<dc:title>Защита курсового проекта — Экология данных</dc:title>
<dc:creator>Асир Фойсал Фахим М. Д.</dc:creator>
<cp:lastModifiedBy>Асир Фойсал Фахим М. Д.</cp:lastModifiedBy>
<dcterms:created xsi:type=\"dcterms:W3CDTF\">2026-12-04T00:00:00Z</dcterms:created>
<dcterms:modified xsi:type=\"dcterms:W3CDTF\">2026-12-04T00:00:00Z</dcterms:modified>
</cp:coreProperties>"""

APP = f"""<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>
<Properties xmlns=\"http://schemas.openxmlformats.org/officeDocument/2006/extended-properties\" xmlns:vt=\"http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes\">
<Application>Microsoft Office PowerPoint</Application>
<Slides>{len(SLIDES)}</Slides>
</Properties>"""


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    n = len(SLIDES)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types(n))
        z.writestr("_rels/.rels", root_rels())
        z.writestr("ppt/presentation.xml", presentation_xml(n))
        z.writestr("ppt/_rels/presentation.xml.rels", presentation_rels(n))
        z.writestr("ppt/slideMasters/slideMaster1.xml", SLIDE_MASTER)
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", SLIDE_MASTER_RELS)
        z.writestr("ppt/slideLayouts/slideLayout1.xml", SLIDE_LAYOUT)
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", SLIDE_LAYOUT_RELS)
        z.writestr("ppt/theme/theme1.xml", THEME)
        z.writestr("docProps/core.xml", CORE)
        z.writestr("docProps/app.xml", APP)
        for i, (t, b) in enumerate(SLIDES, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", slide_xml(t, b))
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", SLIDE_RELS)
    print(f"Created: {OUT} ({OUT.stat().st_size} bytes, {n} slides)")


if __name__ == "__main__":
    main()
