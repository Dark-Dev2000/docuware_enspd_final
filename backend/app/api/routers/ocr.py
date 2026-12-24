"""Routes OCR du contrat (section 6, Jalon 2) :
POST /ocr/scan : recoit 1 a 10 images, cree document + version v1 + ocr_job EN_COURS et
renvoie IMMEDIATEMENT 202 (PaddleOCR JAMAIS dans la requete HTTP synchrone) ;
GET /ocr/status/{document_id} : statut DERIVE du job (TRAITEMENT_OCR | PRET | ECHEC).
"""
import io
import logging
import zipfile
from pathlib import Path

import sqlalchemy as sa
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.api.routers.documents import (
    _badge_source,
    _charger_pour_acces,
    _verifier_acces,
    _verifier_referentiels,
)
from app.core.errors import ErreurAPI
from app.models.academic import Promotion
from app.models.document import (
    Document,
    OcrJob,
    OrigineDocument,
    StatutDocument,
    StatutOcrJob,
    VersionDocument,
    VisibiliteDocument,
)
from app.models.utilisateur import Utilisateur
from app.schemas.document import OcrScanResponse, OcrStatutResponse
from app.services import storage

logger = logging.getLogger("ged_enspd.ocr")

router = APIRouter(prefix="/ocr", tags=["OCR"])

MAX_IMAGES_PAR_SCAN = 10


# ------------------------------------------------------------------ POST /ocr/scan
@router.post(
    "/scan",
    response_model=OcrScanResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Scan : 1 a 10 images -> job OCR asynchrone (202 immediate, statut TRAITEMENT_OCR)",
)
async def lancer_scan_ocr(
    images: list[UploadFile] = File(..., description="1 a 10 fichiers image"),
    titre: str = Form(..., min_length=1, max_length=255),
    description: str | None = Form(None),
    id_type: int = Form(...),
    id_module: int = Form(...),
    id_promotion: int = Form(...),
    id_axe: int | None = Form(None),
    visibilite: VisibiliteDocument = Form(...),
    commentaire: str | None = Form(None),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OcrScanResponse:
    if not images:
        raise ErreurAPI(
            status_code=422, code="VALIDATION_ERROR",
            message="Au moins une image est requise pour un scan.",
            details=[{"champ": "images", "message": "Champ obligatoire (1 a 10 images)."}],
        )
    if len(images) > MAX_IMAGES_PAR_SCAN:
        raise ErreurAPI(
            status_code=422, code="VALIDATION_ERROR",
            message=f"{MAX_IMAGES_PAR_SCAN} images maximum par scan.",
            details=[{"champ": "images", "message": f"maximum {MAX_IMAGES_PAR_SCAN}", "recu": len(images)}],
        )
    # M9 (revue 2026-12-24) : garde titre non vide (le min_length du Form s'applique
    # au titre BRUT — «     » créait un document au titre vide après strip).
    if not (titre or "").strip():
        raise ErreurAPI(
            status_code=422, code="VALIDATION_ERROR",
            message="Le titre ne peut pas etre vide ou compose d'espaces uniquement.",
            details=[{"champ": "titre", "message": "1 a 255 caracteres non blancs."}],
        )

    await _verifier_referentiels(
        db,
        id_type=id_type,
        id_module=id_module,
        id_promotion=id_promotion,
        id_axe=id_axe,
    )

    # lecture PAR CHUNKS de chaque image : 413 si > 20 Mo, 415 si MIME non image
    contenus = [await storage.lire_image_stream(image) for image in images]

    # archive ZIP des pages : fichier de la version v1 pendant le traitement ;
    # le worker OCR la REMPLACERA par le PDF recherchable genere.
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as zip_archive:
        for index, (contenu, image) in enumerate(zip(contenus, images), start=1):
            suffixe = Path(image.filename or "").suffix.lower() or ".png"
            zip_archive.writestr(f"page_{index:02d}{suffixe}", contenu)
    depot = storage.ecrire_octets(archive.getvalue(), "zip")

    document = Document(
        titre=titre.strip(),
        description=(description or None),
        statut=StatutDocument.TRAITEMENT_OCR,  # conclut VALIDE / EN_ATTENTE a la fin du job
        visibilite=visibilite,
        origine=OrigineDocument.SCAN,
        badge_source=_badge_source(utilisateur_courant.role),
        annee_academique=(await db.get(Promotion, id_promotion)).annee_academique,
        id_type=id_type,
        id_promotion=id_promotion,
        id_axe=id_axe,
        id_module=id_module,
        id_auteur=utilisateur_courant.id,
    )
    db.add(document)
    await db.flush()

    version = VersionDocument(
        id_document=document.id,
        numero_version=1,
        chemin_fichier=depot.chemin,
        hash_sha256=depot.hash_sha256,
        taille_octets=depot.taille_octets,
        commentaire=(commentaire or None),
        statut=StatutDocument.TRAITEMENT_OCR,
        id_auteur=utilisateur_courant.id,
        nom_original=Path(images[0].filename or "").name or None,
    )
    db.add(version)
    await db.flush()
    document.id_version_courante = version.id

    job = OcrJob(
        id_document=document.id,
        id_version=version.id,
        statut=StatutOcrJob.EN_COURS,
        progression=0,
    )
    db.add(job)
    await db.commit()

    return OcrScanResponse(
        document_id=document.id,
        job_id=job.id,
        statut="TRAITEMENT_OCR",
        progression=0,
    )


# ------------------------------------------------------------------ GET /ocr/status/{document_id}
@router.get(
    "/status/{document_id}",
    response_model=OcrStatutResponse,
    summary="Statut du traitement OCR d'un document (derive du job : EN_COURS/TERMINE/ECHEC)",
)
async def statut_ocr(
    document_id: int,
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OcrStatutResponse:
    from app.api.routers.documents import _charger_pour_acces

    document = await _charger_pour_acces(db, document_id)
    await _verifier_acces(db, document, utilisateur_courant)

    job = await db.scalar(
        sa.select(OcrJob).where(OcrJob.id_document == document_id).order_by(OcrJob.id.desc()).limit(1)
    )
    if job is None:
        # document depose ou cree sans job OCR (IMPORT / CREATION)
        en_traitement = document.statut == StatutDocument.TRAITEMENT_OCR
        statut = "TRAITEMENT_OCR" if en_traitement else "PRET"
        progression = 0 if en_traitement else 100
        message_erreur = None
    else:
        statut = {
            StatutOcrJob.EN_COURS: "TRAITEMENT_OCR",
            StatutOcrJob.TERMINE: "PRET",
            StatutOcrJob.ECHEC: "ECHEC",
        }[job.statut]
        progression = 100 if job.statut == StatutOcrJob.TERMINE else job.progression
        message_erreur = job.message_erreur

    return OcrStatutResponse(
        document_id=document.id,
        statut=statut,
        progression=progression,
        statut_document=document.statut.value,
        message_erreur=message_erreur,
    )
