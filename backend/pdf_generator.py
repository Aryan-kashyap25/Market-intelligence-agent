from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def format_inline(text: str) -> str:
    text = escape(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda match: f"<b>{match[1] or match[2]}</b>", text)
    return re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", text)


def render_report_pdf(report_markdown: str, topic: str) -> bytes:
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=LETTER, rightMargin=54, leftMargin=54, topMargin=62, bottomMargin=56, title=topic)
    styles = getSampleStyleSheet()
    accent = colors.HexColor('#16704C')
    title = ParagraphStyle('ReportTitle', parent=styles['Heading1'], fontSize=27, leading=32, spaceAfter=20)
    section = ParagraphStyle('ReportSection', parent=styles['Heading2'], textColor=accent, spaceBefore=14, spaceAfter=6)
    normal = ParagraphStyle('ReportBody', parent=styles['Normal'], fontSize=10, leading=15, spaceAfter=5)
    items = [Paragraph('MARKET INTELLIGENCE', section), Paragraph(escape(topic), title)]
    for raw_line in report_markdown.splitlines():
        line = raw_line.strip()
        heading = re.match(r'^#{1,6}\s+(.+)', line)
        if heading:
            if heading[1].casefold() != topic.casefold():
                items.append(Paragraph(format_inline(heading[1]), section))
        elif line.startswith(('- ', '* ', '+ ')):
            items.append(Paragraph(f'&bull; {format_inline(line[2:])}', normal))
        elif line and line not in {'---', '***', '___'}:
            items.append(Paragraph(format_inline(line), normal))
        else:
            items.append(Spacer(1, 5))

    def footer(canvas, document):
        canvas.setStrokeColor(colors.HexColor('#D7E3DB'))
        canvas.line(54, 43, LETTER[0] - 54, 43)
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(colors.HexColor('#436156'))
        canvas.drawString(54, 29, 'SIGNAL / MARKET INTELLIGENCE')
        canvas.drawRightString(LETTER[0] - 54, 29, str(document.page))

    doc.build(items, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


def generate_pdf(report_markdown: str, topic: str) -> str:
    reports_dir = Path(__file__).resolve().parent / 'reports'
    reports_dir.mkdir(exist_ok=True)
    filename = f'Market_Report_{uuid4().hex[:8]}.pdf'
    (reports_dir / filename).write_bytes(render_report_pdf(report_markdown, topic))
    return filename
