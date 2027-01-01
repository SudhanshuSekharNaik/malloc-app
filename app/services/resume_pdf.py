"""Lays out a tailored resume as a plain one-column PDF that hiring software can read."""
import io
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

from app.services.resume_tailor import Entry, TailoredContent

DASH = "-"  # the built-in bullet symbol is read back as a junk character
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=13)
NAME = ParagraphStyle("name", parent=BODY, fontName="Helvetica-Bold", fontSize=18, leading=22, alignment=TA_CENTER)
CONTACT = ParagraphStyle("contact", parent=BODY, fontSize=9, alignment=TA_CENTER)
HEADING = ParagraphStyle("heading", parent=BODY, fontName="Helvetica-Bold", fontSize=11, spaceBefore=8)
# The built-in PDF fonts cover Western European text only.
REPLACEMENTS = str.maketrans({"₹": "Rs ", "→": "->", "≥": ">=", "≤": "<=", "\u2011": "-", "\u00a0": " ", "•": "-", "●": "-", "▪": "-"})


def _text(value: str) -> str:
    return escape(value.translate(REPLACEMENTS).encode("cp1252", "ignore").decode("cp1252"))


def _entry(entry: Entry) -> list:
    title = ", ".join(f"<b>{_text(part)}</b>" if i == 0 else _text(part)
                      for i, part in enumerate(p for p in (entry.heading, entry.organisation) if p))
    details = " | ".join(_text(part) for part in (entry.location, entry.dates) if part)
    bullets = [ListItem(Paragraph(_text(b.text), BODY), leftIndent=10) for b in entry.bullets]
    head = [Spacer(1, 3), Paragraph(title, BODY), *([Paragraph(details, CONTACT.clone("left", alignment=0))] if details else [])]
    if not bullets:
        return [KeepTogether(head)]
    return [KeepTogether([*head, ListFlowable(bullets[:1], bulletType="bullet", start=DASH, leftIndent=10)]),
            *([ListFlowable(bullets[1:], bulletType="bullet", start=DASH, leftIndent=10)] if bullets[1:] else [])]


def render_resume(content: TailoredContent) -> bytes:
    story = [Paragraph(_text(content.name), NAME), Paragraph(_text(" | ".join(content.contact)), CONTACT)]

    def section(title: str, parts: list) -> None:
        if parts:
            story.extend([Paragraph(title, HEADING), HRFlowable(width="100%", thickness=0.6, color=HexColor("#444444")),
                          Spacer(1, 2), *parts])

    section("SUMMARY", [Paragraph(_text(content.summary), BODY)] if content.summary else [])
    section("SKILLS", [Paragraph(f"<b>{_text(g.group)}:</b> {_text(', '.join(g.items))}" if g.group
                                 else _text(", ".join(g.items)), BODY) for g in content.skills])
    section("EXPERIENCE", [part for e in content.experience for part in _entry(e)])
    section("PROJECTS", [part for e in content.projects for part in _entry(e)])
    section("EDUCATION", [part for e in content.education for part in _entry(e)])
    section("CERTIFICATIONS", [Paragraph(_text(item), BODY) for item in content.certifications])

    output = io.BytesIO()
    SimpleDocTemplate(output, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                      bottomMargin=14 * mm, title=f"{content.name} Resume", author=content.name).build(story)
    return output.getvalue()
