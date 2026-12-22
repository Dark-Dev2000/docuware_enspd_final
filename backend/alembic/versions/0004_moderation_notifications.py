"""Jalon 3 « Modération, Versions & Recherche » : tables validation et notification
(contrat sections 5.7 et 5.8).

Tables :
- `validation` : chaque décision VALIDE / REJETE posee par un modérateur sur une version
  EN_ATTENTE (enum natif `decision_moderation`). Le motif est rendu OBLIGATOIRE
  APPLICATIVEMENT si decision=REJETE (schemas + routes, testé) — la colonne reste nullable
  en base pour permettre le motif facultatif d'une VALIDATION.
- `notification` : messages destinés aux utilisateurs. Précision d'architecte pour les
  champs (le contrat ne les détaille pas) : `type` en String(50) EXTENSIBLE (au Jalon 3
  uniquement DECISION_MODERATION et ALERTE_REJETS ; String et pas enum natif pour éviter
  toute migration d'enum au Jalon 4), index composite (id_destinataire, lue) pour le
  compteur de non-lues.

AUCUNE modification de `document` ni `version_document` : les colonnes nécessaires existent
déjà depuis 0003 (nombre_rejets, id_version_courante, search_vector, statut).

PAS de seed de modérateur dans la migration : les comptes MODERATEUR sont créés par les
fixtures pytest et par le script `app.scripts.promouvoir_moderateur` (hors contrat d'API).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# énumération native des décisions de modération (contrat section 5.7)
ENUM_DECISION = sa.Enum("VALIDE", "REJETE", name="decision_moderation")


def upgrade() -> None:
    # --- 1) validation : décisions de modération (5.7) ---
    op.create_table(
        "validation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_version", sa.Integer(), nullable=False),
        sa.Column("id_moderateur", sa.Integer(), nullable=False),
        sa.Column("decision", ENUM_DECISION, nullable=False),
        sa.Column("motif", sa.Text(), nullable=True),
        sa.Column("date_decision", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["id_version"],
            ["version_document.id"],
            name=op.f("fk_validation_id_version_version_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["id_moderateur"],
            ["utilisateur.id"],
            name=op.f("fk_validation_id_moderateur_utilisateur"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_validation")),
    )
    op.create_index(op.f("ix_validation_id_version"), "validation", ["id_version"], unique=False)
    op.create_index(op.f("ix_validation_id_moderateur"), "validation", ["id_moderateur"], unique=False)

    # --- 2) notification : boîte de réception des utilisateurs (5.8) ---
    op.create_table(
        "notification",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_destinataire", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=50), nullable=False),
        sa.Column("titre", sa.String(length=200), nullable=False),
        sa.Column("contenu", sa.Text(), nullable=True),
        sa.Column("id_document", sa.Integer(), nullable=True),
        sa.Column("lue", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("date_creation", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["id_destinataire"],
            ["utilisateur.id"],
            name=op.f("fk_notification_id_destinataire_utilisateur"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["id_document"],
            ["document.id"],
            name=op.f("fk_notification_id_document_document"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification")),
    )
    # compteur de non-lues : index composite (id_destinataire, lue) — précision d'architecte
    op.create_index(
        "ix_notification_destinataire_lue", "notification", ["id_destinataire", "lue"], unique=False
    )
    op.create_index(op.f("ix_notification_id_document"), "notification", ["id_document"], unique=False)


def downgrade() -> None:
    # Miroir exact de upgrade : index puis tables, enfin l'enum natif.
    op.drop_index(op.f("ix_notification_id_document"), table_name="notification")
    op.drop_index("ix_notification_destinataire_lue", table_name="notification")
    op.drop_table("notification")
    op.drop_index(op.f("ix_validation_id_moderateur"), table_name="validation")
    op.drop_index(op.f("ix_validation_id_version"), table_name="validation")
    op.drop_table("validation")
    ENUM_DECISION.drop(op.get_bind(), checkfirst=True)
