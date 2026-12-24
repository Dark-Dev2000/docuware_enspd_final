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
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from app.core.config import get_settings

logger = logging.getLogger("ged_enspd.ocr")

ProgressionCallback = Callable[[int], Awaitable[None]]

# Moteur PaddleOCR instancié UNE fois (chargement de modèles coûteux) ; remis à
# None après une panne pour re-tenter l'initialisation au job suivant.
_MOTEUR_CACHE = None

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


def _initialiser_moteur():
    """B2 (revue 2026-12-24) : init compatible PaddleOCR 2.x ET 3.x.
    3.x REFUSE show_log (ValueError, pas TypeError) et cls. On essaie du plus récent
    au plus ancien, en repli minimal si tout le reste échoue."""
    try:
        from paddleocr import PaddleOCR  # extras OPTIONNELS : pip install -e ".[ocr]"
    except Exception as exc:
        raise ErreurMoteurOcr(
            "PaddleOCR est indisponible : installez les extras OCR (pip install -e \".[ocr]\")."
        ) from exc
    lang = get_settings().ocr_lang
    essais = (
        {"lang": lang},
        {"lang": lang, "show_log": False},
        {"lang": lang, "use_angle_cls": True, "show_log": False},
    )
    dernier_echec: Exception | None = None
    for kwargs in essais:
        try:
            return PaddleOCR(**kwargs)
        except (TypeError, ValueError) as exc:
            dernier_echec = exc
    raise ErreurMoteurOcr(
        f"Initialisation de PaddleOCR impossible (versions 2.x/3.x essayées) : {dernier_echec}"
    )


def _extraire_lignes(brut: object) -> list[str]:
    """B2 (revue 2026-12-24) : parse les DEUX formats de résultat :
    - 3.x : dict {'rec_texts': [...]} (ou liste de dicts, une par page) ;
    - 2.x : liste [[boîte, (texte, confiance)]]."""
    lignes: list[str] = []
    if brut is None:
        return lignes
    if isinstance(brut, dict):
        for texte in brut.get("rec_texts") or []:
            lignes.append(str(texte))
        return lignes
    if isinstance(brut, list):
        for page in brut:
            if page is None:
                continue
            if isinstance(page, dict):
                for texte in page.get("rec_texts") or []:
                    lignes.append(str(texte))
            else:
                for bloc in page or []:
                    try:
                        lignes.append(str(bloc[1][0]))
                    except Exception:  # noqa: BLE001 — bloc malformé ignoré
                        continue
    return lignes


def _moteur_paddle(images: list[bytes]) -> ResultatOcr:
    """PaddleOCR reel : redressement + extraction texte + PDF recherchable.

    Execute dans un thread (jamais dans la boucle evenementielle, jamais en requete HTTP).
    """
    global _MOTEUR_CACHE
    try:
        if _MOTEUR_CACHE is None:
            _MOTEUR_CACHE = _initialiser_moteur()
        moteur = _MOTEUR_CACHE

        textes_pages: list[str] = []
        with tempfile.TemporaryDirectory() as dossier:
            for index, image in enumerate(images, start=1):
                chemin_image = Path(dossier) / f"page_{index:02d}.png"
                chemin_image.write_bytes(image)
                # B2 : JAMAIS de cls= (refusé en 3.x) — le moteur gère l'orientation seul
                brut = moteur.ocr(str(chemin_image))
                textes_pages.append("\n".join(_extraire_lignes(brut)))

        texte = "\n\n".join(t for t in textes_pages if t)
        pdf_bytes = _pdf_recherchable(images, textes_pages)
        return ResultatOcr(texte=texte, pdf_bytes=pdf_bytes)
    except ErreurMoteurOcr:
        raise
    except Exception as exc:
        _MOTEUR_CACHE = None  # moteur en panne : ré-init à la prochaine tentative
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
