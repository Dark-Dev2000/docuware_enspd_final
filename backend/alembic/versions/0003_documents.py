"""Jalon 2 : documents, versions, OCR + referentiels de depot (contrat section 5) + seeds.

Tables :
- type_document / extension / regle_type_extension (couple autorise type <-> extension) ;
- document : id_version_courante SANS FK a la creation (cle etrangere CIRCULAIRE avec
  version_document.id_document) -> la FK "fk_document_version_courante" est posee APRES
  la creation de version_document via op.create_foreign_key (et droppee en miroir) ;
- version_document (+ extension de contrat validee par l'architecte : nom_original) ;
- ocr_job : table technique du worker OCR (hors contrat 5, autorisee par l'architecte).

Seeds : 6 types de documents, 8 extensions, 18 regles type<->extension,
jeu realiste de modules ENSPD (troncs communs TCO/SCO + un axe-filiere du seed 0002).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# ------------------------------------------------------------------ seeds de reference
TYPES_DOCUMENTS = [
    ("COURS", "Cours"),
    ("TD", "Travaux Dirigés"),
    ("TP", "Travaux Pratiques"),
    ("ANCIEN_SUJET", "Ancien sujet d'examen"),
    ("RAPPORT", "Rapport"),
    ("AUTRE", "Autre document"),
]

EXTENSIONS = [
    ("pdf", "application/pdf"),
    ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ("jpg", "image/jpeg"),
    ("jpeg", "image/jpeg"),
    ("png", "image/png"),
    ("txt", "text/plain"),
    ("md", "text/markdown"),
]

# Couple autorise type <-> extension (contrat + consignes Jalon 2)
REGLES = {
    "COURS": ["pdf", "docx", "pptx"],
    "TD": ["pdf", "docx"],
    "TP": ["pdf", "docx"],
    "ANCIEN_SUJET": ["pdf"],
    "RAPPORT": ["pdf", "docx"],
    # AUTRE : toutes les extensions
}

# Jeu realiste de modules ENSPD : 2 par tronc commun, 2 par axe du seed 0002.
MODULES_TRONCS_COMMUNS = {
    "TCO": [("TCO-MATH", "Mathématiques appliquées"), ("TCO-ANAC", "Analyse et conception")],
    "SCO": [("SCO-MECA", "Mécanique des solides"), ("SCO-THER", "Thermodynamique appliquée")],
}
MODULES_AXES = {
    "GI": [("GI-ALGO", "Algorithmique et structures de données"), ("GI-POO", "Programmation orientée objet")],
    "GL": [("GL-UML", "UML et génie logiciel"), ("GL-BDA", "Bases de données avancées")],
    "RT": [("RT-TCP", "Réseaux TCP/IP"), ("RT-ASR", "Administration systèmes et réseaux")],
    "SSI": [("SSI-CRY", "Cryptographie appliquée"), ("SSI-RES", "Sécurité des réseaux")],
    "MSI": [("MSI-GOV", "Gouvernance des systèmes d'information"), ("MSI-SIE", "Systèmes d'information d'entreprise")],
    "IEE": [("IEE-ELE", "Électronique analogique"), ("IEE-ETQ", "Électrotechnique")],
    "ISA": [("ISA-AUT", "Automatique industrielle"), ("ISA-ROB", "Robotique et commande")],
    "QN": [("QN-QUA", "Qualité et normes industrielles"), ("QN-AUD", "Audit qualité")],
    "HI": [("HI-HST", "Hygiène et sécurité au travail"), ("HI-GRI", "Gestion des risques industriels")],
    "SI": [("SI-INC", "Sécurité incendie"), ("SI-SSE", "Santé et sécurité en entreprise")],
    "EI": [("EI-ENV", "Environnement industriel"), ("EI-EIA", "Études d'impact environnemental")],
    "CI": [("CI-SEP", "Procédés de séparation"), ("CI-REA", "Génie des réacteurs")],
    "BI": [("BI-BIO", "Bioprocédés"), ("BI-BCH", "Biochimie industrielle")],
    "GPh": [("GPh-PCI", "Physico-chimie des procédés"), ("GPh-TTM", "Transferts thermiques et de matière")],
    "BCI": [("BCI-BA", "Béton armé"), ("BCI-GEO", "Géotechnique")],
    "TPO": [("TPO-TPR", "Travaux publics et routes"), ("TPO-HYD", "Hydraulique et ouvrages")],
    "CMP": [("CMP-CME", "Conception mécanique"), ("CMP-USI", "Fabrication mécanique et usinage")],
    "CMT": [("CMT-MAI", "Maintenance industrielle"), ("CMT-TRB", "Tribologie et lubrification")],
    "ISM": [("GAM-ISM-1", "Ingénierie des systèmes motorisés"), ("GAM-ISM-2", "Véhicules et motorisation")],
    "IA": [("GAM-IA-1", "Automobile et électronique embarquée"), ("GAM-IA-2", "Mécatronique automobile")],
    "IO-CP": [("GMP-IO1", "Installations offshore"), ("GMP-IO2", "Opérations portuaires")],
    "EN": [("GMP-EN1", "Énergie navale"), ("GMP-EN2", "Navires et structures marines")],
    "IPME": [("GE-IPM", "Installations et production d'énergie"), ("GE-MTH", "Machines thermiques")],
    "GFC": [("GE-GFC", "Gestion et finances de l'énergie"), ("GE-FCL", "Froid et climatisation")],
    "CIM": [("GP-CIM", "Céramiques industriels"), ("GP-MCO", "Matériaux composites")],
    "TB": [("GP-TBM", "Techniques biomédicales"), ("GP-IBM", "Instrumentation biomédicale")],
}

# Enums partages (document.statut et version_document.statut utilisent le MEME type PG)
ENUM_STATUT_DOCUMENT = sa.Enum(
    "TRAITEMENT_OCR", "EN_ATTENTE", "VALIDE", "REJETE", "ARCHIVE", name="statut_document"
)
ENUM_VISIBILITE = sa.Enum("PUBLIC", "FILIERE", "PROMOTION", "DEPARTEMENT", "RESTREINT", name="visibilite_document")
ENUM_ORIGINE = sa.Enum("IMPORT", "CREATION", "SCAN", name="origine_document")
ENUM_BADGE = sa.Enum("ETUDIANT", "ENSEIGNANT", "MODERATEUR", "ADMIN", name="badge_source_document")
ENUM_STATUT_JOB = sa.Enum("EN_COURS", "TERMINE", "ECHEC", name="statut_ocr_job")


def upgrade() -> None:
    # --- 1) referentiels de depot ---
    op.create_table(
        "type_document",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("libelle", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_type_document")),
        sa.UniqueConstraint("code", name=op.f("uq_type_document_code")),
    )
    op.create_table(
        "extension",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("extension", sa.String(length=10), nullable=False),
        sa.Column("mime", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_extension")),
        sa.UniqueConstraint("extension", name=op.f("uq_extension_extension")),
    )
    op.create_table(
        "regle_type_extension",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_type", sa.Integer(), nullable=False),
        sa.Column("id_extension", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["id_type"], ["type_document.id"], name=op.f("fk_regle_type_extension_id_type_type_document")),
        sa.ForeignKeyConstraint(["id_extension"], ["extension.id"], name=op.f("fk_regle_type_extension_id_extension_extension")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_regle_type_extension")),
        sa.UniqueConstraint("id_type", "id_extension", name="uq_regle_type_extension_couple"),
    )

    # --- 2) document : id_version_courante nullable SANS contrainte FK (circularite) ---
    op.create_table(
        "document",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("titre", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("statut", ENUM_STATUT_DOCUMENT, nullable=False),
        sa.Column("visibilite", ENUM_VISIBILITE, nullable=False),
        sa.Column("origine", ENUM_ORIGINE, nullable=False),
        sa.Column("badge_source", ENUM_BADGE, nullable=False),
        sa.Column("annee_academique", sa.String(length=9), nullable=False),
        sa.Column("id_type", sa.Integer(), nullable=False),
        sa.Column("id_promotion", sa.Integer(), nullable=False),
        sa.Column("id_axe", sa.Integer(), nullable=True),
        sa.Column("id_module", sa.Integer(), nullable=False),
        sa.Column("id_auteur", sa.Integer(), nullable=False),
        sa.Column("id_version_courante", sa.Integer(), nullable=True),  # FK posee plus bas (etape 4)
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
        sa.Column("nombre_rejets", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("date_creation", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["id_type"], ["type_document.id"], name=op.f("fk_document_id_type_type_document")),
        sa.ForeignKeyConstraint(["id_promotion"], ["promotion.id"], name=op.f("fk_document_id_promotion_promotion")),
        sa.ForeignKeyConstraint(["id_axe"], ["axe.id"], name=op.f("fk_document_id_axe_axe")),
        sa.ForeignKeyConstraint(["id_module"], ["module.id"], name=op.f("fk_document_id_module_module")),
        sa.ForeignKeyConstraint(["id_auteur"], ["utilisateur.id"], name=op.f("fk_document_id_auteur_utilisateur")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document")),
    )
    op.create_index(
        "ix_document_search_vector", "document", ["search_vector"], unique=False,
        postgresql_using="gin",  # recherche plein texte francaise (contrat section 5)
    )

    # --- 3) version_document : FK vers document (branche "normale" du cycle) ---
    op.create_table(
        "version_document",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_document", sa.Integer(), nullable=False),
        sa.Column("numero_version", sa.Integer(), nullable=False),
        sa.Column("chemin_fichier", sa.String(length=500), nullable=False),
        sa.Column("hash_sha256", sa.CHAR(64), nullable=False),
        sa.Column("taille_octets", sa.Integer(), nullable=False),
        sa.Column("texte_ocr", sa.Text(), nullable=True),
        sa.Column("commentaire", sa.Text(), nullable=True),
        sa.Column("statut", ENUM_STATUT_DOCUMENT, nullable=False),
        sa.Column("id_auteur", sa.Integer(), nullable=False),
        sa.Column("date_depot", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("nom_original", sa.String(length=255), nullable=True),  # extension contrat validee architecte
        sa.ForeignKeyConstraint(["id_document"], ["document.id"], name=op.f("fk_version_document_id_document_document"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["id_auteur"], ["utilisateur.id"], name=op.f("fk_version_document_id_auteur_utilisateur")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_version_document")),
        sa.UniqueConstraint("id_document", "numero_version", name="uq_version_document_numero"),
    )

    # --- 4) FK CIRCULAIRE : document.id_version_courante -> version_document.id ---
    op.create_foreign_key(
        "fk_document_version_courante",
        "document",
        "version_document",
        ["id_version_courante"],
        ["id"],
        ondelete="SET NULL",
    )

    # --- 5) ocr_job : table technique du worker OCR ---
    op.create_table(
        "ocr_job",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_document", sa.Integer(), nullable=False),
        sa.Column("id_version", sa.Integer(), nullable=False),
        sa.Column("statut", ENUM_STATUT_JOB, nullable=False),
        sa.Column("progression", sa.Integer(), nullable=False),
        sa.Column("message_erreur", sa.Text(), nullable=True),
        sa.Column("date_creation", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("date_debut", sa.DateTime(timezone=True), nullable=True),
        sa.Column("date_fin", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["id_document"], ["document.id"], name=op.f("fk_ocr_job_id_document_document"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["id_version"], ["version_document.id"], name=op.f("fk_ocr_job_id_version_version_document"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ocr_job")),
    )

    # --- 6) seeds : types, extensions, regles, modules ---
    op.bulk_insert(
        sa.table(
            "type_document",
            sa.column("code", sa.String(20)),
            sa.column("libelle", sa.String(100)),
        ),
        [{"code": code, "libelle": libelle} for code, libelle in TYPES_DOCUMENTS],
    )
    op.bulk_insert(
        sa.table(
            "extension",
            sa.column("extension", sa.String(10)),
            sa.column("mime", sa.String(100)),
        ),
        [{"extension": ext, "mime": mime} for ext, mime in EXTENSIONS],
    )
    toutes_extensions = [ext for ext, _ in EXTENSIONS]
    for code_type, extensions in REGLES.items():
        for ext in extensions:
            op.execute(
                sa.text(
                    "INSERT INTO regle_type_extension (id_type, id_extension) "
                    "SELECT t.id, e.id FROM type_document t, extension e "
                    "WHERE t.code = :code_type AND e.extension = :ext"
                ).bindparams(code_type=code_type, ext=ext)
            )
    for ext in toutes_extensions:
        op.execute(
            sa.text(
                "INSERT INTO regle_type_extension (id_type, id_extension) "
                "SELECT t.id, e.id FROM type_document t, extension e "
                "WHERE t.code = 'AUTRE' AND e.extension = :ext"
            ).bindparams(ext=ext)
        )

    # Modules des troncs communs (rattaches a la filiere TCO / SCO)
    for code_filiere, modules in MODULES_TRONCS_COMMUNS.items():
        for code, nom in modules:
            op.execute(
                sa.text(
                    "INSERT INTO module (code, nom, id_filiere) "
                    "SELECT :code, :nom, f.id FROM filiere f WHERE f.code = :code_filiere"
                ).bindparams(code=code, nom=nom, code_filiere=code_filiere)
            )
    # Modules des axes (rattaches a l'axe du seed 0002)
    for code_axe, modules in MODULES_AXES.items():
        for code, nom in modules:
            op.execute(
                sa.text(
                    "INSERT INTO module (code, nom, id_axe) "
                    "SELECT :code, :nom, a.id FROM axe a WHERE a.code = :code_axe"
                ).bindparams(code=code, nom=nom, code_axe=code_axe)
            )


def downgrade() -> None:
    # Miroir exact de upgrade : ocr_job, FK circulaire, version_document, document,
    # referentiels, puis seeds modules (table module du schema 0001).
    op.drop_table("ocr_job")
    op.drop_constraint("fk_document_version_courante", "document", type_="foreignkey")
    op.drop_table("version_document")
    op.drop_table("document")
    op.drop_table("regle_type_extension")
    op.drop_table("extension")
    op.drop_table("type_document")
    op.execute("DELETE FROM module WHERE code LIKE 'TCO-%' OR code LIKE 'SCO-%' OR code IN ("
               + ", ".join(f"'{c}'" for mods in MODULES_AXES.values() for c, _ in mods) + ")")
    liaison = op.get_bind()
    ENUM_STATUT_JOB.drop(liaison, checkfirst=True)
    ENUM_BADGE.drop(liaison, checkfirst=True)
    ENUM_ORIGINE.drop(liaison, checkfirst=True)
    ENUM_VISIBILITE.drop(liaison, checkfirst=True)
    ENUM_STATUT_DOCUMENT.drop(liaison, checkfirst=True)
