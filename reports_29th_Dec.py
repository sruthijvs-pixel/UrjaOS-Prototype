"""PDF reports for buyers and lenders."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FOREST = colors.HexColor("#12382A")


def make_pdf(title, subtitle, sections, notes):
    """sections: list of (heading, [(label, value), ...])."""
    buf = BytesIO()
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=10.5, leading=14, textColor=FOREST)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=19, leading=24)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12.5, spaceBefore=10, spaceAfter=4)
    warn = ParagraphStyle("w", parent=body, textColor=colors.HexColor("#5A6208"), fontName="Helvetica-Bold")
    flow = [Paragraph(title, h1), Paragraph(subtitle, body), Spacer(1, 6),
            Paragraph("Prototype report based on simulated factory data. Not a verified declaration.", warn)]
    for heading, rows in sections:
        flow.append(Paragraph(heading, h2))
        t = Table([[Paragraph(str(a), body), Paragraph(str(b), body)] for a, b in rows], colWidths=[95 * mm, 75 * mm])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), .5, colors.HexColor("#D5E3D0")),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        flow.append(t)
    flow.append(Paragraph("How this was worked out", h2))
    flow += [Paragraph("- " + n, body) for n in notes]
    SimpleDocTemplate(buf, pagesize=A4, title=title, leftMargin=20 * mm, rightMargin=20 * mm,
                      topMargin=18 * mm, bottomMargin=18 * mm).build(flow)
    return buf.getvalue()
