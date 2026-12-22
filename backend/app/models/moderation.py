"""Tables `perimetre_moderateur` (contrat section 5.3), `validation` (5.7) et
`notification` / `requete_moderateur` / `avertissement` / `annonce` (5.8) — Jalons 3-4.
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


# ===================================================================== Jalon 4 (5.8)
class CibleRequete(str, enum.Enum):
    """Cible d'une requête modérateur (contrat section 5.8)."""

    DOCUMENT = "DOCUMENT"
    COMPTE = "COMPTE"


class StatutRequete(str, enum.Enum):
    """Cycle de vie d'une requête modérateur."""

    EN_ATTENTE = "EN_ATTENTE"
    ACCEPTEE = "ACCEPTEE"
    REJETEE = "REJETEE"


class NatureAvertissement(str, enum.Enum):
    AVERTISSEMENT = "AVERTISSEMENT"
    SUSPENSION = "SUSPENSION"


class CibleAnnonce(str, enum.Enum):
    CLASSE = "CLASSE"
    PROMOTION = "PROMOTION"
    AXE = "AXE"
    FILIERE = "FILIERE"
    DEPARTEMENT = "DEPARTEMENT"


class RequeteModerateur(Base):
    """Table `requete_moderateur` (contrat section 5.8) : suggestion d'un modérateur
    à l'administration (suppression de DOCUMENT = archivage logique, ou suspension
    de COMPTE). Traitée par POST /api/admin/requetes/{id}/traiter (409 DEJA_TRAITEE
    si déjà traitée). Index (statut, date_creation) pour la file admin."""

    __tablename__ = "requete_moderateur"
    __table_args__ = (
        Index("ix_requete_moderateur_statut_date_creation", "statut", "date_creation"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    id_requerant: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    cible: Mapped[CibleRequete] = mapped_column(
        SAEnum(CibleRequete, name="cible_requete", native_enum=True), nullable=False
    )
    # id du document ou de l'utilisateur visé (selon cible)
    id_cible: Mapped[int] = mapped_column(Integer, nullable=False)
    motif: Mapped[str] = mapped_column(Text, nullable=False)
    statut: Mapped[StatutRequete] = mapped_column(
        SAEnum(StatutRequete, name="statut_requete", native_enum=True),
        nullable=False,
        default=StatutRequete.EN_ATTENTE,
        server_default=text("'EN_ATTENTE'"),
    )
    id_admin_traitant: Mapped[int | None] = mapped_column(
        ForeignKey("utilisateur.id"), nullable=True
    )
    commentaire_admin: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    date_traitement: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    requerant = relationship("Utilisateur", foreign_keys=[id_requerant])
    admin_traitant = relationship("Utilisateur", foreign_keys=[id_admin_traitant])


class Avertissement(Base):
    """Table `avertissement` (contrat section 5.8) : avertissement ou suspension
    d'un utilisateur (récidive). SUSPENSION passe aussi statut_compte=SUSPENDU
    (route POST /api/moderation/avertissements)."""

    __tablename__ = "avertissement"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_cible: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    id_emetteur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    nature: Mapped[NatureAvertissement] = mapped_column(
        SAEnum(NatureAvertissement, name="nature_avertissement", native_enum=True), nullable=False
    )
    motif: Mapped[str] = mapped_column(Text, nullable=False)
    id_document: Mapped[int | None] = mapped_column(ForeignKey("document.id"), nullable=True)
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    cible = relationship("Utilisateur", foreign_keys=[id_cible])
    emetteur = relationship("Utilisateur", foreign_keys=[id_emetteur])
    document = relationship("Document")  # noqa: F821


class Annonce(Base):
    """Table `annonce` (contrat section 5.8) : diffusion ciblée CLASSE / PROMOTION /
    AXE / FILIERE / DEPARTEMENT. `id_promotion` requis APPLICATIVEMENT si
    cible=CLASSE (une classe = un module enseigné à une promotion) ; le ciblage
    AXE/FILIERE se résout via promotion.niveau et filiere.id_departement — aucune
    colonne nouvelle sur utilisateur. `nombre_destinataires` rempli à la publication."""

    __tablename__ = "annonce"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_auteur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    titre: Mapped[str] = mapped_column(String(200), nullable=False)
    contenu: Mapped[str] = mapped_column(Text, nullable=False)
    cible: Mapped[CibleAnnonce] = mapped_column(
        SAEnum(CibleAnnonce, name="cible_annonce", native_enum=True), nullable=False
    )
    id_cible: Mapped[int] = mapped_column(Integer, nullable=False)
    id_promotion: Mapped[int | None] = mapped_column(ForeignKey("promotion.id"), nullable=True)
    nombre_destinataires: Mapped[int] = mapped_column(Integer, nullable=False)
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    auteur = relationship("Utilisateur", foreign_keys=[id_auteur])
    promotion_ref = relationship("Promotion")  # noqa: F821
