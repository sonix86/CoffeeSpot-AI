"""Build the three-page CoffeeSpot AI proposal from audited evidence."""

import argparse
import csv
from html import escape
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
INK = colors.HexColor("#261D16")
MUTED = colors.HexColor("#5E544A")
COFFEE = colors.HexColor("#74452E")
GREEN = colors.HexColor("#276853")
LINE = colors.HexColor("#D9CFC1")
CREAM = colors.HexColor("#F7F1E7")
MARGIN = 46
WIDTH = A4[0] - 2 * MARGIN - 12


def register_fonts():
    for directory, regular, bold in (
        (Path("C:/Windows/Fonts"), "arial.ttf", "arialbd.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ):
        if (directory / regular).is_file() and (directory / bold).is_file():
            pdfmetrics.registerFont(TTFont("Proposal", directory / regular))
            pdfmetrics.registerFont(TTFont("Proposal-Bold", directory / bold))
            pdfmetrics.registerFontFamily("Proposal", normal="Proposal", bold="Proposal-Bold")
            return
    raise RuntimeError("Install Arial (Windows) or DejaVu Sans (Linux) to render multilingual names.")


def style(size, leading, *, bold=False, shade=INK, before=0, after=0, alignment=0):
    return ParagraphStyle(
        "proposal", fontName="Proposal-Bold" if bold else "Proposal", fontSize=size,
        leading=leading, textColor=shade, spaceBefore=before, spaceAfter=after, alignment=alignment,
    )


def link(label, url):
    return f'<a href="{escape(url, quote=True)}" color="#276853"><u>{escape(label)}</u></a>'


def label(canvas, x, y, value, size=9, shade=INK, bold=False):
    canvas.setFont("Proposal-Bold" if bold else "Proposal", size)
    canvas.setFillColor(shade)
    canvas.drawString(x, y, value)


class ReviewChart(Flowable):
    def __init__(self, counts):
        super().__init__()
        self.counts = counts
        self.width = WIDTH
        self.height = 91

    def draw(self):
        canvas = self.canv
        canvas.setFillColor(CREAM)
        canvas.roundRect(0, 0, WIDTH, self.height, 7, fill=1, stroke=0)
        label(canvas, 13, 72, "Uzum product reviews by supplied sentiment label", 10, bold=True)
        maximum = max(self.counts.values())
        for y, key, title, shade in ((50, "pos", "Positive", GREEN), (29, "neg", "Negative", COFFEE)):
            label(canvas, 14, y + 1, title, 8.5)
            bar_width = (WIDTH - 127) * self.counts[key] / maximum
            canvas.setFillColor(shade)
            canvas.roundRect(77, y, bar_width, 11, 2, fill=1, stroke=0)
            label(canvas, 84 + bar_width, y + 1, f"{self.counts[key]:,}", 8.5, bold=True)
        label(canvas, 13, 10, "Figure 1. Counts from the pinned legacy CSV. Labels come from product star ratings.", 8, MUTED)


class AppSketch(Flowable):
    def __init__(self):
        super().__init__()
        self.width = WIDTH
        self.height = 350

    def draw(self):
        canvas = self.canv
        canvas.setFillColor(CREAM)
        canvas.setStrokeColor(LINE)
        canvas.roundRect(0, 0, WIDTH, self.height, 9, fill=1, stroke=1)
        label(canvas, 16, 325, "CoffeeSpot AI", 16, bold=True)
        label(canvas, 16, 307, "Find areas for a new coffee shop in Tashkent", 9, MUTED)
        for x, width, title, value in (
            (16, 150, "District", "Yakkasaray"),
            (176, 123, "Competition radius", "500 m"),
        ):
            label(canvas, x, 283, title, 8, MUTED, True)
            canvas.setFillColor(colors.white)
            canvas.roundRect(x, 251, width, 24, 4, fill=1, stroke=1)
            label(canvas, x + 8, 259, value, 9)
            label(canvas, x + width - 17, 259, "v", 8, MUTED)
        canvas.setFillColor(GREEN)
        canvas.roundRect(309, 251, WIDTH - 325, 24, 4, fill=1, stroke=0)
        label(canvas, 320, 259, "Analyze locations", 9, colors.white, True)

        map_width = 283
        panel_x = 311
        label(canvas, 16, 234, "Interactive map", 10, bold=True)
        label(canvas, panel_x, 234, "Ranked locations", 10, bold=True)
        canvas.setFillColor(colors.HexColor("#E9E8D7"))
        canvas.roundRect(16, 92, map_width, 132, 5, fill=1, stroke=1)
        canvas.setStrokeColor(colors.white)
        canvas.setLineWidth(5)
        for route in (
            [(19, 112), (86, 145), (188, 149), (292, 198)],
            [(33, 204), (99, 183), (180, 179), (292, 132)],
            [(111, 98), (107, 148), (126, 219)],
            [(189, 96), (211, 158), (220, 219)],
        ):
            path = canvas.beginPath()
            path.moveTo(*route[0])
            for point in route[1:]:
                path.lineTo(*point)
            canvas.drawPath(path)
        canvas.setFillColor(COFFEE)
        for x, y in ((51, 132), (125, 177), (163, 149), (242, 171), (270, 135)):
            canvas.circle(x, y, 4.1, fill=1, stroke=0)
        for x, y, letter in ((85, 154, "A"), (194, 159, "B"), (231, 196, "C")):
            canvas.setFillColor(GREEN)
            canvas.circle(x, y, 9, fill=1, stroke=0)
            label(canvas, x - 3, y - 3, letter, 8, colors.white, True)
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(1)
        canvas.setFillColor(colors.white)
        canvas.roundRect(23, 183, 16, 34, 3, fill=1, stroke=1)
        label(canvas, 28, 204, "+", 10, MUTED)
        label(canvas, 29, 189, "-", 10, MUTED)
        canvas.setFillColor(COFFEE)
        canvas.circle(20, 78, 3, fill=1, stroke=0)
        label(canvas, 28, 75, "Existing cafés", 8, MUTED)
        canvas.setFillColor(GREEN)
        canvas.circle(113, 78, 3, fill=1, stroke=0)
        label(canvas, 121, 75, "Recommended search areas", 8, MUTED)

        for y, title, mock_score in ((187, "1. Area A", 82), (151, "2. Area B", 76), (115, "3. Area C", 70)):
            canvas.setFillColor(colors.white)
            canvas.roundRect(panel_x, y, WIDTH - panel_x - 16, 30, 4, fill=1, stroke=1)
            label(canvas, panel_x + 8, y + 11, title, 9, bold=True)
            label(canvas, WIDTH - 72, y + 11, f"{mock_score} / 100", 8, GREEN, True)
        canvas.setFillColor(colors.white)
        canvas.roundRect(16, 16, WIDTH - 32, 45, 4, fill=1, stroke=1)
        label(canvas, 25, 43, "Selected area A | Why it ranks here", 10, bold=True)
        label(canvas, 25, 26, "Example: nearby offices and transit support demand. Review evidence is unavailable.", 8.5, MUTED)


def draw_footer(canvas, document):
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN, 40, A4[0] - MARGIN, 40)
    label(canvas, MARGIN, 25, "CSAI-3210  /  CoffeeSpot AI", 8, MUTED)
    canvas.setFont("Proposal", 8)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(A4[0] - MARGIN, 25, f"{document.page} / 3")


def build(output, legacy, geography, repository):
    register_fonts()
    h2 = style(13.3, 16, bold=True, shade=COFFEE, before=15, after=7)
    body = style(10.25, 14.4, after=8)
    small = style(8.65, 11.7, shade=MUTED, after=5)
    cell = style(9, 12)
    numeric = style(9, 12, alignment=TA_RIGHT)
    story = [
        Paragraph("COFFEESPOT AI  /  PROJECT PROPOSAL", style(9, 12, bold=True, shade=GREEN, after=8)),
        Paragraph("AI-Powered Coffee Shop Location<br/>Recommendation System for Tashkent", style(24, 27, bold=True, after=8)),
        Paragraph("Sofiya Raxmankulova  |  Webster University in Tashkent  |  CSAI-3210", small),
        Paragraph("Professor Mukhammadmuso Abduzhabbarov", small),
    ]

    def section(text):
        story.append(Paragraph(text, h2))

    def paragraph(text):
        story.append(Paragraph(text, body))

    section("1. Problem and user")
    paragraph("An entrepreneur planning to open a coffee shop in Tashkent will use this application to identify promising locations based on customer demand, competition, accessibility, and customer reviews. Location affects who can reach a shop and which alternatives they already have. A shortlist helps the entrepreneur decide which areas to visit before spending time on premises or leases.")
    section("2. Your two AI areas and how they connect")
    paragraph(f"<b>Language Models.</b> The pretrained multilingual E5-small model turns review text into numeric vectors. <b>Classical Machine Learning.</b> I will fit and evaluate a logistic regression classifier that maps these vectors to positive and negative sentiment probabilities. Café-level predictions and review coverage will inform the market-gap component of the ranking when evidence is sufficient. {link('E5 model card', 'https://huggingface.co/intfloat/multilingual-e5-small')}")
    section("3. Data")
    paragraph(f"The pilot uses OpenStreetMap data for Yakkasaray district. {escape(geography['description'])} Tags can be incomplete and each presumptive competitor needs verification. Roads and facilities support a pedestrian activity proxy. No pedestrian counts have been verified. {link('OSM district boundary', 'https://www.openstreetmap.org/relation/2443769')}")
    rows = [[Paragraph(f"<b>{value}</b>", cell) for value in ("OpenStreetMap record", "Mapped name", "WGS84 lat, lon")]]
    for record in geography["sample"]:
        rows.append([
            Paragraph(escape(record["osm_id"]), cell), Paragraph(escape(record["name"]), cell),
            Paragraph(f"{float(record['latitude']):.5f}, {float(record['longitude']):.5f}", numeric),
        ])
    table = Table(rows, colWidths=[124, WIDTH - 248, 124], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CREAM), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, LINE),
    ]))
    story += [table, Spacer(1, 8)]
    legacy_url = "https://github.com/sssplash6/uzbek-sentiment-analysis/blob/57502be9171c269d234e6772fcafd66ee353cd21/uzum_reviews_binary.csv"
    paragraph(f"I inspected a legacy dataset of {legacy['rows']:,} Uzum Market product reviews with {legacy['exact_duplicates']['duplicates_after_first']:,} extra exact duplicates. Stars reproduce the labels, so only text may enter the classifier. The product and café domains differ. The pilot has zero verified café reviews. Original, consented café feedback is the planned source. {link('Legacy CSV', legacy_url)}")
    story += [ReviewChart(legacy["labels"]), PageBreak()]

    section("4. How you will know it works")
    paragraph("Compare a majority-class predictor, TF-IDF with logistic regression, and multilingual E5 embeddings with logistic regression on the same held-out data. Group duplicate texts and, where feasible, keep entire cafés together. Fit TF-IDF only on training data and tune on validation data. Report macro F1 as the primary metric, together with accuracy, per-class precision and recall, F1, and confusion matrices. Use manually labeled café reviews for the final sentiment test when enough are available and report whether E5 beats TF-IDF.")
    paragraph("Verify sampled café and transit records, district containment, accessibility filters and distance calculations. Compare the shortlist to a baseline based on demand indicators and competitor distance. Check top-result overlap across weight and radius settings. Record coverage and reviewer or site-visit observations where available. The ranking is an exploratory assessment of suitability.")
    section("5. App sketch")
    paragraph("The entrepreneur selects a district and radius. The app ranks new search areas, marks them on the map, and shows the evidence for each score.")
    story += [AppSketch(), Spacer(1, 7), Paragraph("Figure 2. Interface wireframe. Markers, scores, and the explanation are illustrative. The app will show 5–10 areas.", small), PageBreak()]

    section("6. Plan, roles and risks")
    paragraph("I will check source data, train and evaluate the classifier, verify the locations and present the live demonstration. The milestones below describe the planned course schedule.")
    for week, milestone in (
        (9, "Present the concept, verified sample rows, data plot, app sketch and GitHub repository."),
        (10, "Collect and clean café reviews and map data. Document duplicates and missing values."),
        (11, "Train the sentiment classifier and implement the majority and TF-IDF baselines."),
        (12, "Show a real map, ranked areas, sentiment predictions and measured baseline results."),
        (13, "Finish model evaluation, geographic verification and ranking sensitivity checks."),
        (14, "Refine the app, test incomplete-data cases, finish documentation and deploy the MVP."),
        (15, "Run a live demo of location recommendations and present the final evaluation."),
    ):
        paragraph(f"<b>Week {week}.</b> {milestone}")
    paragraph("<b>Risk 1. Too few reviews with usable rights.</b> Plan B is to collect a smaller, consented sample in one district and label it by hand. Use product reviews only for initial or transfer experiments if rights are verified, with domain results reported separately.")
    paragraph("<b>Risk 2. No measured pedestrian traffic.</b> Plan B is to use walkable infrastructure and nearby activity indicators as a documented proxy, and to manually check a sample of candidate areas.")
    section("7. Ethics and data rights")
    paragraph(f"Credit OpenStreetMap contributors and follow the ODbL. Keep raw survey text private and exclude personal details. Use review sources with clear permissions for the intended storage, labeling and training. A small or selective sample can exaggerate complaints, so show counts and coverage and suppress unsupported claims. Incomplete mapping and proxy scores can misdirect investment. Before acting, the entrepreneur should check the site, rent, zoning, ownership and permissions independently. {link('OSM copyright and license', 'https://www.openstreetmap.org/copyright')}")
    section("8. Repository and AI-use statement")
    if repository:
        paragraph(f"CoffeeSpot AI repository root — {link(repository, repository)}.")
    else:
        old_root = "https://github.com/sonix86/ReviewGuard"
        paragraph(f"CoffeeSpot AI currently has a local Git repository. Its GitHub root is pending confirmation. {link(old_root, old_root)} is the verified root of the previous project.")
    paragraph("ChatGPT and Codex supported planning, source research, data inspection scripts, documentation and proposal drafting. I will verify the code and results, train and assess the models, and explain the work during the demonstration. AI-assisted code and analysis will be disclosed in the repository.")

    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=41, bottomMargin=54, title="CoffeeSpot AI Project Proposal",
        author="Sofiya Raxmankulova",
    )
    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=ROOT / "data/raw/osm_yakkasaroy", help="Audited OSM snapshot directory")
    parser.add_argument("--repository", help="Verified CoffeeSpot AI GitHub repository root")
    parser.add_argument("--output", type=Path, default=ROOT / "output/pdf/proposal_raxmankulova.pdf")
    args = parser.parse_args()
    legacy = json.loads((ROOT / "reports/metrics/legacy_reviews.json").read_text(encoding="utf-8"))
    metadata = json.loads((args.snapshot / "metadata.json").read_text(encoding="utf-8"))
    with (args.snapshot / "cafes.csv").open(encoding="utf-8-sig", newline="") as source:
        cafes = [
            row for row in csv.DictReader(source)
            if row["district"] == metadata["district"] and row["category"] == "cafe"
        ]
    if len(cafes) < 5:
        parser.error("Expected at least five audited café records for the proposal")
    unnamed = sum(not row["name"] for row in cafes)
    geography = {
        "description": (
            f"The {metadata['osm_data_at'][:10]} source query returned {metadata['input_rows']:,} OSM rows before clipping. "
            f"Inside the district, {len(cafes):,} café-tagged objects were mapped, including {unnamed:,} with no name."
        ),
        "sample": [dict(row, osm_id=row["cafe_id"], name=row["name"] or "[Name missing]") for row in cafes[:5]],
    }
    build(args.output, legacy, geography, args.repository)


if __name__ == "__main__":
    main()
