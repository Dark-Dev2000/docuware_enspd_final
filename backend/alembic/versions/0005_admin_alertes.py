"""Jalon 4 « Admin, Alertes & Finitions » : tables requete_moderateur, avertissement
et annonce (contrat section 5.8).

Trois tables NOUVELLES, AUCUNE modification des tables existantes :
- `requete_moderateur` : suggestion d'un modérateur à l'administration (suppression
  de DOCUMENT ou suspension de COMPTE). Enum natifs `cible_requete` (DOCUMENT | COMPTE)
  et `statut_requete` (EN_ATTENTE | ACCEPTEE | REJETEE, défaut EN_ATTENTE). Index
  (statut, date_creation) pour la file admin triée « la plus ancienne d'abord ».
- `avertissement` : avertissement ou suspension posés par un modérateur /
  administrateur. Enum natif `nature_avertissement` (AVERTISSEMENT | SUSPENSION).
- `annonce` : diffusion ciblée (CLASSE | PROMOTION | AXE | FILIERE | DEPARTEMENT).
  Enum natif `cible_annonce`. `id_promotion` requis APPLICATIVEMENT si cible=CLASSE
  (une classe = un module enseigné à une promotion). `nombre_destinataires` est rempli
  à la publication (fan-out de notifications).

Le ciblage AXE / FILIERE se résout via `promotion.niveau` et `filiere.id_departement` /
`niveau_debut_division` (colonnes existantes 0001) : aucune colonne nouvelle sur
`utilisateur` / `document` / `perimetre_moderateur`.

PAS de seed : comptes et contenus créés par les fixtures pytest et l'API.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# énumérations natives du Jalon 4 (contrat section 5.8)
ENUM_CIBLE_REQUETE = sa.Enum("DOCUMENT", "COMPTE", name="cible_requete")
ENUM_STATUT_REQUETE = sa.Enum("EN_ATTENTE", "ACCEPTEE", "REJETEE", name="statut_requete")
ENUM_NATURE = sa.Enum("AVERTISSEMENT", "SUSPENSION", name="nature_avertissement")
ENUM_CIBLE_ANNONCE = sa.Enum(
    "CLASSE", "PROMOTION", "AXE", "FILIERE", "DEPARTEMENT", name="cible_annonce"
)


def upgrade() -> None:
    # --- 1) requete_moderateur : suggestions des modérateurs à l'administration ---
    op.create_table(
        "requete_moderateur",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_requerant", sa.Integer(), nullable=False),
        sa.Column("cible", ENUM_CIBLE_REQUETE, nullable=False),
        sa.Column("id_cible", sa.Integer(), nullable=False),
        sa.Column("motif", sa.Text(), nullable=False),
        sa.Column("statut", ENUM_STATUT_REQUETE, server_default=sa.text("'EN_ATTENTE'"), nullable=False),
        sa.Column("id_admin_traitant", sa.Integer(), nullable=True),
        sa.Column("commentaire_admin", sa.Text(), nullable=True),
        sa.Column("date_creation", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("date_traitement", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["id_requerant"],
            ["utilisateur.id"],
            name=op.f("fk_requete_moderateur_id_requerant_utilisateur"),
        ),
        sa.ForeignKeyConstraint(
            ["id_admin_traitant"],
            ["utilisateur.id"],
            name=op.f("fk_requete_moderateur_id_admin_traitant_utilisateur"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_requete_moderateur")),
    )
    # file admin : la plus ancienne EN_ATTENTE d'abord — index composite (statut, date_creation)
    op.create_index(
        "ix_requete_moderateur_statut_date_creation",
        "requete_moderateur",
        ["statut", "date_creation"],
        unique=False,
    )
    op.create_index(
        op.f("ix_requete_moderateur_id_requerant"), "requete_moderateur", ["id_requerant"], unique=False
    )
    op.create_index(
        op.f("ix_requete_moderateur_id_admin_traitant"),
        "requete_moderateur",
        ["id_admin_traitant"],
        unique=False,
    )

    # --- 2) avertissement : avertissements et suspensions (récidive) ---
    op.create_table(
        "avertissement",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_cible", sa.Integer(), nullable=False),
        sa.Column("id_emetteur", sa.Integer(), nullable=False),
        sa.Column("nature", ENUM_NATURE, nullable=False),
        sa.Column("motif", sa.Text(), nullable=False),
        sa.Column("id_document", sa.Integer(), nullable=True),
        sa.Column("date_creation", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["id_cible"],
            ["utilisateur.id"],
            name=op.f("fk_avertissement_id_cible_utilisateur"),
        ),
        sa.ForeignKeyConstraint(
            ["id_emetteur"],
            ["utilisateur.id"],
            name=op.f("fk_avertissement_id_emetteur_utilisateur"),
        ),
        sa.ForeignKeyConstraint(
            ["id_document"],
            ["document.id"],
            name=op.f("fk_avertissement_id_document_document"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_avertissement")),
    )
    op.create_index(op.f("ix_avertissement_id_cible"), "avertissement", ["id_cible"], unique=False)
    op.create_index(op.f("ix_avertissement_id_emetteur"), "avertissement", ["id_emetteur"], unique=False)
    op.create_index(op.f("ix_avertissement_id_document"), "avertissement", ["id_document"], unique=False)

    # --- 3) annonce : diffusion ciblée avec fan-out de notifications ---
    op.create_table(
        "annonce",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_auteur", sa.Integer(), nullable=False),
        sa.Column("titre", sa.String(length=200), nullable=False),
        sa.Column("contenu", sa.Text(), nullable=False),
        sa.Column("cible", ENUM_CIBLE_ANNONCE, nullable=False),
        sa.Column("id_cible", sa.Integer(), nullable=False),
        sa.Column("id_promotion", sa.Integer(), nullable=True),
        sa.Column("nombre_destinataires", sa.Integer(), nullable=False),
        sa.Column("date_creation", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["id_auteur"],
            ["utilisateur.id"],
            name=op.f("fk_annonce_id_auteur_utilisateur"),
        ),
        sa.ForeignKeyConstraint(
            ["id_promotion"],
            ["promotion.id"],
            name=op.f("fk_annonce_id_promotion_promotion"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annonce")),
    )
    op.create_index(op.f("ix_annonce_id_auteur"), "annonce", ["id_auteur"], unique=False)
    op.create_index(op.f("ix_annonce_id_promotion"), "annonce", ["id_promotion"], unique=False)


def downgrade() -> None:
    # Miroir exact de upgrade : index, puis tables, enfin les énumérations natives.
    op.drop_index(op.f("ix_annonce_id_promotion"), table_name="annonce")
    op.drop_index(op.f("ix_annonce_id_auteur"), table_name="annonce")
    op.drop_table("annonce")
    op.drop_index(op.f("ix_avertissement_id_document"), table_name="avertissement")
    op.drop_index(op.f("ix_avertissement_id_emetteur"), table_name="avertissement")
    op.drop_index(op.f("ix_avertissement_id_cible"), table_name="avertissement")
    op.drop_table("avertissement")
    op.drop_index(op.f("ix_requete_moderateur_id_admin_traitant"), table_name="requete_moderateur")
    op.drop_index(op.f("ix_requete_moderateur_id_requerant"), table_name="requete_moderateur")
    op.drop_index("ix_requete_moderateur_statut_date_creation", table_name="requete_moderateur")
    op.drop_table("requete_moderateur")
    ENUM_CIBLE_ANNONCE.drop(op.get_bind(), checkfirst=True)
    ENUM_NATURE.drop(op.get_bind(), checkfirst=True)
    ENUM_STATUT_REQUETE.drop(op.get_bind(), checkfirst=True)
    ENUM_CIBLE_REQUETE.drop(op.get_bind(), checkfirst=True)
