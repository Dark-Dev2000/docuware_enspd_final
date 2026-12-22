"""Registre des modeles SQLAlchemy (import complet pour Alembic)."""
from app.models.academic import Axe, Departement, Filiere, Module, Promotion
from app.models.audit import JournalActivite
from app.models.base import Base
from app.models.document import (
    BadgeSource,
    Document,
    Extension,
    OcrJob,
    OrigineDocument,
    RegleTypeExtension,
    StatutDocument,
    StatutOcrJob,
    TypeDocument,
    VersionDocument,
    VisibiliteDocument,
)
from app.models.moderation import (
    DecisionModeration,
    Notification,
    PerimetreModerateur,
    TypePerimetre,
    Validation,
)
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur

__all__ = [
    "Base",
    "Axe",
    "Departement",
    "Filiere",
    "Module",
    "Promotion",
    "JournalActivite",
    "DecisionModeration",
    "Notification",
    "PerimetreModerateur",
    "TypePerimetre",
    "Validation",
    "RoleUtilisateur",
    "StatutCompte",
    "Utilisateur",
    "BadgeSource",
    "Document",
    "Extension",
    "OcrJob",
    "OrigineDocument",
    "RegleTypeExtension",
    "StatutDocument",
    "StatutOcrJob",
    "TypeDocument",
    "VersionDocument",
    "VisibiliteDocument",
]
