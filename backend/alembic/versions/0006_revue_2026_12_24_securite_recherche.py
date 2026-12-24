"""Revue technique 2026-12-24 (lots A-F) : rôle d'origine, rotation refresh,
statut EN_ATTENTE_VALIDATION, index de recherche sans accents + code module.

Contenu :
1. M4 (arbitre 2026-12-24) : `utilisateur.role_avant_nomination` (VARCHAR(20) NULL) —
   mémorisé à la nomination, RESTAURÉ à la révocation (route E) au lieu de la règle
   littérale « remet en ETUDIANT ».
2. M5e : `utilisateur.refresh_jti_courant` (VARCHAR(32) NULL) — rotation du refresh
   token : réutilisation d'un refresh consommé = 401 TOKEN_INVALIDE.
3. C4 (arbitre 2026-12-24, « les deux ») : valeur d'enum `EN_ATTENTE_VALIDATION` sur
   statut_compte — un compte ENSEIGNANT reste en validation manuelle de l'administration
   après la vérification de son e-mail institutionnel.
4. M8 : reconstruction de `document.search_vector` SANS accents (normalisation NFKD
   en Python — l'extension `unaccent` n'existe pas dans l'installation portable) et
   avec le code du module rattaché (recherche par code module, ex. « GL-BDA »).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-24

Règles de style héritées de 0003/0004/0005 : opérations explicites, downgrade complet
et symétrique, aucun sql ad hoc non commenté.
"""
import unicodedata

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def sans_accents(texte: str) -> str:
    """NFKD -> retrait des signes diacritiques combinants (é->e, ç->c, à->a)."""
    decomp = unicodedata.normalize("NFKD", texte)
    return "".join(car for car in decomp if not unicodedata.combining(car))


def upgrade() -> None:
    # 1) M4 : rôle d'origine du modérateur
    op.add_column(
        "utilisateur",
        sa.Column("role_avant_nomination", sa.String(20), nullable=True),
    )

    # 2) M5e : jti du refresh token courant (rotation)
    op.add_column(
        "utilisateur",
        sa.Column("refresh_jti_courant", sa.String(32), nullable=True),
    )

    # 3) C4 : statut intermédiaire « vérifié mais en attente de validation admin ».
    #    PG 16 accepte ADD VALUE dans une transaction tant que la valeur n'est pas
    #    utilisée dans la même transaction (aucun INSERT ci-dessous).
    op.execute("ALTER TYPE statut_compte ADD VALUE IF NOT EXISTS 'EN_ATTENTE_VALIDATION'")

    # 4) M8 : reconstruction de l'index plein texte — texte SANS accents + code module.
    #    Même forme que l'écriture applicative (documents._ecrire_search_vector) :
    #    titre || description || code du module rattaché, normalisés NFKD en Python.
    connexion = op.get_bind()
    lignes = connexion.execute(
        sa.text(
            "SELECT d.id, d.titre, d.description, m.code AS code_module "
            "FROM document d LEFT JOIN module m ON m.id = d.id_module"
        )
    ).fetchall()
    for ligne in lignes:
        morceaux = [ligne.titre or "", ligne.description or "", ligne.code_module or ""]
        texte = sans_accents(" ".join(m for m in morceaux if m))
        connexion.execute(
            sa.text(
                "UPDATE document SET search_vector = to_tsvector('french', :texte) WHERE id = :id"
            ),
            {"texte": texte, "id": ligne.id},
        )


def downgrade() -> None:
    # Le rebuild du search_vector n'est pas réversible ligne à ligne (l'état
    # pré-0006 incluait les accents) : les écritures applicatives suivantes
    # réindexent naturellement ; on force une réindexation minimale par doc.
    connexion = op.get_bind()
    connexion.execute(
        sa.text(
            "UPDATE document SET search_vector = to_tsvector('french', "
            "coalesce(titre, '') || ' ' || coalesce(description, ''))"
        )
    )
    op.drop_column("utilisateur", "refresh_jti_courant")
    op.drop_column("utilisateur", "role_avant_nomination")
    # NB : PostgreSQL ne sait pas retirer une valeur d'enum ; la valeur
    # EN_ATTENTE_VALIDATION reste inutilisée dans le schéma dégradé (aucune
    # écriture applicative 0005 ne l'émet — les routes C4 sont retirées).
