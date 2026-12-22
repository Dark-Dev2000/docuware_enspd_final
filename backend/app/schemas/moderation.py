"""Schemas Pydantic v2 du domaine Modération / Notifications (contrat section 6, Jalon 3).

Les corps de requete sont en snake_case strict (extra="forbid" pour le JSON) ; les
noms de champs des reponses correspondent EXACTEMENT a ceux du contrat.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.document import BadgeSource, OrigineDocument, StatutDocument, VisibiliteDocument
from app.schemas.document import DocumentResume


# ------------------------------------------------------------------ moderation
class DecisionBody(BaseModel):
    """Corps JSON EXACT de POST /api/versions/{id_version}/decision.

    Validation croisee : motif OBLIGATOIRE non vide si decision=REJETE (sinon 422
    VALIDATION_ERROR), facultatif si VALIDE (contrat section 4.3).
    """

    model_config = ConfigDict(extra="forbid")

    decision: Literal["VALIDE", "REJETE"]
    motif: str | None = None

    @model_validator(mode="after")
    def _motif_requis_si_rejete(self) -> "DecisionBody":
        if self.decision == "REJETE" and (self.motif is None or not self.motif.strip()):
            raise ValueError("Le motif est obligatoire pour un rejet (decision=REJETE).")
        return self


class DecisionResponse(BaseModel):
    """Reponse 200 de POST /api/versions/{id_version}/decision."""

    id_version: int
    id_document: int
    decision: str
    statut_version: str
    statut_document: str
    nombre_rejets: int


class RollbackResponse(BaseModel):
    """Reponse 200 de POST /api/documents/{id}/rollback/{version_id}."""

    id_document: int
    id_version_courante: int
    numero_version: int
    statut_document: str


# ------------------------------------------------------------------ queue de moderation
class DocumentQueueItem(DocumentResume):
    """Fiche resume identique a l'explorateur PLUS les champs propres a la file :
    id_version (la version EN_ATTENTE ciblee par la decision) et commentaire du depot.
    progression_ocr est heritee de DocumentResume (toujours None ici : la file ne
    liste que des documents EN_ATTENTE, donc deja sortis du traitement OCR)."""

    id_version: int
    commentaire: str | None = None


class QueueResponse(BaseModel):
    """Reponse de GET /api/moderation/queue : {"items", "total", "page", "page_size"}."""

    items: list[DocumentQueueItem]
    total: int
    page: int
    page_size: int


# ------------------------------------------------------------------ notifications
class NotificationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    titre: str
    contenu: str | None
    id_document: int | None
    lue: bool
    date_creation: datetime


class NotificationListResponse(BaseModel):
    """Reponse de GET /api/notifications : page + compteur de non-lues (toutes)."""

    items: list[NotificationItem]
    total: int
    page: int
    page_size: int
    non_lues: int


class NotificationLueResponse(BaseModel):
    """Reponse 200 de PATCH /api/notifications/{id}/read."""

    id: int
    lue: bool
