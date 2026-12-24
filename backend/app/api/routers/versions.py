"""Routes Versions du contrat (section 6) :
Jalon 2 : GET /versions/{id}/download — verifie la visibilite (403 ACCES_REFUSE sinon)
puis renvoie le fichier en streaming. Nom servi = titre du document + extension reelle ;
?inline=true -> Content-Disposition inline pour l'apercu PDF dans le navigateur, sinon
attachment.
Jalon 3 : POST /versions/{id_version}/decision — decision VALIDE / REJETE d'un
moderateur (ou administrateur) sur une version EN_ATTENTE, avec verrou anti-double
decision (SELECT ... FOR UPDATE, contrat section 4.3), ecriture de `validation`,
journalisation OBLIGATOIRE, notification de l'auteur et alerte 3 rejets aux administrateurs.
"""
import logging
import mimetypes
import unicodedata
from urllib.parse import quote

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import charger_perimetres_en_mandat, get_current_user, get_db, require_role
from app.api.routers.documents import (
    ROLES_PUBLICATION_DIRECTE,
    _charger_pour_acces,
    _verifier_acces,
)
from app.api.routers.moderation import couvre_document
from app.core.errors import ErreurAPI
from app.models.audit import JournalActivite
from app.models.document import Document, StatutDocument, VersionDocument
from app.models.moderation import DecisionModeration, Notification, Validation
from app.models.utilisateur import RoleUtilisateur, Utilisateur
from app.schemas.moderation import DecisionBody, DecisionResponse
from app.services import storage

logger = logging.getLogger("ged_enspd.versions")

router = APIRouter(prefix="/versions", tags=["Versions"])


@router.get(
    "/{id_version}/download",
    summary="Telecharge le fichier d'une version (apres verification de la visibilite)",
    response_class=FileResponse,
)
async def telecharger_version(
    id_version: int,
    inline: bool = Query(False, description="true : apercu inline (PDF navigateur), sinon attachment"),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    version = await db.get(VersionDocument, id_version)
    if version is None:
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE", message="Cette version de document n'existe pas.",
            details={"id_version": id_version},
        )
    document = await _charger_pour_acces(db, version.id_document)
    await _verifier_acces(db, document, utilisateur_courant)

    # C1 (revue 2026-12-24) : une version NON VALIDE (rejetee, en attente, en OCR) d'un
    # document par ailleurs VALIDE n'est servie qu'a son AUTEUR et au STAFF — un autre
    # etudiant recoit 404 (pas de fuite d'existence du contenu relus/rejete).
    if (
        version.statut != StatutDocument.VALIDE
        and utilisateur_courant.role not in ROLES_PUBLICATION_DIRECTE
        and document.id_auteur != utilisateur_courant.id
    ):
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cette version de document n'est pas disponible.",
            details={"id_version": version.id},
        )

    chemin = storage.chemin_absolu(version.chemin_fichier)
    if not chemin.is_file():
        logger.error("Fichier de stockage introuvable pour la version %s : %s", version.id, chemin)
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE",
            message="Le fichier associe a cette version est introuvable sur le stockage.",
        )

    extension = chemin.suffix.lstrip(".").lower() or "bin"
    mime = mimetypes.guess_type(chemin.name)[0] or "application/octet-stream"
    nom_complet = f"{document.titre}.{extension}"

    # fallback ASCII + nom UTF-8 (RFC 5987) pour les titres accentues
    sans_accents = unicodedata.normalize("NFKD", nom_complet)
    sans_accents = "".join(c for c in sans_accents if not unicodedata.combining(c))
    fallback = "".join(
        c if c.isascii() and (c.isalnum() or c in " ._-") else "_" for c in sans_accents
    ).strip() or "document"
    disposition = (
        f"{'inline' if inline else 'attachment'}; "
        f"filename=\"{fallback}\"; filename*=UTF-8''{quote(nom_complet)}"
    )
    return FileResponse(chemin, media_type=mime, headers={"Content-Disposition": disposition})


# ------------------------------------------------------------------ POST /versions/{id}/decision
@router.post(
    "/{id_version}/decision",
    response_model=DecisionResponse,
    summary="Decision de moderation VALIDE / REJETE sur une version EN_ATTENTE (verrou anti-double decision)",
)
async def decider_version(
    id_version: int,
    payload: DecisionBody,
    utilisateur_courant: Utilisateur = Depends(
        require_role(RoleUtilisateur.MODERATEUR, RoleUtilisateur.ADMINISTRATEUR)
    ),
    db: AsyncSession = Depends(get_db),
) -> DecisionResponse:
    version = await db.get(VersionDocument, id_version)
    if version is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cette version de document n'existe pas.",
            details={"id_version": id_version},
        )
    document = await db.get(Document, version.id_document)
    if document is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Le document associe a cette version n'existe plus.",
        )

    # Perimetre : l'ADMINISTRATEUR n'est JAMAIS hors perimetre ; le MODERATEUR doit
    # couvrir le document avec au moins un perimetre en mandat actif.
    if utilisateur_courant.role == RoleUtilisateur.MODERATEUR:
        perimetres = await charger_perimetres_en_mandat(db, utilisateur_courant.id)
        if not await couvre_document(db, perimetres, document):
            raise ErreurAPI(
                status_code=403,
                code="HORS_PERIMETRE",
                message="Ce document est hors de votre perimetre de moderation.",
                details={"id_document": document.id, "id_version": version.id},
            )

    # VERROU ANTI-DOUBLE DECISION (contrat section 4.3) : SELECT ... FOR UPDATE sur la
    # ligne version_document au moment de la decision — protege le titulaire + le
    # suppleant qui decident en parallèle (409 si deja traitee).
    statut_verrou = await db.scalar(
        sa.select(VersionDocument.statut)
        .where(VersionDocument.id == id_version)
        .with_for_update()
    )
    if statut_verrou != StatutDocument.EN_ATTENTE:
        raise ErreurAPI(
            status_code=409,
            code="DEJA_TRAITEE",
            message="Cette version a deja ete traitee par la moderation.",
            details={
                "id_version": version.id,
                "statut_actuel": statut_verrou.value if statut_verrou is not None else None,
            },
        )

    # C2 (revue 2026-12-24) : VERROU SUR LE DOCUMENT + version courante uniquement.
    # Approuver v1 alors que v2 (non relue) est courante faisait passer le document
    # VALIDE avec une version courante jamais examinee, telechargeable par tous.
    # Le FOR UPDATE du document serise aussi un depot de version concurrent.
    id_courante = await db.scalar(
        sa.select(Document.id_version_courante)
        .where(Document.id == document.id)
        .with_for_update()
    )
    if version.id != id_courante:
        raise ErreurAPI(
            status_code=409,
            code="VERSION_NON_COURANTE",
            message="Seule la version courante du document peut être traitée par la modération.",
            details={
                "id_version": version.id,
                "id_version_courante": id_courante,
            },
        )

    decision = DecisionModeration(payload.decision)
    statut_decision = StatutDocument(decision.value)  # VALIDE ou REJETE
    version.statut = statut_decision
    document.statut = statut_decision
    if decision == DecisionModeration.REJETE:
        document.nombre_rejets += 1

    db.add(
        Validation(
            id_version=version.id,
            id_moderateur=utilisateur_courant.id,
            decision=decision,
            motif=payload.motif.strip() if payload.motif else None,
        )
    )

    # Notification OBLIGATOIRE pour l'auteur du document (contrat section 4.3)
    if decision == DecisionModeration.REJETE:
        titre_notification = f"Document rejeté : {document.titre}"
        contenu_notification = payload.motif.strip() if payload.motif else None
    else:
        titre_notification = f"Document validé : {document.titre}"
        contenu_notification = (
            "Votre document a été validé par la modération et est désormais "
            "consultable selon sa visibilité."
        )
    db.add(
        Notification(
            id_destinataire=document.id_auteur,
            type="DECISION_MODERATION",
            titre=titre_notification[:200],
            contenu=contenu_notification,
            id_document=document.id,
        )
    )

    # Journalisation OBLIGATOIRE (contrat section 5.8)
    db.add(
        JournalActivite(
            id_utilisateur=utilisateur_courant.id,
            action="DECISION_MODERATION",
            details={
                "id_document": document.id,
                "id_version": version.id,
                "decision": decision.value,
                "motif": payload.motif,
                "id_moderateur": utilisateur_courant.id,
            },
        )
    )

    # ALERTE 3 REJETS (contrat section 4.3) : au 3e rejet d'un document, une
    # notification ALERTE_REJETS pour CHAQUE administrateur + entree journal.
    if decision == DecisionModeration.REJETE and document.nombre_rejets >= 3:
        administrateurs = (
            await db.scalars(
                sa.select(Utilisateur).where(Utilisateur.role == RoleUtilisateur.ADMINISTRATEUR)
            )
        ).all()
        for administrateur in administrateurs:
            db.add(
                Notification(
                    id_destinataire=administrateur.id,
                    type="ALERTE_REJETS",
                    titre=f"Alerte : 3 rejets pour « {document.titre} »"[:200],
                    contenu=(
                        f"Le document « {document.titre} » (id {document.id}) a atteint "
                        f"{document.nombre_rejets} rejets : une revue d'administration est requise."
                    ),
                    id_document=document.id,
                )
            )
        db.add(
            JournalActivite(
                id_utilisateur=utilisateur_courant.id,
                action="ALERTE_TROIS_REJETS",
                details={
                    "id_document": document.id,
                    "nombre_rejets": document.nombre_rejets,
                    "id_moderateur": utilisateur_courant.id,
                },
            )
        )

    await db.commit()
    await db.refresh(version)
    await db.refresh(document)
    return DecisionResponse(
        id_version=version.id,
        id_document=document.id,
        decision=decision.value,
        statut_version=version.statut.value,
        statut_document=document.statut.value,
        nombre_rejets=document.nombre_rejets,
    )
