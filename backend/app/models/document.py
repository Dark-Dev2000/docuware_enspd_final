"""Entites Document / Version / OCR du contrat section 5.4-5.6 (+ tables techniques Jalon 2).

- `type_document`, `extension`, `regle_type_extension` : controle autorise type <-> extension.
- `document` / `version_document` : cle etrangere CIRCULAIRE entre document.id_version_courante
  et version_document.id_document -> ForeignKey(use_alter=True) + relationship(post_update=True).
- `ocr_job` : table technique de travail du worker OCR (autorisee par l'architecte, hors contrat 5).
"""
import enum
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class StatutDocument(str, enum.Enum):
    TRAITEMENT_OCR = "TRAITEMENT_OCR"
    EN_ATTENTE = "EN_ATTENTE"
    VALIDE = "VALIDE"
    REJETE = "REJETE"
    ARCHIVE = "ARCHIVE"


class VisibiliteDocument(str, enum.Enum):
    PUBLIC = "PUBLIC"
    FILIERE = "FILIERE"
    PROMOTION = "PROMOTION"
    DEPARTEMENT = "DEPARTEMENT"
    RESTREINT = "RESTREINT"


class OrigineDocument(str, enum.Enum):
    IMPORT = "IMPORT"
    CREATION = "CREATION"
    SCAN = "SCAN"


class BadgeSource(str, enum.Enum):
    ETUDIANT = "ETUDIANT"
    ENSEIGNANT = "ENSEIGNANT"
    MODERATEUR = "MODERATEUR"
    ADMIN = "ADMIN"


class StatutOcrJob(str, enum.Enum):
    EN_COURS = "EN_COURS"
    TERMINE = "TERMINE"
    ECHEC = "ECHEC"


class TypeDocument(Base):
    __tablename__ = "type_document"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)  # COURS, TD, TP...
    libelle: Mapped[str] = mapped_column(String(100), nullable=False)


class Extension(Base):
    __tablename__ = "extension"

    id: Mapped[int] = mapped_column(primary_key=True)
    extension: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)  # pdf, docx...
    mime: Mapped[str] = mapped_column(String(100), nullable=False)


class RegleTypeExtension(Base):
    __tablename__ = "regle_type_extension"
    __table_args__ = (UniqueConstraint("id_type", "id_extension", name="uq_regle_type_extension_couple"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    id_type: Mapped[int] = mapped_column(ForeignKey("type_document.id"), nullable=False)
    id_extension: Mapped[int] = mapped_column(ForeignKey("extension.id"), nullable=False)


class Document(Base):
    __tablename__ = "document"

    id: Mapped[int] = mapped_column(primary_key=True)
    titre: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    statut: Mapped[StatutDocument] = mapped_column(
        SAEnum(StatutDocument, name="statut_document", native_enum=True), nullable=False
    )
    visibilite: Mapped[VisibiliteDocument] = mapped_column(
        SAEnum(VisibiliteDocument, name="visibilite_document", native_enum=True), nullable=False
    )
    origine: Mapped[OrigineDocument] = mapped_column(
        SAEnum(OrigineDocument, name="origine_document", native_enum=True), nullable=False
    )
    badge_source: Mapped[BadgeSource] = mapped_column(
        SAEnum(BadgeSource, name="badge_source_document", native_enum=True), nullable=False
    )
    annee_academique: Mapped[str] = mapped_column(String(9), nullable=False)  # ex. 2025-2026
    id_type: Mapped[int] = mapped_column(ForeignKey("type_document.id"), nullable=False)
    id_promotion: Mapped[int] = mapped_column(ForeignKey("promotion.id"), nullable=False)
    id_axe: Mapped[int | None] = mapped_column(ForeignKey("axe.id"), nullable=True)
    id_module: Mapped[int] = mapped_column(ForeignKey("module.id"), nullable=False)
    id_auteur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    # FK CIRCULAIRE vers version_document : posee APRES coup (use_alter, cf. migration 0003)
    id_version_courante: Mapped[int | None] = mapped_column(
        ForeignKey(
            "version_document.id",
            use_alter=True,
            name="fk_document_version_courante",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    search_vector = mapped_column(TSVECTOR, nullable=True)  # to_tsvector('french', ...) par le worker
    nombre_rejets: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    type_doc: Mapped["TypeDocument"] = relationship()
    module_ref: Mapped["Module"] = relationship("Module")  # noqa: F821
    promotion_ref: Mapped["Promotion"] = relationship("Promotion")  # noqa: F821
    axe_ref: Mapped["Axe | None"] = relationship("Axe")  # noqa: F821
    auteur: Mapped["Utilisateur"] = relationship("Utilisateur", foreign_keys=[id_auteur])  # noqa: F821
    versions: Mapped[list["VersionDocument"]] = relationship(
        back_populates="document",
        foreign_keys="VersionDocument.id_document",
        cascade="all, delete-orphan",
        order_by="VersionDocument.numero_version",
    )
    version_courante: Mapped["VersionDocument | None"] = relationship(
        "VersionDocument",
        foreign_keys=[id_version_courante],
        post_update=True,  # resout le cycle d'insertion document <-> version
    )
    jobs_ocr: Mapped[list["OcrJob"]] = relationship(
        back_populates="document", foreign_keys="OcrJob.id_document", cascade="all, delete-orphan"
    )


class VersionDocument(Base):
    __tablename__ = "version_document"
    __table_args__ = (
        UniqueConstraint("id_document", "numero_version", name="uq_version_document_numero"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    id_document: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), nullable=False
    )
    numero_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # chemin RELATIF a STORAGE_PATH (jamais le nom original dans le chemin : fichier UUID)
    chemin_fichier: Mapped[str] = mapped_column(String(500), nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    taille_octets: Mapped[int] = mapped_column(Integer, nullable=False)
    texte_ocr: Mapped[str | None] = mapped_column(Text, nullable=True)
    commentaire: Mapped[str | None] = mapped_column(Text, nullable=True)
    statut: Mapped[StatutDocument] = mapped_column(
        SAEnum(StatutDocument, name="statut_document", native_enum=True), nullable=False
    )
    id_auteur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    date_depot: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # EXTENSION DE CONTRAT VALIDEE PAR L'ARCHITECTE : nom original conserve pour l'affichage
    # et le telechargement (le chemin disque reste un UUID, sans le nom original).
    nom_original: Mapped[str | None] = mapped_column(String(255), nullable=True)

    document: Mapped["Document"] = relationship(
        back_populates="versions", foreign_keys=[id_document]
    )


class OcrJob(Base):
    __tablename__ = "ocr_job"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_document: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), nullable=False
    )
    id_version: Mapped[int] = mapped_column(
        ForeignKey("version_document.id", ondelete="CASCADE"), nullable=False
    )
    statut: Mapped[StatutOcrJob] = mapped_column(
        SAEnum(StatutOcrJob, name="statut_ocr_job", native_enum=True),
        nullable=False,
        default=StatutOcrJob.EN_COURS,
    )
    progression: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message_erreur: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    date_debut: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped["Document"] = relationship(
        back_populates="jobs_ocr", foreign_keys=[id_document]
    )
    version: Mapped["VersionDocument"] = relationship(foreign_keys=[id_version])
