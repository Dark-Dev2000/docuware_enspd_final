"""Seed ENSPD : troncs communs, 10 departements, filieres/axes, quotas, promotions (contrat sections 4.4 et 8).

Donnees de reference (source : enspd-udo.cm + docs/SPECIFICATION_GED_ENSPD.txt) :
- 2 troncs communs (Niv. 1-2, non divises) : TCO, SCO — quota tronc commun = 3.
- 10 departements d'ingenierie, une filiere chacun :
  * GIT et GESI se divisent des la 3e annee (niveau_debut_division = 3) ;
  * QHSEI, GPR, GCI, GM, GAM, GMP, GE, GP se specialisent en 4e/5e annee (= 4).
- Quotas : tronc commun 3 ; filiere unifiee 2 ; par axe 2 (contrat 4.4 / consignes Jalon 1).
- Les noms d'axes non confirmes officiellement sont laisses au code de l'axe (aucune invention).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

QUOTA_TRONC_COMMUN = 3
QUOTA_FILIERE = 2
QUOTA_AXE = 2

# --- Tables legeres pour les inserts de donnees (structure de 0001) ---
departement_t = sa.table(
    "departement",
    sa.column("code", sa.String(10)),
    sa.column("nom", sa.String(150)),
    sa.column("quota_max_moderateurs", sa.Integer),
)
filiere_t = sa.table(
    "filiere",
    sa.column("code", sa.String(10)),
    sa.column("nom", sa.String(150)),
    sa.column("id_departement", sa.Integer),
    sa.column("niveau_debut_division", sa.Integer),
    sa.column("quota_max_moderateurs", sa.Integer),
)
promotion_t = sa.table(
    "promotion",
    sa.column("code", sa.String(30)),
    sa.column("libelle", sa.String(150)),
    sa.column("niveau", sa.Integer),
    sa.column("annee_academique", sa.String(9)),
)

# Troncs communs (Niv. 1-2) — representes comme filieres sans departement
TRONCS_COMMUNS = [
    ("TCO", "Tronc Commun Ingénieur"),
    ("SCO", "Sciences de l'Ingénieur"),
]

# 10 departements officiels ENSPD (enspd-udo.cm/departements)
DEPARTEMENTS = [
    ("GIT", "Génie Informatique et Télécommunications"),
    ("GESI", "Génie Électrique et Systèmes Intelligents"),
    ("QHSEI", "Génie de la Qualité Hygiène, Sécurité et Environnement Industriel"),
    ("GAM", "Génie Automobile et Mécatronique"),
    ("GMP", "Génie Maritime et Portuaire"),
    ("GPR", "Génie des Procédés"),
    ("GE", "Génie Énergétique"),
    ("GM", "Génie Mécanique"),
    ("GP", "Génie Physique"),
    ("GCI", "Génie Civil"),
]

# Niveau de debut de division par filiere (GIT et GESI des la 3e annee, le reste en 4e/5e)
DIVISION_DES = {"GIT": 3, "GESI": 3}

# Axes / specialites (source : spec ENSPD ; nom = code quand l'intitule complet n'est pas confirme)
AXES = {
    "GIT": [
        ("GI", "Génie Informatique", 3),
        ("GL", "Génie Logiciel", 3),
        ("RT", "Réseaux et Télécommunications", 3),
        ("SSI", "Sécurité des Systèmes d'Informations", 4),
        ("MSI", "Management des Systèmes d'Information", 4),
    ],
    "GESI": [
        ("IEE", "GESI / IEE", 3),
        ("ISA", "Robotique Industrielle / ISA", 3),
    ],
    "QHSEI": [("QN", "QN", 4), ("HI", "HI", 4), ("SI", "SI", 4), ("EI", "EI", 4)],
    "GPR": [("CI", "CI", 4), ("BI", "BI", 4), ("GPh", "GPh", 4)],
    "GCI": [("BCI", "BCI", 4), ("TPO", "TPO", 4)],
    "GM": [("CMP", "CMP", 4), ("CMT", "CMT", 4)],
    "GAM": [("ISM", "ISM", 4), ("IA", "IA", 4)],
    "GMP": [("IO-CP", "IO-CP", 4), ("EN", "EN", 4)],
    "GE": [("IPME", "IPME", 4), ("GFC", "GFC", 4)],
    "GP": [("CIM", "CIM", 4), ("TB", "TB", 4)],
}

ANNEE_ACADEMIQUE = "2025-2026"


def upgrade() -> None:
    # 1) Troncs communs (filiere sans departement, quota 3)
    op.bulk_insert(
        filiere_t,
        [
            {
                "code": code,
                "nom": nom,
                "id_departement": None,
                "niveau_debut_division": None,
                "quota_max_moderateurs": QUOTA_TRONC_COMMUN,
            }
            for code, nom in TRONCS_COMMUNS
        ],
    )

    # 2) Departements (quota 2)
    op.bulk_insert(
        departement_t,
        [{"code": code, "nom": nom, "quota_max_moderateurs": QUOTA_FILIERE} for code, nom in DEPARTEMENTS],
    )

    # 3) Filieres rattachees a leur departement (quota 2, division des la 3e ou 4e annee)
    for code, nom in DEPARTEMENTS:
        op.execute(
            sa.text(
                "INSERT INTO filiere (code, nom, id_departement, niveau_debut_division, quota_max_moderateurs) "
                "SELECT :code, :nom, d.id, :division, :quota FROM departement d WHERE d.code = :code"
            ).bindparams(code=code, nom=nom, division=DIVISION_DES.get(code, 4), quota=QUOTA_FILIERE)
        )

    # 4) Axes / specialites (quota 2 par axe)
    for code_filiere, axes in AXES.items():
        for code_axe, nom_axe, division in axes:
            op.execute(
                sa.text(
                    "INSERT INTO axe (code, nom, id_filiere, niveau_debut_division, quota_max_moderateurs) "
                    "SELECT :code_axe, :nom_axe, f.id, :division, :quota FROM filiere f WHERE f.code = :code_filiere"
                ).bindparams(
                    code_axe=code_axe,
                    nom_axe=nom_axe,
                    division=division,
                    quota=QUOTA_AXE,
                    code_filiere=code_filiere,
                )
            )

    # 5) Promotions de l'annee academique en cours (niveaux 1 a 5)
    op.bulk_insert(
        promotion_t,
        [
            {
                "code": f"PROMO-{ANNEE_ACADEMIQUE}-N{niveau}",
                "libelle": f"Promotion {ANNEE_ACADEMIQUE.replace('-', '/')} — Niveau {niveau}",
                "niveau": niveau,
                "annee_academique": ANNEE_ACADEMIQUE,
            }
            for niveau in range(1, 6)
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM promotion")
    op.execute("DELETE FROM axe")
    op.execute("DELETE FROM filiere")
    op.execute("DELETE FROM departement")
