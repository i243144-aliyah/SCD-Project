#!/usr/bin/env python3
"""Render report.md to the submission PDF and editable DOCX."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as PdfImage,
)
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent
MARKDOWN = ROOT / "report.md"
DIAGRAM = ROOT / "architecture.png"
PDF = ROOT / "report.pdf"
DOCX = ROOT / "report.docx"
PAGE_LIMIT = 10
TABLE_FONT_SIZE = 8.5


def create_architecture_diagram() -> None:
    image = Image.new("RGB", (1400, 620), "white")
    draw = ImageDraw.Draw(image)
    font_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ]
    font_path = next((candidate for candidate in font_candidates if candidate.exists()), None)
    font = ImageFont.truetype(str(font_path), 22) if font_path else ImageFont.load_default()
    title_font = ImageFont.truetype(str(font_path), 28) if font_path else font

    def box(x: int, y: int, width: int, height: int, text: str) -> None:
        draw.rounded_rectangle(
            (x, y, x + width, y + height),
            radius=12,
            fill="white",
            outline="black",
            width=3,
        )
        bounds = draw.multiline_textbbox((0, 0), text, font=font, align="center", spacing=5)
        text_width = bounds[2] - bounds[0]
        text_height = bounds[3] - bounds[1]
        draw.multiline_text(
            (x + (width - text_width) / 2, y + (height - text_height) / 2),
            text,
            fill="black",
            font=font,
            align="center",
            spacing=5,
        )

    def arrow(start: tuple[int, int], end: tuple[int, int]) -> None:
        draw.line((start, end), fill="black", width=3)
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        unit = (dx / length, dy / length)
        perpendicular = (-unit[1], unit[0])
        base = (end[0] - 14 * unit[0], end[1] - 14 * unit[1])
        draw.polygon(
            [
                end,
                (
                    int(base[0] + 8 * perpendicular[0]),
                    int(base[1] + 8 * perpendicular[1]),
                ),
                (
                    int(base[0] - 8 * perpendicular[0]),
                    int(base[1] - 8 * perpendicular[1]),
                ),
            ],
            fill="black",
        )

    draw.text((40, 20), "Logical architecture", fill="black", font=title_font)
    box(50, 95, 250, 90, "Student / Browser")
    box(390, 95, 300, 90, "M1 UI + Gateway")
    box(790, 95, 300, 90, "M3 Orchestrator")
    arrow((300, 140), (390, 140))
    arrow((690, 140), (790, 140))

    box(50, 285, 250, 100, "M4 Scouts\nM5 Tool Layer")
    box(390, 285, 250, 100, "M6 Knowledge Base\nM7 Analyst")
    box(730, 285, 280, 100, "M8 Ideation\nM9 Validators")
    box(1100, 285, 250, 100, "M10 Scorer\nM11 Verdict")
    arrow((900, 185), (175, 285))
    arrow((920, 185), (515, 285))
    arrow((940, 185), (870, 285))
    arrow((1000, 185), (1225, 285))

    box(235, 475, 330, 90, "M2 Store\nPostgreSQL + Redis")
    box(790, 475, 360, 90, "M12 Critic + M13 AgentOps")
    arrow((540, 385), (400, 475))
    arrow((860, 385), (960, 475))
    arrow((1225, 385), (1030, 475))
    image.save(DIAGRAM, format="PNG")


def parse_markdown(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    blocks: list[dict[str, Any]] = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("![") and "](" in line:
            alt, target = re.match(r"!\[(.*?)\]\((.*?)\)", line).groups()  # type: ignore[union-attr]
            blocks.append({"kind": "image", "alt": alt, "path": target})
            index += 1
            continue
        if line.startswith("|"):
            table_rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                row = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in row):
                    table_rows.append(row)
                index += 1
            if table_rows:
                blocks.append({"kind": "table", "rows": table_rows})
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)", line)
        if heading:
            blocks.append({"kind": "heading", "level": len(heading.group(1)), "text": heading.group(2)})
            index += 1
            continue
        if line.startswith("- "):
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                items.append(lines[index].strip()[2:])
                index += 1
            blocks.append({"kind": "list", "ordered": False, "items": items})
            continue
        if re.match(r"^\d+\.\s+", line):
            items = []
            while index < len(lines) and re.match(r"^\d+\.\s+", lines[index].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[index].strip()))
                index += 1
            blocks.append({"kind": "list", "ordered": True, "items": items})
            continue
        paragraph = [line]
        index += 1
        while index < len(lines):
            following = lines[index].strip()
            if (
                not following
                or following.startswith(("#", "|", "- ", "!["))
                or re.match(r"^\d+\.\s+", following)
            ):
                break
            paragraph.append(following)
            index += 1
        blocks.append({"kind": "paragraph", "text": " ".join(paragraph)})
    return blocks


def reportlab_inline(text: str) -> str:
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda match: f'<link href="{match.group(2)}" color="black">{match.group(1)}</link>',
        text,
    )
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r'<font name="Courier">\1</font>', text)
    return text.replace("&", "&amp;").replace(" > ", " &gt; ")


def word_inline(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return re.sub(r"`([^`]+)`", r"\1", text)


def build_pdf(blocks: list[dict[str, Any]]) -> None:
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=12,
        leading=14,
        alignment=TA_JUSTIFY,
        textColor=colors.black,
        spaceAfter=6,
    )
    heading = ParagraphStyle(
        "ReportHeading",
        parent=body,
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=17,
        alignment=TA_LEFT,
        spaceBefore=8,
        spaceAfter=5,
        keepWithNext=True,
    )
    small = ParagraphStyle(
        "ReportTable",
        parent=body,
        fontSize=TABLE_FONT_SIZE,
        leading=10.2,
        alignment=TA_LEFT,
        spaceAfter=0,
    )
    story = []
    for block in blocks:
        if block["kind"] == "heading":
            story.append(Paragraph(reportlab_inline(block["text"]), heading))
        elif block["kind"] == "paragraph":
            story.append(Paragraph(reportlab_inline(block["text"]), body))
        elif block["kind"] == "list":
            for number, item in enumerate(block["items"], start=1):
                bullet = f"{number}." if block["ordered"] else "-"
                story.append(Paragraph(f"{bullet} {reportlab_inline(item)}", body))
        elif block["kind"] == "table":
            rows = [
                [Paragraph(reportlab_inline(cell), small) for cell in row]
                for row in block["rows"]
            ]
            table = Table(rows, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]
                )
            )
            story.extend([table, Spacer(1, 7)])
        elif block["kind"] == "image":
            image = PdfImage(str(ROOT / block["path"]))
            image.drawHeight = 2.95 * inch
            image.drawWidth = 6.65 * inch
            image.hAlign = "CENTER"
            story.extend([image, Spacer(1, 5)])

    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.black)
        canvas.drawCentredString(letter[0] / 2, 0.35 * inch, f"CS4032 | Page {document.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        str(PDF),
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="Idea Generator with Go / No-Go",
        author="Aliyah Ashraf and Eshal Fatima",
    )
    document.build(story, onFirstPage=footer, onLaterPages=footer)
    page_count = len(PdfReader(str(PDF)).pages)
    if page_count > PAGE_LIMIT:
        raise SystemExit(f"PDF has {page_count} pages; limit is {PAGE_LIMIT}.")
    print(f"PDF pages: {page_count}/{PAGE_LIMIT}")


def set_cell_borders(cell: Any) -> None:
    properties = cell._tc.get_or_add_tcPr()
    borders = properties.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        properties.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "6")
        element.set(qn("w:color"), "000000")


def build_docx(blocks: list[dict[str, Any]]) -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)
    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_after = Pt(5)

    for block in blocks:
        if block["kind"] == "heading":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.keep_with_next = True
            run = paragraph.add_run(word_inline(block["text"]))
            run.bold = True
            run.font.name = "Arial"
            run.font.size = Pt(14)
            run.font.color.rgb = RGBColor(0, 0, 0)
        elif block["kind"] == "paragraph":
            paragraph = document.add_paragraph(word_inline(block["text"]))
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif block["kind"] == "list":
            for number, item in enumerate(block["items"], start=1):
                prefix = f"{number}. " if block["ordered"] else "- "
                paragraph = document.add_paragraph(prefix + word_inline(item))
                paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif block["kind"] == "table":
            table = document.add_table(rows=0, cols=len(block["rows"][0]))
            table.autofit = True
            for row_data in block["rows"]:
                row = table.add_row()
                for cell, value in zip(row.cells, row_data):
                    cell.text = word_inline(value)
                    for paragraph in cell.paragraphs:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        for run in paragraph.runs:
                            run.font.name = "Arial"
                            run.font.size = Pt(9)
                            run.font.color.rgb = RGBColor(0, 0, 0)
                    properties = cell._tc.get_or_add_tcPr()
                    shading = OxmlElement("w:shd")
                    shading.set(qn("w:fill"), "FFFFFF")
                    properties.append(shading)
                    set_cell_borders(cell)
            document.add_paragraph()
        elif block["kind"] == "image":
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.add_run().add_picture(str(ROOT / block["path"]), width=Inches(6.65))
    document.save(DOCX)


def validate_docx() -> None:
    document = Document(DOCX)
    if document.styles["Normal"].font.size != Pt(12):
        raise SystemExit("DOCX general text is not 12 pt.")
    for paragraph in document.paragraphs:
        if not paragraph.text:
            continue
        is_heading = any(run.bold and run.font.size == Pt(14) for run in paragraph.runs)
        if not is_heading and paragraph.paragraph_format.alignment != WD_ALIGN_PARAGRAPH.JUSTIFY:
            raise SystemExit(f"DOCX body paragraph is not justified: {paragraph.text[:60]}")
        if is_heading and any(
            run.font.color.rgb not in (None, RGBColor(0, 0, 0)) for run in paragraph.runs
        ):
            raise SystemExit(f"DOCX heading is not black: {paragraph.text[:60]}")
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                shading = cell._tc.tcPr.find(qn("w:shd"))
                if shading is not None and shading.get(qn("w:fill")) != "FFFFFF":
                    raise SystemExit("DOCX table contains shaded cells.")
                borders = cell._tc.tcPr.first_child_found_in("w:tcBorders")
                if borders is None or any(
                    borders.find(qn(f"w:{edge}")) is None
                    for edge in ("top", "left", "bottom", "right")
                ):
                    raise SystemExit("DOCX table does not have complete cell borders.")
    print("DOCX: 12 pt body, justified paragraphs, black 14 pt headings, outlined white tables")


def main() -> None:
    create_architecture_diagram()
    blocks = parse_markdown(MARKDOWN.read_text(encoding="utf-8"))
    build_pdf(blocks)
    build_docx(blocks)
    validate_docx()
    print(f"Wrote {PDF.name}, {DOCX.name}, and {DIAGRAM.name} in {ROOT}")


if __name__ == "__main__":
    main()
