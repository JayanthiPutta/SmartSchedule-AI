"""PDF timetables laid out like the college's Excel sheet: heading, class teacher, room, one row per day,
a LUNCH column, the Saturday note and a subject/teacher legend underneath."""
import io
from collections import defaultdict
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
BLACK = colors.black


def _unique(seq):
    out = []
    for x in seq:
        if x and x not in out:
            out.append(x)
    return out


def _label(items, kind):
    """Text of one timetable cell. items = the classes in that slot (several for an elective period)."""
    first = items[0]
    if first["is_elective"]:
        codes = "/".join(_unique(escape(e["subject_code"]) for e in items))
        if kind == "section":
            teachers = ", ".join(escape(e["faculty"]) for e in items)
            rooms = " / ".join(escape(e["room"]) for e in items)
            return f"<b>{codes}</b><br/><font size='6.5'>({teachers})</font><br/><font size='6.5'>Rooms: {rooms}</font>"
        return (f"<b>{codes}</b> (elective)<br/><font size='6.5'>{escape(first['section'])}</font>"
                f"<br/><font size='6.5'>{escape(first['room'])}</font>")
    if kind == "section":
        who = f"<br/><font size='6.5'>({escape(first['faculty'])})</font>" if first["faculty"] else ""
        return f"<b>{escape(first['subject_code'])}</b>{who}"
    if kind == "faculty":
        return f"<b>{escape(first['subject_code'])}</b><br/><font size='6.5'>{escape(first['section'])} · {escape(first['room'])}</font>"
    return (f"<b>{escape(first['subject_code'])}</b><br/><font size='6.5'>{escape(first['section'])}"
            f"<br/>{escape(first['faculty'])}</font>")


def _page(page, st, styles):
    D, P, B = st.days_per_week, st.periods_per_day, st.break_after
    times = list(st.period_times or [])
    times += [""] * (P - len(times))
    head = [""] + [Paragraph(f"<b>{escape(times[p] or f'Period {p + 1}')}</b>", styles["head"]) for p in range(P)]
    if B:
        head.insert(B + 1, Paragraph(f"<b>{escape(st.lunch_time or 'LUNCH')}</b>", styles["head"]))
    grid = defaultdict(list)
    for e in page["entries"]:
        grid[(e["day"], e["period"])].append(e)

    rows, spans = [head], []
    for d in range(D):
        row, col = [Paragraph(f"<b>{DAYS[d]}</b>", styles["cell"])], 1
        for p in range(P):
            if B and p == B:
                row.append(Paragraph("<b>LUNCH</b>", styles["cell"]))
                col += 1
            items = grid.get((d, p))
            if items:
                row.append(Paragraph(_label(items, page["kind"]), styles["cell"]))
                prev = grid.get((d, p - 1))
                if items[0]["block_id"] and prev and prev[0]["block_id"] == items[0]["block_id"]:
                    row[-1] = ""                                         # merged with the previous period (lab block)
                    spans.append(((col - 1, d + 1), (col, d + 1)))
            else:
                row.append("")
            col += 1
        rows.append(row)
    n_cols = len(head)
    if st.saturday_note and D < 6:
        rows.append([Paragraph("<b>SAT</b>", styles["cell"]), Paragraph(escape(st.saturday_note), styles["cell"])]
                    + [""] * (n_cols - 2))
        spans.append(((1, len(rows) - 1), (n_cols - 1, len(rows) - 1)))

    style = [("GRID", (0, 0), (-1, -1), 0.6, BLACK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
             ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#EEEEEE"))]
    if B:
        style.append(("BACKGROUND", (B + 1, 1), (B + 1, D), colors.HexColor("#F6F6F6")))
    style += [("SPAN", a, b) for a, b in spans]
    avail = landscape(A4)[0] - 40
    day_w, lunch_w = 38, 66
    period_w = (avail - day_w - (lunch_w if B else 0)) / P
    widths = [day_w] + [period_w] * P
    if B:
        widths.insert(B + 1, lunch_w)
    heights = [30] + [50] * D + ([30] if len(rows) > D + 1 else [])
    table = Table(rows, colWidths=widths, rowHeights=heights)
    table.setStyle(TableStyle(style))

    story = []
    if st.department_name:
        story.append(Paragraph(f"<b>{escape(st.department_name)}</b>", styles["title"]))
    if st.session_note:
        story.append(Paragraph(escape(st.session_note), styles["center"]))
    if st.title:
        story.append(Paragraph(f"<b>{escape(st.title)}</b>", styles["center"]))
    story.append(Spacer(1, 6))
    for line in page["left"]:
        story.append(Paragraph(f"<b>{escape(line)}</b>", styles["left"]))
    story.append(Paragraph(f"<b>{escape(page['heading'])}</b>", styles["left"]))
    story += [Spacer(1, 3), table]
    if page["legend"]:
        story += [Spacer(1, 6), Paragraph(escape(page["legend"]), styles["legend"])]
    return story


def timetable_pdf(pages, st) -> bytes:
    styles = {
        "title": ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=13, leading=16, alignment=1),
        "center": ParagraphStyle("c", fontName="Helvetica", fontSize=9.5, leading=12, alignment=1),
        "left": ParagraphStyle("l", fontName="Helvetica", fontSize=10, leading=13),
        "head": ParagraphStyle("h", fontName="Helvetica", fontSize=7.5, leading=9, alignment=1),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=9.5, alignment=1),
        "legend": ParagraphStyle("lg", fontName="Helvetica", fontSize=8, leading=11),
    }
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=20, rightMargin=20, topMargin=18, bottomMargin=16,
                            title="Timetable")
    story = []
    for i, page in enumerate(pages):
        if i:
            story.append(PageBreak())
        story += _page(page, st, styles)
    doc.build(story)
    return buf.getvalue()
