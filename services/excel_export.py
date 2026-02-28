# services/excel_export.py
# Generates a formatted Excel report from project analysis data
# Includes 6 analysis sheets + one raw reviews sheet per app

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from models import Project, App, AppAnalysis, Analysis, Review
from database import SessionLocal
from collections import defaultdict
import json
import io
from datetime import datetime

# ─────────────────────────────────────────────
# COLOURS
# ─────────────────────────────────────────────

INDIGO       = "4F46E5"
WHITE        = "FFFFFF"
LIGHT_GRAY   = "F9FAFB"
DARK_GRAY    = "374151"
RED_LIGHT    = "FEE2E2"
GREEN_LIGHT  = "DCFCE7"
BLUE_LIGHT   = "DBEAFE"
PURPLE_LIGHT = "EDE9FE"

MONTH_COLORS = [
    "EEF2FF", "E0F2FE", "F0FDF4", "FFF7ED",
    "FDF4FF", "FFF1F2", "F0FDFA", "FFFBEB",
    "F5F3FF", "FDF2F8", "ECFDF5", "EFF6FF",
]
# 12 pastel colours — one per month when splitting reviews by month

# ─────────────────────────────────────────────
# STYLE HELPERS
# ─────────────────────────────────────────────

def header_font():
    return Font(bold=True, color=WHITE, size=11, name="Arial")

def header_fill():
    return PatternFill("solid", fgColor=INDIGO)

def subheader_font():
    return Font(bold=True, color=DARK_GRAY, size=10, name="Arial")

def subheader_fill(color=LIGHT_GRAY):
    return PatternFill("solid", fgColor=color)

def body_font():
    return Font(size=9, name="Arial")

def center_align():
    return Alignment(horizontal="center", vertical="center", wrap_text=True)

def left_align():
    return Alignment(horizontal="left", vertical="top", wrap_text=True)

def thin_border():
    side = Side(style="thin", color="E5E7EB")
    return Border(left=side, right=side, top=side, bottom=side)

def apply_header(cell, value):
    cell.value = value
    cell.font = header_font()
    cell.fill = header_fill()
    cell.alignment = center_align()
    cell.border = thin_border()

def apply_subheader(cell, value, fill_color=LIGHT_GRAY):
    cell.value = value
    cell.font = subheader_font()
    cell.fill = subheader_fill(fill_color)
    cell.alignment = left_align()
    cell.border = thin_border()

def apply_cell(cell, value, fill_color=None, font=None):
    cell.value = value
    cell.alignment = left_align()
    cell.border = thin_border()
    cell.font = font or body_font()
    if fill_color:
        cell.fill = PatternFill("solid", fgColor=fill_color)

# ─────────────────────────────────────────────
# SHEET 1 — SUMMARY
# ─────────────────────────────────────────────

def build_summary_sheet(ws, project, analysis, apps):
    ws.title = "Summary"
    ws.column_dimensions["A"].width = 25
    ws.column_dimensions["B"].width = 60

    row = 1
    ws.merge_cells(f"A{row}:B{row}")
    cell = ws[f"A{row}"]
    cell.value = "RivalReview — Project Summary"
    cell.font = Font(bold=True, size=14, color=INDIGO, name="Arial")
    cell.alignment = center_align()
    row += 2

    metadata = [
        ("Project Name", project.name),
        ("Store", "Google Play Store" if project.store == "playstore" else "Apple App Store"),
        ("Period Start", project.period_start.strftime("%d %b %Y")),
        ("Period End", project.period_end.strftime("%d %b %Y")),
        ("Apps Analysed", str(len(apps))),
        ("Total Reviews Scraped", str(sum(a.review_count or 0 for a in apps))),
        ("Reviews Analysed", str(sum(a.selected_count or 0 for a in apps))),
        ("Report Generated", datetime.now().strftime("%d %b %Y %H:%M")),
    ]

    for label, value in metadata:
        apply_subheader(ws[f"A{row}"], label)
        apply_cell(ws[f"B{row}"], value)
        row += 1

    row += 1
    apply_header(ws[f"A{row}"], "App Name")
    apply_header(ws[f"B{row}"], "Reviews Scraped / Analysed")
    row += 1

    for app in apps:
        apply_cell(ws[f"A{row}"], app.name)
        apply_cell(
            ws[f"B{row}"],
            f"{(app.review_count or 0):,} scraped / {(app.selected_count or 0):,} analysed",
        )
        row += 1

    row += 1
    ws.merge_cells(f"A{row}:B{row}")
    apply_header(ws[f"A{row}"], "Cross-App PM Summary")
    row += 1

    ws.merge_cells(f"A{row}:B{row}")
    cell = ws[f"A{row}"]
    cell.value = analysis.combined_summary if analysis else ""
    cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    cell.border = thin_border()
    cell.font = body_font()
    ws.row_dimensions[row].height = 120

# ─────────────────────────────────────────────
# SHEET 2 — SENTIMENT TREND
# ─────────────────────────────────────────────

def build_sentiment_sheet(ws, analysis, apps):
    ws.title = "Sentiment Trend"

    if not analysis:
        ws["A1"].value = "No sentiment data available."
        return

    sentiment_trend = json.loads(analysis.sentiment_trend)

    all_months = set()
    for app_data in sentiment_trend.values():
        for d in app_data:
            all_months.add(d["month"])
    months = sorted(all_months)

    col = 1
    ws.cell(row=1, column=col).value = "Month"
    ws.cell(row=1, column=col).font = subheader_font()
    col += 1

    for app in apps:
        ws.cell(row=1, column=col).value = app.name
        ws.cell(row=1, column=col).font = Font(bold=True, color=INDIGO, name="Arial")
        ws.cell(row=1, column=col).alignment = center_align()
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + 1)
        col += 2

    col = 2
    for app in apps:
        ws.cell(row=2, column=col).value = "Positive %"
        ws.cell(row=2, column=col).fill = PatternFill("solid", fgColor=GREEN_LIGHT)
        ws.cell(row=2, column=col).font = subheader_font()
        ws.cell(row=2, column=col + 1).value = "Negative %"
        ws.cell(row=2, column=col + 1).fill = PatternFill("solid", fgColor=RED_LIGHT)
        ws.cell(row=2, column=col + 1).font = subheader_font()
        col += 2

    for row_idx, month in enumerate(months):
        row = row_idx + 3
        date_obj = datetime.strptime(month, "%Y-%m")
        ws.cell(row=row, column=1).value = date_obj.strftime("%b %Y")
        ws.cell(row=row, column=1).font = subheader_font()

        col = 2
        for app in apps:
            app_data = sentiment_trend.get(app.name, [])
            month_data = next((d for d in app_data if d["month"] == month), None)
            positive = month_data["positive"] if month_data else ""
            negative = month_data["negative"] if month_data else ""

            pos_cell = ws.cell(row=row, column=col)
            pos_cell.value = positive
            pos_cell.font = body_font()
            if positive:
                pos_cell.fill = PatternFill("solid", fgColor=GREEN_LIGHT)

            neg_cell = ws.cell(row=row, column=col + 1)
            neg_cell.value = negative
            neg_cell.font = body_font()
            if negative:
                neg_cell.fill = PatternFill("solid", fgColor=RED_LIGHT)

            col += 2

    for col_idx in range(1, col):
        ws.column_dimensions[get_column_letter(col_idx)].width = 16

# ─────────────────────────────────────────────
# SHEETS 3/4/5 — MATRIX TABLES
# ─────────────────────────────────────────────

def build_matrix_sheet(ws, title, apps, category, fill_color):
    ws.title = title

    db = SessionLocal()
    app_analyses = {}
    try:
        for app in apps:
            aa = db.query(AppAnalysis).filter(AppAnalysis.app_id == app.id).first()
            if aa:
                app_analyses[app.id] = json.loads(getattr(aa, category))
    finally:
        db.close()

    apply_header(ws.cell(row=1, column=1), "Rank")
    ws.column_dimensions["A"].width = 8

    for col_idx, app in enumerate(apps):
        col = col_idx * 2 + 2
        apply_header(ws.cell(row=1, column=col), f"{app.name} — Theme")
        ws.column_dimensions[get_column_letter(col)].width = 35
        apply_header(ws.cell(row=1, column=col + 1), "Volume")
        ws.column_dimensions[get_column_letter(col + 1)].width = 10

    max_items = max(
        (len(app_analyses.get(app.id, [])) for app in apps),
        default=0,
    )

    for row_idx in range(min(max_items, 20)):
        row = row_idx + 2
        bg = "FFFFFF" if row_idx % 2 == 0 else LIGHT_GRAY

        ws.cell(row=row, column=1).value = row_idx + 1
        ws.cell(row=row, column=1).alignment = center_align()
        ws.cell(row=row, column=1).fill = PatternFill("solid", fgColor=bg)
        ws.cell(row=row, column=1).font = body_font()

        for col_idx, app in enumerate(apps):
            col = col_idx * 2 + 2
            items = app_analyses.get(app.id, [])
            item = items[row_idx] if row_idx < len(items) else None

            theme_cell = ws.cell(row=row, column=col)
            vol_cell = ws.cell(row=row, column=col + 1)

            if item:
                apply_cell(theme_cell, item.get("theme", ""), bg)
                apply_cell(vol_cell, item.get("volume", ""), bg)
            else:
                apply_cell(theme_cell, "—", bg)
                apply_cell(vol_cell, "—", bg)

# ─────────────────────────────────────────────
# SHEET 6 — APP SUMMARIES
# ─────────────────────────────────────────────

def build_app_summaries_sheet(ws, apps):
    ws.title = "App Summaries"
    ws.column_dimensions["A"].width = 25
    ws.column_dimensions["B"].width = 80

    row = 1
    apply_header(ws.cell(row=row, column=1), "App")
    apply_header(ws.cell(row=row, column=2), "PM Summary")
    row += 1

    db = SessionLocal()
    try:
        for app in apps:
            aa = db.query(AppAnalysis).filter(AppAnalysis.app_id == app.id).first()
            if aa and aa.summary_text:
                apply_cell(ws.cell(row=row, column=1), app.name, LIGHT_GRAY)
                cell = ws.cell(row=row, column=2)
                apply_cell(cell, aa.summary_text)
                ws.row_dimensions[row].height = 90
                row += 1
    finally:
        db.close()

# ─────────────────────────────────────────────
# SHEETS 7+ — RAW REVIEWS PER APP
# One sheet per app, reviews split by month as column groups
# ─────────────────────────────────────────────

def build_reviews_sheet(ws, app):
    # one sheet per app — reviews grouped by month side by side
    # each month group = Date | Rating | Review Text columns

    # safe sheet name — Excel limits to 31 chars, no special chars
    def safe_sheet_name(name, max_len=31):
        # Excel forbids: : \ / ? * [ ]
        forbidden = set(':\\/ ?*[]')
        safe = ''.join(c for c in name if c not in forbidden)
        safe = safe.strip()
        if not safe:
            return "Sheet1"
        if len(safe) > max_len:
            return safe[: max_len - 3] + "..."
        return safe

    ws.title = safe_sheet_name(app.name)

    db = SessionLocal()
    try:
        reviews = (
            db.query(Review)
            .filter(Review.app_id == app.id)
            .order_by(Review.date.asc())
            .all()
        )
    finally:
        db.close()

    if not reviews:
        ws["A1"].value = "No reviews found for this app."
        ws["A1"].font = body_font()
        return

    # group reviews by month
    monthly = defaultdict(list)
    for r in reviews:
        month_key = r.date.strftime("%Y-%m")
        monthly[month_key].append(r)

    months = sorted(monthly.keys())

    # title row
    ws.merge_cells(f"A1:{get_column_letter(len(months) * 3)}1")
    title_cell = ws["A1"]
    title_cell.value = f"{app.name} — Scraped Reviews by Month"
    title_cell.font = Font(bold=True, size=12, color=INDIGO, name="Arial")
    title_cell.alignment = center_align()

    # summary row — review counts per month
    ws.merge_cells(f"A2:{get_column_letter(len(months) * 3)}2")
    total_cell = ws["A2"]
    total_cell.value = (
        f"Total reviews: {len(reviews):,}  |  "
        f"Months: {len(months)}  |  "
        f"Period: {months[0]} to {months[-1]}"
    )
    total_cell.font = Font(italic=True, size=9, color="6B7280", name="Arial")
    total_cell.alignment = center_align()

    # month header row (row 3) + column headers (row 4)
    for m_idx, month in enumerate(months):
        base_col = m_idx * 3 + 1
        color = MONTH_COLORS[m_idx % len(MONTH_COLORS)]

        # month label spanning 3 columns
        date_obj = datetime.strptime(month, "%Y-%m")
        month_label = date_obj.strftime("%B %Y")
        month_count = len(monthly[month])

        ws.merge_cells(
            start_row=3,
            start_column=base_col,
            end_row=3,
            end_column=base_col + 2,
        )
        month_cell = ws.cell(row=3, column=base_col)
        month_cell.value = f"{month_label}  ({month_count:,} reviews)"
        month_cell.font = Font(bold=True, size=10, name="Arial", color=DARK_GRAY)
        month_cell.fill = PatternFill("solid", fgColor=color)
        month_cell.alignment = center_align()
        month_cell.border = thin_border()

        # column sub-headers
        headers = ["Date", "Rating", "Review Text"]
        widths = [12, 8, 60]
        for h_idx, (header, width) in enumerate(zip(headers, widths)):
            col = base_col + h_idx
            cell = ws.cell(row=4, column=col)
            cell.value = header
            cell.font = subheader_font()
            cell.fill = PatternFill("solid", fgColor=color)
            cell.alignment = center_align()
            cell.border = thin_border()
            ws.column_dimensions[get_column_letter(col)].width = width

    # data rows — write reviews per month
    max_reviews = max(len(reviews_list) for reviews_list in monthly.values())

    for row_idx in range(max_reviews):
        excel_row = row_idx + 5
        bg = "FFFFFF" if row_idx % 2 == 0 else "F9FAFB"

        for m_idx, month in enumerate(months):
            base_col = m_idx * 3 + 1
            month_reviews = monthly[month]
            color = MONTH_COLORS[m_idx % len(MONTH_COLORS)]
            row_bg = bg if row_idx % 2 == 0 else color

            if row_idx < len(month_reviews):
                review = month_reviews[row_idx]

                date_cell = ws.cell(row=excel_row, column=base_col)
                date_cell.value = review.date.strftime("%d %b %Y")
                date_cell.font = body_font()
                date_cell.fill = PatternFill("solid", fgColor=row_bg)
                date_cell.alignment = Alignment(horizontal="center", vertical="top")
                date_cell.border = thin_border()

                rating_cell = ws.cell(row=excel_row, column=base_col + 1)
                rating_cell.value = review.rating
                rating_cell.font = body_font()
                rating_cell.fill = PatternFill("solid", fgColor=row_bg)
                rating_cell.alignment = Alignment(horizontal="center", vertical="top")
                rating_cell.border = thin_border()

                text_cell = ws.cell(row=excel_row, column=base_col + 2)
                text_cell.value = (review.text or "").strip() if review.text else ""
                text_cell.font = body_font()
                text_cell.fill = PatternFill("solid", fgColor=row_bg)
                text_cell.alignment = Alignment(
                    horizontal="left",
                    vertical="top",
                    wrap_text=True,
                )
                text_cell.border = thin_border()
            else:
                # empty cells to maintain grid structure
                for h_idx in range(3):
                    cell = ws.cell(row=excel_row, column=base_col + h_idx)
                    cell.fill = PatternFill("solid", fgColor=row_bg)
                    cell.border = thin_border()

    # freeze top 4 rows so headers stay visible when scrolling
    ws.freeze_panes = "A5"

    # add note at top right about the data
    note_col = get_column_letter(len(months) * 3 + 1)
    ws[f"{note_col}3"].value = "* Reviews with no text are included for rating analysis"
    ws[f"{note_col}3"].font = Font(
        italic=True,
        size=8,
        color="9CA3AF",
        name="Arial",
    )

# ─────────────────────────────────────────────
# MAIN EXPORT FUNCTION
# ─────────────────────────────────────────────

def generate_excel(project_id: str) -> bytes:
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError("Project not found")

        apps = project.apps
        analysis = db.query(Analysis).filter(Analysis.project_id == project_id).first()

        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        # analysis sheets (1-6)
        build_summary_sheet(wb.create_sheet(), project, analysis, apps)
        build_sentiment_sheet(wb.create_sheet(), analysis, apps)
        build_matrix_sheet(wb.create_sheet(), "Pain Points", apps, "pain_points", RED_LIGHT)
        build_matrix_sheet(wb.create_sheet(), "Loves", apps, "loves", GREEN_LIGHT)
        build_matrix_sheet(wb.create_sheet(), "Feature Requests", apps, "feature_requests", BLUE_LIGHT)
        build_app_summaries_sheet(wb.create_sheet(), apps)

        # raw review sheets — one per app (sheets 7+)
        for app in apps:
            build_reviews_sheet(wb.create_sheet(), app)

        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        return buffer.read()

    finally:
        db.close()
