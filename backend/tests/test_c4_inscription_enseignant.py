"""Lot C (revue 2026-12-24) — C4 : inscription ENSEIGNANT non contrôlée.
Reproduction AVANT correctif. ARBITRAGE du propriétaire : « les deux » protections :
1) domaine e-mail INSTITUTIONNEL obligatoire pour le profil ENSEIGNANT (un matricule
   inventé + Gmail ne doit plus créer de compte enseignant) ;
2) validation MANUELLE de l'administration : après la vérification de son e-mail, le
   compte ENSEIGNANT reste EN_ATTENTE_VALIDATION (403 COMPTE_EN_VALIDATION au login)
   jusqu'à POST /api/admin/utilisateurs/{id}/activer-enseignant.

Les ETUDIANTS ne changent pas : vérification e-mail -> ACTIF direct (contrôle).
Base de test uniquement (ged_enspd_test).
"""
import logging
import re

import pytest

BASE = "/api/auth"
MOT_DE_PASSE = "MotDePasse#2026"


def _jetons(caplog_records) -> list[str]:
    motif = re.compile(r"token=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)")
    return motif.findall("\n".join(r.getMessage() for r in caplog_records))


async def _inscrire_enseignant(client, matricule, email, **champs):
    corps = {
        "matricule": matricule,
        "email": email,
        "nom": "ENSEIGNANT",
        "prenom": "C4",
        "mot_de_passe": MOT_DE_PASSE,
    }
    corps.update(champs)
    return await client.post(f"{BASE}/register", json=corps)


@pytest.mark.asyncio
async def test_c4_matricule_invente_avec_gmail_refuse(client):
    """C4 reproduit : Z + 6 chiffres + Gmail -> ENSEIGNANT actif. Après correctif :
    le domaine NON institutionnel est refusé 422 DOMAINE_NON_INSTITUTIONNEL."""
    r = await _inscrire_enseignant(client, "Z123456", "imposteur.c4@gmail.com")
    assert r.status_code == 422, (
        f"C4 reproduit : un matricule inventé + Gmail crée un compte enseignant "
        f"({r.status_code} {r.text[:120]})."
    )
    assert r.json()["code"] == "DOMAINE_NON_INSTITUTIONNEL"

    # même garde sur les autres domaines génériques
    for domaine in ("yahoo.com", "outlook.com", "proton.me"):
        r = await _inscrire_enseignant(client, "Z123456", f"x.c4@{domaine}")
        assert r.status_code == 422, f"Domaine {domaine} doit être refusé."


@pytest.mark.asyncio
async def test_c4_enseignant_institutionnel_en_attente_de_validation(client, caplog, creer_staff):
    """Matricule enseignant + domaine institutionnel : l'inscription passe, la
    vérification e-mail laisse le compte EN_ATTENTE_VALIDATION (403 au login),
    jusqu'à l'activation par l'administration."""
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r = await _inscrire_enseignant(client, "G133700", "prof.c4@enspd-udo.cm")
        assert r.status_code == 201, r.text
        jetons = _jetons(caplog.records)

    r = await client.post(f"{BASE}/verify-email", json={"token": jetons[-1]})
    assert r.status_code == 200, r.text

    # LE DEFECT (avant correctif) : le login passe directement (200).
    r = await client.post(
        f"{BASE}/login", json={"matricule": "G133700", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 403, (
        f"C4 reproduit : le compte enseignant vérifié se connecte immédiatement "
        f"({r.status_code}) — aucune validation de l'administration."
    )
    assert r.json()["code"] == "COMPTE_EN_VALIDATION"

    # le compte en validation ne peut pas consommer l'API même avec un jeton
    # (ici il n'a pas de jeton : on vérifie via la route d'activation qu'il reste
    # EN_ATTENTE_VALIDATION en base)

    # ACTIVATION PAR L'ADMINISTRATION (nouvelle route C4)
    admin = await creer_staff("99A00008", "admin.c4@enspd-udo.cm", role="ADMINISTRATEUR")
    import sqlalchemy as sa

    from app.core.db import SessionLocale
    from app.models.utilisateur import Utilisateur

    async with SessionLocale() as session:
        id_enseignant = await session.scalar(
            sa.select(Utilisateur.id).where(Utilisateur.matricule == "G133700")
        )

    r = await client.post(
        f"/api/admin/utilisateurs/{id_enseignant}/activer-enseignant",
        headers=admin["entetes"],
    )
    assert r.status_code == 200, (
        f"C4 reproduit : pas de route d'activation admin ({r.status_code} {r.text[:120]})."
    )

    r = await client.post(
        f"{BASE}/login", json={"matricule": "G133700", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text
    assert r.json()["utilisateur"]["role"] == "ENSEIGNANT"
    assert r.json()["utilisateur"]["statut_compte"] == "ACTIF"

    # publication directe enseignant : le compte ACTIF consomme l'API (règle 4.2)
    r = await client.get(
        "/api/referentiels",
        headers={"Authorization": f"Bearer {r.json()['access_token']}"},
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_c4_activation_refuse_un_compte_etudiant(client, creer_staff, creer_compte):
    """Contrôle : la route d'activation ne s'applique qu'aux ENSEIGNANT en validation."""
    admin = await creer_staff("99A00009", "admin.c4b@enspd-udo.cm", role="ADMINISTRATEUR")
    etudiant = await creer_compte("24G51000", "etudiant.c4@enspd-udo.cm")

    r = await client.post(
        f"/api/admin/utilisateurs/{etudiant['utilisateur']['id']}/activer-enseignant",
        headers=admin["entetes"],
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "STATUT_INCOMPATIBLE"


@pytest.mark.asyncio
async def test_c4_activation_refuse_sans_droits_admin(client, creer_staff, creer_compte):
    """Contrôle RBAC : seul l'ADMINISTRATEUR active un compte enseignant."""
    mod = await creer_staff("G139903", "mod.c4@enspd-udo.cm", role="MODERATEUR")
    etudiant = await creer_compte("24G51001", "etudiant.c4b@enspd-udo.cm")
    r = await client.post(
        f"/api/admin/utilisateurs/{etudiant['utilisateur']['id']}/activer-enseignant",
        headers=mod["entetes"],
    )
    assert r.status_code == 403
    assert r.json()["code"] == "ACCES_REFUSE"


@pytest.mark.asyncio
async def test_c4_etudiant_non_concerne_par_le_domaine_ni_la_validation(client, caplog):
    """Contrôle : les ÉTUDIANTS gardent le flux existant — e-mail quelconque vérifié
    -> ACTIF direct -> login 200."""
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r = await client.post(
            f"{BASE}/register",
            json={
                "matricule": "24G51002",
                "email": "etudiant.c4@exemple.com",  # domaine non institutionnel : OK
                "nom": "ETUDIANT",
                "prenom": "C4",
                "mot_de_passe": MOT_DE_PASSE,
                "id_promotion": 1,
                "id_departement": 1,
            },
        )
        assert r.status_code == 201, r.text
        jetons = _jetons(caplog.records)
    r = await client.post(f"{BASE}/verify-email", json={"token": jetons[-1]})
    assert r.status_code == 200
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G51002", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text
    assert r.json()["utilisateur"]["statut_compte"] == "ACTIF"
