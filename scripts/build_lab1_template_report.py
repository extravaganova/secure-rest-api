"""Build the laboratory report by filling the supplied ITMO DOCX template."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from docx import Document
from docx.document import Document as DocumentType
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import (
    WD_ALIGN_PARAGRAPH,
    WD_LINE_SPACING,
    WD_TAB_ALIGNMENT,
    WD_TAB_LEADER,
)
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt

TOC_ITEMS = [
    ("1. Цель и постановка задачи", "section_1"),
    ("2. Использованные технологии", "section_2"),
    ("3. Реализация REST API", "section_3"),
    ("4. Реализованные меры защиты", "section_4"),
    ("5. Тестирование", "section_5"),
    ("6. CI/CD и результаты SAST/SCA", "section_6"),
    ("7. Ответы на контрольные вопросы", "section_7"),
    ("8. Вывод", "section_8"),
]


def set_run_font(run: Any, name: str, size: float, *, bold: bool | None = None) -> None:
    """Apply a font to a run, including East Asian font metadata."""
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold


def replace_run_text(paragraph: Any, old: str, new: str) -> None:
    """Replace text inside one formatted run without flattening the paragraph."""
    for run in paragraph.runs:
        if old in run.text:
            run.text = run.text.replace(old, new)
            return
    raise ValueError(f"Template text {old!r} not found")


def replace_paragraph_preserving_first_run(paragraph: Any, text: str) -> None:
    """Replace paragraph content while preserving the first run's formatting."""
    if not paragraph.runs:
        paragraph.add_run(text)
        return
    paragraph.runs[0].text = text
    for run in paragraph.runs[1:]:
        run.text = ""


def clear_after_title(document: DocumentType) -> None:
    """Remove template TOC and sample body while retaining the title page."""
    title_end = document.paragraphs[22]._p
    body = document._element.body
    keep = True
    for child in list(body):
        if child is title_end:
            keep = False
            continue
        if not keep and child.tag != qn("w:sectPr"):
            body.remove(child)


def configure_styles(document: DocumentType) -> None:
    """Apply the supplied typography rules to reusable Word styles."""
    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(4)

    for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 14)):
        style = document.styles[name]
        style.font.name = "Times New Roman"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = None
        style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        style.paragraph_format.space_before = Pt(8)
        style.paragraph_format.space_after = Pt(4)
        style.paragraph_format.keep_with_next = True


def add_bookmark(paragraph: Any, bookmark_id: int, bookmark_name: str) -> None:
    """Wrap a heading paragraph in an internal Word bookmark."""
    start = parse_xml(
        f'<w:bookmarkStart {nsdecls("w")} w:id="{bookmark_id}" w:name="{bookmark_name}"/>'
    )
    end = parse_xml(f'<w:bookmarkEnd {nsdecls("w")} w:id="{bookmark_id}"/>')
    paragraph._p.insert(0, start)
    paragraph._p.append(end)


def add_toc_item(
    document: DocumentType,
    title: str,
    page_number: int,
    bookmark_name: str,
) -> None:
    """Add a clickable TOC entry with a dot leader and page number."""
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.line_spacing = 1.15
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(3)
    paragraph.paragraph_format.tab_stops.add_tab_stop(
        Cm(16.5),
        WD_TAB_ALIGNMENT.RIGHT,
        WD_TAB_LEADER.DOTS,
    )
    hyperlink = parse_xml(
        f'<w:hyperlink {nsdecls("w")} w:anchor="{bookmark_name}" w:history="1"/>'
    )
    for value, is_tab in ((title, False), ("", True), (str(page_number), False)):
        run = OxmlElement("w:r")
        properties = OxmlElement("w:rPr")
        fonts = OxmlElement("w:rFonts")
        fonts.set(qn("w:ascii"), "Times New Roman")
        fonts.set(qn("w:hAnsi"), "Times New Roman")
        fonts.set(qn("w:eastAsia"), "Times New Roman")
        properties.append(fonts)
        size = OxmlElement("w:sz")
        size.set(qn("w:val"), "24")
        properties.append(size)
        run.append(properties)
        if is_tab:
            run.append(OxmlElement("w:tab"))
        else:
            text = OxmlElement("w:t")
            text.text = value
            run.append(text)
        hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_page_number_footer(document: DocumentType) -> None:
    """Add page numbering while leaving the title page footer empty."""
    section = document.sections[0]
    section.different_first_page_header_footer = True
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Times New Roman")
    fonts.set(qn("w:hAnsi"), "Times New Roman")
    properties.append(fonts)
    run.append(properties)
    field.append(run)
    paragraph._p.append(field)


def add_heading(
    document: DocumentType,
    text: str,
    level: int,
    bookmark_name: str | None = None,
    bookmark_id: int = 0,
) -> Any:
    """Add a left-aligned heading and optionally bookmark it."""
    paragraph = document.add_paragraph(text, style=f"Heading {level}")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if bookmark_name is not None:
        add_bookmark(paragraph, bookmark_id, bookmark_name)
    return paragraph


def add_body(document: DocumentType, text: str) -> Any:
    """Add one left-aligned body paragraph."""
    paragraph = document.add_paragraph(text)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.first_line_indent = Cm(1.25)
    return paragraph


def add_bullet(document: DocumentType, text: str) -> None:
    """Add one independent bullet paragraph."""
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.left_indent = Cm(0.75)
    paragraph.paragraph_format.first_line_indent = Cm(-0.5)
    paragraph.add_run(f"• {text}")
    for run in paragraph.runs:
        set_run_font(run, "Times New Roman", 12)


def style_table(table: Any, widths: list[float]) -> None:
    """Format a table according to the supplied report regulation."""
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table_properties = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        border = OxmlElement(f"w:{edge}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")
        border.set(qn("w:color"), "9AA4B2")
        borders.append(border)
    table_properties.append(borders)
    for row_index, row in enumerate(table.rows):
        for column_index, cell in enumerate(row.cells):
            cell.width = Cm(widths[column_index])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            shading = cell._tc.get_or_add_tcPr().find(qn("w:shd"))
            if row_index == 0:
                if shading is None:
                    shading = OxmlElement("w:shd")
                    cell._tc.get_or_add_tcPr().append(shading)
                shading.set(qn("w:fill"), "D9EAF7")
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                paragraph.paragraph_format.space_after = Pt(0)
                for run in paragraph.runs:
                    set_run_font(run, "Times New Roman", 10.5, bold=row_index == 0)


def add_figure(document: DocumentType, path: Path, caption: str) -> None:
    """Insert a centered evidence image and caption."""
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run().add_picture(str(path), width=Cm(15.8))
    caption_paragraph = document.add_paragraph(caption)
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.keep_with_next = False
    for run in caption_paragraph.runs:
        set_run_font(run, "Times New Roman", 10)


def fill_title_page(document: DocumentType) -> None:
    """Fill title-page slots while preserving template formatting."""
    title = document.paragraphs[9]
    replace_run_text(title, "_", "1")
    replace_run_text(title, "Название работы", "Разработка защищённого REST API с интеграцией в CI/CD")
    replace_run_text(title, "Название дисциплины", "Информационная безопасность")
    replace_paragraph_preserving_first_run(
        document.paragraphs[16],
        "\nВыполнила: Ваганова Мария Александровна\nГруппа: Р3432",
    )
    replace_run_text(document.paragraphs[22], "202", "2026")
    replace_run_text(document.paragraphs[22], "_", "")


def build_document(
    template: Path,
    output: Path,
    images: Path,
    page_map: dict[str, int],
) -> None:
    """Build a complete DOCX report from the supplied template."""
    document = Document(str(template))
    fill_title_page(document)
    clear_after_title(document)
    configure_styles(document)
    add_page_number_footer(document)

    document.add_page_break()
    toc_title = document.add_paragraph("Оглавление")
    toc_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in toc_title.runs:
        set_run_font(run, "Times New Roman", 16, bold=True)
    for title, bookmark in TOC_ITEMS:
        add_toc_item(document, title, page_map.get(bookmark, 3), bookmark)

    document.add_page_break()
    add_heading(document, "1. Цель и постановка задачи", 1, "section_1", 1)
    add_body(
        document,
        "Цель работы - получить практический опыт разработки безопасного backend-приложения "
        "с автоматизированной проверкой кода на уязвимости, освоить защиту от угроз OWASP Top 10 "
        "и интеграцию инструментов безопасности в процесс разработки.",
    )
    add_body(
        document,
        "Требовалось создать публичный репозиторий, реализовать три метода REST API, настроить "
        "хранение данных, защитить приложение от SQL-инъекций, XSS и ошибок аутентификации, "
        "а также настроить SAST/SCA-проверки при push и pull request.",
    )

    add_heading(document, "2. Использованные технологии", 1, "section_2", 2)
    rows = [
        ("Компонент", "Назначение"),
        ("Python 3.12, Flask", "REST API и маршрутизация"),
        ("SQLAlchemy, SQLite", "ORM и хранение данных"),
        ("PyJWT", "Создание и проверка JWT"),
        ("Werkzeug scrypt", "Хеширование паролей"),
        ("unittest, Coverage", "Интеграционные тесты и покрытие"),
        ("Bandit", "SAST-анализ Python-кода"),
        ("pip-audit", "SCA-анализ зависимостей"),
        ("GitHub Actions", "Автоматический pipeline"),
    ]
    table = document.add_table(rows=len(rows), cols=2)
    for row_index, values in enumerate(rows):
        for column_index, value in enumerate(values):
            table.cell(row_index, column_index).text = value
    style_table(table, [6.0, 10.0])

    add_heading(document, "3. Реализация REST API", 1, "section_3", 3)
    add_body(
        document,
        "Приложение построено по шаблону application factory. Маршруты аутентификации и данных "
        "разделены по Blueprint, конфигурация считывается из переменных окружения, модели User и "
        "DataItem описаны средствами SQLAlchemy.",
    )
    endpoint_rows = [
        ("Метод", "Маршрут", "Назначение", "Доступ"),
        ("POST", "/auth/login", "Проверка логина и пароля, выдача JWT", "Открытый"),
        ("GET", "/api/data", "Получение записей пользователя", "JWT"),
        ("POST", "/api/data", "Создание записи пользователя", "JWT"),
    ]
    endpoints = document.add_table(rows=len(endpoint_rows), cols=4)
    for row_index, values in enumerate(endpoint_rows):
        for column_index, value in enumerate(values):
            endpoints.cell(row_index, column_index).text = value
    style_table(endpoints, [2.0, 3.2, 8.0, 2.5])

    add_heading(document, "4. Реализованные меры защиты", 1, "section_4", 4)
    add_heading(document, "4.1. Защита от SQL-инъекций", 2)
    add_body(
        document,
        "Все операции выполняются через SQLAlchemy. Пользовательские значения передаются отдельно "
        "от текста SQL-запроса, конкатенация строк не используется. Тест с логином ' OR 1=1 -- "
        "возвращает 401 и не обходит аутентификацию.",
    )
    add_heading(document, "4.2. Защита от XSS", 2)
    add_body(
        document,
        "API принимает и возвращает JSON. Входные поля проверяются по типу и длине, а title и content "
        "перед возвратом экранируются функцией markupsafe.escape. Ответы содержат ограничивающие "
        "Content-Security-Policy, X-Content-Type-Options, X-Frame-Options и Referrer-Policy.",
    )
    add_heading(document, "4.3. Защита аутентификации", 2)
    for text in (
        "Пароли хешируются алгоритмом scrypt с солью и не хранятся открыто.",
        "JWT действует 30 минут и содержит sub, iat, exp, iss, aud и jti.",
        "Сервер проверяет подпись, срок действия, издателя и аудиторию токена.",
        "JWT_SECRET_KEY передаётся через окружение и должен содержать не менее 32 символов.",
        "Без токена защищённые методы возвращают 401 Unauthorized.",
    ):
        add_bullet(document, text)

    add_heading(document, "5. Тестирование", 1, "section_5", 5)
    add_body(
        document,
        "Автоматический набор содержит 13 интеграционных тестов: штатные операции, SQLi-нагрузка, "
        "экранирование XSS, повреждённые и просроченные JWT, обязательность секрета, лимит запроса и "
        "защитные HTTP-заголовки. В GitHub Actions покрыто 163 из 186 строк - 87,63 %.",
    )
    manual_rows = [
        ("Проверка", "Результат"),
        ("GET /api/data без JWT", "401 Unauthorized"),
        ("POST /auth/login", "200 OK, получен JWT"),
        ("POST /api/data с JWT", "201 Created"),
        ("GET /api/data с JWT", "200 OK, запись возвращена"),
    ]
    manual = document.add_table(rows=len(manual_rows), cols=2)
    for row_index, values in enumerate(manual_rows):
        for column_index, value in enumerate(values):
            manual.cell(row_index, column_index).text = value
    style_table(manual, [9.0, 7.0])
    add_figure(document, images / "manual-api-test.png", "Рисунок 1 - Результаты ручного тестирования API")

    add_heading(document, "6. CI/CD и результаты SAST/SCA", 1, "section_6", 6)
    add_body(
        document,
        "Workflow запускается на push и pull request в ветку main. Тесты, Bandit и pip-audit "
        "выполняются независимо. Успешный запуск № 49268877434 сформировал artifacts coverage-report, "
        "bandit-report и pip-audit-report.",
    )
    add_figure(document, images / "ci-success.png", "Рисунок 2 - Успешный запуск GitHub Actions")
    add_figure(document, images / "bandit-report.png", "Рисунок 3 - Результат SAST-анализа Bandit")
    add_figure(document, images / "pip-audit-report.png", "Рисунок 4 - Результат SCA-анализа pip-audit")
    add_body(document, "Репозиторий: https://github.com/extravaganova/secure-rest-api")
    add_body(document, "Успешный pipeline: https://github.com/extravaganova/secure-rest-api/actions/runs/49268877434")

    add_heading(document, "7. Ответы на контрольные вопросы", 1, "section_7", 7)
    answers = [
        (
            "7.1. Почему bcrypt/scrypt предпочтительнее SHA-256 для паролей?",
            "SHA-256 рассчитан на высокую скорость и облегчает массовый перебор. bcrypt и scrypt "
            "намеренно ресурсоёмки, используют соль и настраиваемую стоимость; scrypt также требует "
            "память, что усложняет перебор на специализированном оборудовании.",
        ),
        (
            "7.2. Чем SAST отличается от DAST?",
            "SAST анализирует исходный код без запуска и обнаруживает проблемы на раннем этапе. "
            "DAST воздействует на запущенную систему внешними запросами. Подходы дополняют друг друга.",
        ),
        (
            "7.3. Как работает JWT?",
            "JWT содержит заголовок, claims и подпись. Сервер повторно вычисляет HMAC-подпись и "
            "проверяет обязательные claims, включая идентификатор пользователя и срок действия.",
        ),
        (
            "7.4. Чем опасен отказ от аудита зависимостей?",
            "Сторонняя или транзитивная библиотека может содержать известную CVE. Без SCA такая "
            "уязвимость остаётся незаметной и создаёт риск компрометации данных или цепочки поставок.",
        ),
    ]
    for heading, body in answers:
        add_heading(document, heading, 2)
        add_body(document, body)

    add_heading(document, "8. Вывод", 1, "section_8", 8)
    add_body(
        document,
        "Разработан работоспособный защищённый REST API на Python. Реализованы параметризованный "
        "доступ к SQLite, экранирование пользовательских данных, JWT-аутентификация и стойкое "
        "хеширование паролей. Автоматические тесты, Bandit и pip-audit запускаются в GitHub Actions. "
        "Ручная проверка и последний pipeline завершились успешно, критические уязвимости не обнаружены.",
    )

    core_properties = document.core_properties
    core_properties.title = "Лабораторная работа № 1. Защищённый REST API"
    core_properties.author = "Ваганова Мария Александровна"
    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(output))


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--page-map", type=Path)
    return parser.parse_args()


def main() -> None:
    """Build the template-based report."""
    args = parse_args()
    page_map: dict[str, int] = {}
    if args.page_map is not None:
        with args.page_map.open(encoding="utf-8") as stream:
            page_map = json.load(stream)
    build_document(args.template, args.output, args.images, page_map)


if __name__ == "__main__":
    main()
