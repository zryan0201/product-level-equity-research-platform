"""Render the shareable two-page brief. Run with reportlab from any directory."""

from datetime import datetime
import json
import os
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

DOCS = Path(__file__).resolve().parents[1]
REPO = "https://github.com/zryan0201/product-level-equity-research-platform"
SEC = "https://www.sec.gov/Archives/edgar/data/1321655/000132165526000048/pltr-20260930.htm"
MEASURES = json.loads((DOCS / "verification/q3-2026.json").read_text())
W, H = 612, 792
M = 40
CONTENT = W - M * 2
INK = "#132535"
QUIET = "#425568"
GREEN = "#0B645C"
LINE = "#CFDBE2"
FAINT = "#EDF4F5"


def text(c, x, y, value, size, *, bold=False, color=INK):
    c.setFillColor(HexColor(color))
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.drawString(x, y, value)


def paragraph(c, x, top, value, width=CONTENT, *, size=10.5, leading=15, color=INK):
    style = ParagraphStyle(
        "brief", fontName="Helvetica", fontSize=size, leading=leading,
        textColor=HexColor(color), alignment=TA_LEFT,
    )
    block = Paragraph(value, style)
    _, height = block.wrap(width, H)
    if top - height < 46:
        raise ValueError("Portfolio content collides with the footer")
    block.drawOn(c, x, top - height)
    return top - height


def line(c, y):
    c.setStrokeColor(HexColor(LINE))
    c.setLineWidth(0.6)
    c.line(M, y, W - M, y)


def link(c, x, y, label, url):
    text(c, x, y, label, 9, bold=True, color=GREEN)
    width = c.stringWidth(label, "Helvetica-Bold", 9)
    c.linkURL(url, (x, y - 2, x + width, y + 11), relative=0)


def footer(c, page):
    line(c, 36)
    text(c, M, 21, "SENZHAO (RYAN) ZHANG   /   CAPSTONE ENGINEERING PORTFOLIO", 7.5, color=QUIET)
    text(c, W - M - 23, 21, f"0{page} / 02", 7.5, bold=True, color=QUIET)


def screenshot(c, x, y, width):
    # Frame the company filing and assistant from the original browser capture.
    source = ImageReader(DOCS / "screenshots/q3-evidence-assistant.png")
    full_width, full_height = source.getSize()
    left, top, right, bottom = 100, 358, 1342, 1005
    scale = width / (right - left)
    height = (bottom - top) * scale
    c.saveState()
    frame = c.beginPath()
    frame.roundRect(x, y, width, height, 7)
    c.clipPath(frame, stroke=0, fill=0)
    c.drawImage(source, x - left * scale, y + (bottom - full_height) * scale,
                full_width * scale, full_height * scale)
    c.restoreState()
    return height


def cover(c):
    text(c, M, 744, "ENGINEERING CASE STUDY  /  FINANCIAL DATA PRODUCTS", 9, bold=True, color=GREEN)
    text(c, M, 700, "Product-Level Equity", 35, bold=True)
    text(c, M, 663, "Research Platform", 35, bold=True)
    paragraph(c, M, 642, "Map what public companies sell, compare the right products, and check "
              "what the filings actually support.", size=13, leading=17, color=QUIET)
    line(c, 591)
    quarter = MEASURES["quarterly_consolidated_revenue"]
    sweep = MEASURES["browser_sweep"]
    metrics = [
        (f'{sweep["companies_tested"]:,}', "Technology issuers searchable"),
        (str(quarter["automatic_sec_company_facts"] + quarter["reviewed_sec_exhibits"]), "Q3 company revenue records"),
        (f'{sweep["view_checks"]:,}', "Browser research views checked"),
    ]
    for i, (number, label) in enumerate(metrics):
        x = M + i * (CONTENT / 3)
        text(c, x, 556, number, 28, bold=True, color=GREEN)
        text(c, x, 539, label, 9, color=QUIET)
    line(c, 525)
    text(c, M, 502, "THE PRODUCT PROBLEM", 9, bold=True, color=GREEN)
    paragraph(c, M, 491, "A sector peer list cannot tell you which products compete. A segment total cannot "
              "tell you what one product earns. The platform connects the sources without conflating those claims.")
    height = screenshot(c, M, 155, CONTENT)
    text(c, M, 155 + height + 12, "PALANTIR AIP  /  ACTUAL LOCAL BROWSER CAPTURE", 8.5, bold=True, color=GREEN)
    paragraph(c, M, 142, "The research workspace shows the dated company filing and a browser-based evidence assistant. "
              "Neither the filing nor the assistant claims that the company total is AIP revenue.", size=9.5, leading=13.5, color=QUIET)
    link(c, M, 91, "Open the official SEC filing", SEC)
    link(c, M, 72, "GitHub repository (access required)", REPO)
    footer(c, 1)
    c.showPage()


def technical(c):
    text(c, M, 744, "SYSTEM DESIGN  /  VALIDATION", 9, bold=True, color=GREEN)
    text(c, M, 704, "From source to research claim", 30, bold=True)
    paragraph(c, M, 684, "A Python and SQLite data pipeline, a FastAPI serving layer, and a React/TypeScript workspace "
              "with evidence and uncertainty visible at every step.", size=11.5, leading=16, color=QUIET)
    width = (CONTENT - 24) / 4
    stages = [
        ("01  EXTRACT", "SEC filings + official product pages"),
        ("02  QUALIFY", "Scope, identity and review gates"),
        ("03  SERVE", "Versioned data, FastAPI and FTS5"),
        ("04  VERIFY", "Workspace, local ranking and sources"),
    ]
    for i, (label, body) in enumerate(stages):
        x = M + (width + 8) * i
        c.setFillColor(HexColor(FAINT))
        c.roundRect(x, 577, width, 62, 6, stroke=0, fill=1)
        text(c, x + 10, 620, label, 8, bold=True, color=GREEN)
        paragraph(c, x + 10, 609, body, width - 20, size=9, leading=12)

    text(c, M, 551, "IMPLEMENTATION HIGHLIGHTS", 9, bold=True, color=GREEN)
    entries = [
        ("Normalize an uneven source landscape",
         "Route the Ciena prototype through schemas, source inventories and industry rules. For Q3, select actual fiscal periods by SEC issuer ID, reject year-to-date and post-cutoff facts, and link each accepted amount to EDGAR."),
        ("Keep the comparison narrow and explainable",
         "AIP Chatbot Studio and Microsoft Foundry Agent Service overlap in an agent-building workflow. The library preserves analyst inference, candidates and audit-only records separately; it does not promote them to validated substitutes."),
        ("Close the verification loop in the UI",
         "Inspect filing dates, scoped revenue, evidence and gaps; export a brief or test explicit scenario assumptions. The evidence assistant uses browser-side keyword ranking, not a remote chat service or generated financial claims."),
    ]
    for i, (title, body) in enumerate(entries):
        y = 529 - i * 81
        text(c, M, y, f"0{i + 1}", 10, bold=True, color=GREEN)
        text(c, M + 29, y, title, 12, bold=True)
        paragraph(c, M + 29, y - 8, body, CONTENT - 29, size=10.1, leading=14)
        line(c, y - 60)

    text(c, M, 288, "WHAT THE NUMBERS MEAN", 9, bold=True, color=GREEN)
    paragraph(c, M, 275, "<b>Release validation.</b> The sweep covered 768 issuers, 3,072 view checks and 3,840 API checks. "
              "GitHub Actions separately passed API, extraction, mobile backend and web build checks.")
    paragraph(c, M, 234, "<b>Evidence depth.</b> 517 issuers had quarterly consolidated revenue; 251 did not. "
              "The snapshot included named offerings for 162 issuers and selected editorial profiles for four. "
              "Q3 refers to fiscal periods ending July 1 to September 30, with filings through December 10, 2026.")
    paragraph(c, M, 178, "<b>Not claimed.</b> No measured matching-accuracy rate, live market feed or full cross-industry coverage. "
              "The next evaluation is an analyst-labeled benchmark of comparison precision, abstention and revenue scope.")
    line(c, 127)
    link(c, M, 105, "Engineering case study and code links", REPO + "/blob/main/docs/engineering-case-study.md")
    link(c, M, 86, "Reproduction guide", REPO + "#run-it")
    link(c, M, 67, "GitHub Actions verification", MEASURES["ci_run"])
    footer(c, 2)
    c.showPage()


def main():
    release = datetime.fromisoformat(MEASURES["browser_sweep_at_utc"])
    os.environ.setdefault("SOURCE_DATE_EPOCH", str(int(release.timestamp())))
    document = canvas.Canvas(str(DOCS / "product-intel-portfolio-brief.pdf"), pagesize=(W, H), invariant=1)
    document.setTitle("Product-Level Equity Research Platform | Engineering Portfolio")
    document.setAuthor("Senzhao (Ryan) Zhang")
    document.setCreator("ProductIntel capstone")
    document.setSubject("Capstone case study: SEC data, offering comparisons, provenance and validation")
    cover(document)
    technical(document)
    document.save()


if __name__ == "__main__":
    main()
