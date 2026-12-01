"""Fill a role's cover-letter template for one job and render it as a PDF."""
import re
from pathlib import Path

from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from .config import DATA_DIR, profile, resumes_dir

CHARTER = "/System/Library/Fonts/Supplemental/Charter.ttc"
OUT_DIR = DATA_DIR / "cover-letters"


def _fonts() -> tuple[str, str]:
    if Path(CHARTER).exists():
        try:
            pdfmetrics.registerFont(TTFont("Charter", CHARTER, subfontIndex=0))
            pdfmetrics.registerFont(TTFont("Charter-Bold", CHARTER, subfontIndex=3))
            return "Charter", "Charter-Bold"
        except Exception:
            pass
    return "Times-Roman", "Times-Bold"


def template_path(role: str) -> Path:
    return resumes_dir() / "cover-letters" / f"cover-{role}.template.md"


def fill(role: str, company: str, title: str, why: str) -> str | None:
    p = template_path(role)
    if not p.exists():
        return None
    t = re.sub(r"<!--.*?-->", "", p.read_text(), flags=re.S).strip()
    return t.replace("{company}", company).replace("{role}", title).replace("{why_company}", why.strip())


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(job: dict) -> Path:
    text = fill(job["role"] or "agentic-ai", job["company"], _clean_title(job["title"]), job["why_company"] or "")
    if text is None:
        raise FileNotFoundError(template_path(job["role"] or "agentic-ai"))
    prof = profile()
    regular, bold = _fonts()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{re.sub(r'[^a-z0-9]+', '-', job['id'].lower())}.pdf"
    name = f"{prof['first_name']} {prof['last_name']}".strip()
    contact = "  |  ".join(x for x in (f"{prof['city']}, {prof['state']}".strip(", "), prof["phone"], prof["email"],
                                       prof["linkedin"].replace("https://", ""), prof["github"].replace("https://", "")) if x)
    base = ParagraphStyle("b", fontName=regular, fontSize=10.5, leading=14.5, alignment=TA_JUSTIFY, spaceAfter=9)
    small = ParagraphStyle("s", fontName=regular, fontSize=9, leading=11)
    st = [Paragraph(f"<b>{_esc(name)}</b>", ParagraphStyle("n", fontName=bold, fontSize=20, leading=22)),
          Paragraph(_esc(contact), small), HRFlowable(width="100%", thickness=0.7, color="black", spaceBefore=4, spaceAfter=14)]
    st += [Paragraph(_esc(p.strip()).replace("\n", "<br/>"), base) for p in text.split("\n\n") if p.strip()]
    SimpleDocTemplate(str(out), pagesize=letter, leftMargin=64, rightMargin=64, topMargin=56, bottomMargin=56,
                      title=f"Cover letter – {job['company']}", author=name).build(st)
    return out


def _clean_title(t: str) -> str:
    """'Software Engineer Intern 2027 (USA)' -> 'Software Engineer Intern'."""
    t = re.sub(r"\((usa|us|united states|winter \d{4}|summer \d{4}|fall \d{4}|spring \d{4})\)", "", t, flags=re.I)
    t = re.sub(r"\b20\d\d\b", "", t)
    return re.sub(r"\s+", " ", t).strip(" -–,")
