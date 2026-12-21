"""Interface ISOLEE du moteur OCR (contrat section 1 : PaddleOCR jamais dans la requete HTTP).

Ce module est le SEUL endroit qui connait PaddleOCR : les routers et l'API n'importent
jamais le moteur directement. Une indisponibilite ou un echec OCR ne bloque jamais le
reste de la GED : le worker marque simplement le job ECHEC avec un message.

- OCR_ENGINE=MOCK (defaut dev/tests) : simule ~2 s de traitement avec progression
  incrementale et renvoie un texte factice + un PDF factice contenant ce texte.
- OCR_ENGINE=PADDLE : moteur reel, extras OPTIONNELS -> pip install -e ".[ocr]"
  (paddleocr/paddlepaddle ne sont JAMAIS dans les dependances de base).
"""
import asyncio
import io
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.core.config import get_settings

logger = logging.getLogger("ged_enspd.ocr")

ProgressionCallback = Callable[[int], Awaitable[None]]

# Paliers simules par le moteur MOCK (~0,4 s par palier : ~2 s au total)
_PALIERS_MOCK = (10, 30, 50, 70, 90)


class ErreurMoteurOcr(Exception):
    """Toute impossibilite du moteur OCR (indisponible, image illisible, panne)."""


@dataclass
class ResultatOcr:
    texte: str
    pdf_bytes: bytes  # PDF recherchable (images + couche texte)


async def executer_ocr(
    images: list[bytes], *, callback_progression: ProgressionCallback | None = None
) -> ResultatOcr:
    """Point d'entree unique du worker : choisit le moteur et renvoie texte + PDF."""
    async def _progression_neutre(_: int) -> None:
        return None

    callback = callback_progression or _progression_neutre
    moteur = (get_settings().ocr_engine or "MOCK").strip().upper()
    if moteur == "MOCK":
        return await _moteur_mock(images, callback)
    if moteur == "PADDLE":
        return await _moteur_paddle_async(images, callback)
    raise ErreurMoteurOcr(f"Moteur OCR inconnu : {moteur} (valeurs attendues : MOCK, PADDLE).")


# ------------------------------------------------------------------ moteur MOCK
async def _moteur_mock(images: list[bytes], callback: ProgressionCallback) -> ResultatOcr:
    for palier in _PALIERS_MOCK:
        await asyncio.sleep(0.4)  # simule la duree d'un vrai traitement OCR
        await callback(palier)

    from app.services import pdf_service  # import paresseux (evite tout cycle)

    texte = (
        "ENSPD — Document scanné (simulation OCR, moteur MOCK)\n"
        f"{len(images)} page(s) image traitée(s).\n"
        "École Nationale Supérieure Polytechnique de Douala — Université de Douala.\n"
        "Ce texte factice valide le flux asynchrone complet : dépôt 202, worker, "
        "progression, texte_ocr, PDF recherchable et indexation tsvector.\n"
    )
    pdf_bytes = pdf_service.generer_pdf(
        "# Document scanné (OCR MOCK)\n\n" + texte.replace("\n", "  \n")
    )
    await callback(95)
    return ResultatOcr(texte=texte, pdf_bytes=pdf_bytes)


# ------------------------------------------------------------------ moteur PADDLE
async def _moteur_paddle_async(images: list[bytes], callback: ProgressionCallback) -> ResultatOcr:
    await callback(10)
    try:
        resultat = await asyncio.to_thread(_moteur_paddle, images)
    finally:
        await callback(90)
    return resultat


def _moteur_paddle(images: list[bytes]) -> ResultatOcr:
    """PaddleOCR reel : redressement + extraction texte + PDF recherchable.

    Execute dans un thread (jamais dans la boucle evenementielle, jamais en requete HTTP).
    """
    try:
        import tempfile
        from pathlib import Path

        from paddleocr import PaddleOCR  # extras OPTIONNELS : pip install -e ".[ocr]"
    except Exception as exc:  # pragma: no cover - depend de l'installation
        raise ErreurMoteurOcr(
            "PaddleOCR est indisponible : installez les extras OCR (pip install -e \".[ocr]\")."
        ) from exc

    try:
        try:
            moteur = PaddleOCR(lang=get_settings().ocr_lang, use_angle_cls=True, show_log=False)
        except TypeError:  # versions recentes : show_log supprime
            moteur = PaddleOCR(lang=get_settings().ocr_lang, use_angle_cls=True)

        textes_pages: list[str] = []
        with tempfile.TemporaryDirectory() as dossier:
            for index, image in enumerate(images, start=1):
                chemin_image = Path(dossier) / f"page_{index:02d}.png"
                chemin_image.write_bytes(image)
                brut = moteur.ocr(str(chemin_image), cls=True)
                lignes: list[str] = []
                for page in brut or []:
                    for bloc in page or []:
                        # format classique : [boite, (texte, confiance)]
                        lignes.append(str(bloc[1][0]))
                textes_pages.append("\n".join(lignes))

        texte = "\n\n".join(t for t in textes_pages if t)
        pdf_bytes = _pdf_recherchable(images, textes_pages)
        return ResultatOcr(texte=texte, pdf_bytes=pdf_bytes)
    except ErreurMoteurOcr:
        raise
    except Exception as exc:
        raise ErreurMoteurOcr(f"Echec du moteur PaddleOCR : {exc}") from exc


def _pdf_recherchable(images: list[bytes], textes_pages: list[str]) -> bytes:
    """PDF A4 : chaque page porte l'image source + sa couche de texte INVISIBLE
    (render mode 3) -> le texte extrait reste cherchable/copiable."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    try:
        from PIL import Image  # pillow (transitif via reportlab/xhtml2pdf)

        dimensions = []
        for image in images:
            with Image.open(io.BytesIO(image)) as im:
                dimensions.append(im.size)
    except Exception:
        dimensions = [None] * len(images)

    sortie = io.BytesIO()
    dessin = canvas.Canvas(sortie, pagesize=A4)
    largeur_page, hauteur_page = A4
    for index, image in enumerate(images):
        if index:
            dessin.showPage()
        if dimensions[index]:
            largeur_img, hauteur_img = dimensions[index]
            echelle = min((largeur_page - 20) / largeur_img, (hauteur_page - 20) / hauteur_img)
            dessin.drawImage(
                ImageReader(io.BytesIO(image)),
                x=(largeur_page - largeur_img * echelle) / 2,
                y=(hauteur_page - hauteur_img * echelle) / 2,
                width=largeur_img * echelle,
                height=hauteur_img * echelle,
            )
        texte_page = textes_pages[index] if index < len(textes_pages) else ""
        if texte_page:
            couche = dessin.beginText(10, 12)
            couche.setTextRenderMode(3)  # 3 = invisible : texte recherchable
            couche.setFont("Helvetica", 8)
            for ligne in texte_page.splitlines():
                couche.textLine(ligne)
            dessin.drawText(couche)
    dessin.save()
    return sortie.getvalue()
