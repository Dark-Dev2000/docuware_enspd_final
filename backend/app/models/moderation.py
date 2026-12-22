"""Tables `perimetre_moderateur` (contrat section 5.3), `validation` (5.7) et
`notification` (5.8) — Jalon 3.
"""
import enum
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy import Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class TypePerimetre(str, enum.Enum):
    TRONC_COMMUN = "TRONC_COMMUN"
    DEPARTEMENT = "DEPARTEMENT"
    FILIERE = "FILIERE"
    AXE = "AXE"


class PerimetreModerateur(Base):
    __tablename__ = "perimetre_moderateur"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_utilisateur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    type_perimetre: Mapped[TypePerimetre] = mapped_column(
        SAEnum(TypePerimetre, name="type_perimetre", native_enum=True), nullable=False
    )
    # Cible generique selon type_perimetre (id du tronc commun / departement / filiere / axe)
    id_cible: Mapped[int] = mapped_column(Integer, nullable=False)
    id_axe: Mapped[int | None] = mapped_column(ForeignKey("axe.id"), nullable=True)
    niveau: Mapped[int | None] = mapped_column(Integer, nullable=True)
    date_designation: Mapped[date] = mapped_column(
        Date, nullable=False, server_default=func.current_date()
    )
    date_fin_mandat: Mapped[date | None] = mapped_column(Date, nullable=True)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"), default=True)

    utilisateur = relationship("Utilisateur", back_populates="perimetres_moderateur")


class DecisionModeration(str, enum.Enum):
    """Décisions possibles sur une version EN_ATTENTE (contrat section 5.7)."""

    VALIDE = "VALIDE"
    REJETE = "REJETE"


class Validation(Base):
    """Table `validation` (contrat section 5.7) : décision posée par un modérateur
    sur une version EN_ATTENTE. Le motif est rendu OBLIGATOIRE APPLICATIVEMENT si
    decision=REJETE (schemas + routes, testé) — colonne nullable en base pour le
    motif facultatif d'une VALIDATION."""

    __tablename__ = "validation"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_version: Mapped[int] = mapped_column(
        ForeignKey("version_document.id", ondelete="CASCADE"), nullable=False
    )
    id_moderateur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    decision: Mapped[DecisionModeration] = mapped_column(
        SAEnum(DecisionModeration, name="decision_moderation", native_enum=True), nullable=False
    )
    motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_decision: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    version = relationship("VersionDocument")  # noqa: F821
    moderateur = relationship("Utilisateur", foreign_keys=[id_moderateur])


class Notification(Base):
    """Table `notification` (contrat section 5.8) : boîte de réception des utilisateurs.

    Champs précisés par l'architecte (le contrat ne les détaille pas) :
    - `type` en String(50) EXTENSIBLE — au Jalon 3 uniquement DECISION_MODERATION et
      ALERTE_REJETS ; String et PAS enum natif pour éviter toute migration d'enum au Jalon 4 ;
    - index composite (id_destinataire, lue) pour le compteur de non-lues.
    """

    __tablename__ = "notification"
    __table_args__ = (Index("ix_notification_destinataire_lue", "id_destinataire", "lue"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    id_destinataire: Mapped[int] = mapped_column(
        ForeignKey("utilisateur.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    titre: Mapped[str] = mapped_column(String(200), nullable=False)
    contenu: Mapped[str | None] = mapped_column(Text, nullable=True)
    id_document: Mapped[int | None] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), nullable=True
    )
    lue: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"), default=False
    )
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    destinataire = relationship("Utilisateur", foreign_keys=[id_destinataire])
    document = relationship("Document")  # noqa: F821
