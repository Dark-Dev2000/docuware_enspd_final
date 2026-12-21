"""Conversion Markdown / HTML -> PDF A4 cote serveur (creation directe, Jalon 2).

xhtml2pdf est retenu : pur Python, aucune dependance systeme (image Docker slim).
WeasyPrint serait une alternative mais impose Pango/Cairo au Dockerfile.
"""
import io

import markdown
from xhtml2pdf import pisa

from app.core.errors import ErreurAPI

_STYLE_A4 = """
@page { size: a4 portrait; margin: 2cm; }
body { font-family: Helvetica, sans-serif; font-size: 11pt; color: #1f2937; line-height: 1.5; }
h1, h2, h3, h4 { color: #00355F; }
code, pre { font-family: Courier, monospace; font-size: 10pt; background-color: #f1f5f9; }
table { border-collapse: collapse; }
th, td { border: 1px solid #94a3b8; padding: 4px 6px; }
blockquote { color: #475569; border-left: 3px solid #0F766E; padding-left: 8px; }
"""


def markdown_vers_html(contenu: str) -> str:
    return markdown.markdown(contenu, extensions=["extra", "sane_lists"])


def generer_pdf(contenu: str) -> bytes:
    """Convertit le contenu fourni (Markdown par defaut, HTML s'il commence par une balise)
    en un PDF A4 ; leve une erreur uniforme 400 si la conversion ne produit pas de PDF.
    """
    texte = contenu.strip()
    if texte.startswith("<") and ">" in texte[:200]:
        corps = texte  # HTML fourni directement
    else:
        corps = markdown_vers_html(texte)
    document = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<style>{_STYLE_A4}</style></head><body>{corps}</body></html>"
    )
    sortie = io.BytesIO()
    pisa.CreatePDF(document, dest=sortie, encoding="utf-8")
    pdf = sortie.getvalue()
    if not pdf.startswith(b"%PDF") or len(pdf) < 100:
        raise ErreurAPI(
            status_code=400,
            code="GENERATION_PDF_IMPOSSIBLE",
            message="La conversion du contenu fourni en PDF a echoue.",
        )
    return pdf
