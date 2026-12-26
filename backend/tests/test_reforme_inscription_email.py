"""Reforme 2026-12-26 — inscription : fin du squat d'e-mail par un compte jamais vérifié.

Signalement du propriétaire : « à chaque fois ça dit matricule déjà pris alors que le
matricule n'a jamais été enregistré ». Cause réelle : le premier e-mail de vérification
n'arrive pas en local (SMTP), l'inscription réussie reste EN_ATTENTE_EMAIL et SQUATTE
l'adresse ; toute nouvelle tentative (AUTRE matricule + même e-mail) tombait en
409 EMAIL_DEJA_UTILISE, affiché par le front comme « Ce matricule ou cet e-mail est
déjà utilisé » — d'où la confusion.

Correctifs testés ici :
1) réinscription avec un AUTRE matricule + le MÊME e-mail -> 201 : le compte jamais
   vérifié qui squattait l'adresse est remplacé (l'ancien disparaît de la base) ;
2) un compte VÉRIFIÉ (ACTIF) protège toujours son e-mail -> 409 EMAIL_DEJA_UTILISE ;
3) la réinscription au MÊME matricule remplace toujours le compte en attente (M5a) ;
4) après la reprise, le nouveau compte est vérifiable -> ACTIF -> login 200.
Base de test uniquement (ged_enspd_test).
"""
import logging
import re

import pytest

BASE = "/api/auth"
MOT_DE_PASSE = "MotDePasse#2026"

_MOTIF_JETON = re.compile(r"token=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)")


def _jetons(caplog_records) -> list[str]:
    return _MOTIF_JETON.findall("\n".join(r.getMessage() for r in caplog_records))


async def _inscrire_etudiant(client, matricule, email, prenom="Reforme"):
    return await client.post(
        f"{BASE}/register",
        json={
            "matricule": matricule,
            "email": email,
            "nom": "TEST",
            "prenom": prenom,
            "mot_de_passe": MOT_DE_PASSE,
            "id_promotion": 1,
            "id_departement": 1,
        },
    )


async def _matricules_de_l_email(email: str) -> list[str]:
    import sqlalchemy as sa

    from app.core.db import SessionLocale
    from app.models.utilisateur import Utilisateur

    async with SessionLocale() as session:
        return list(
            (
                await session.execute(
                    sa.select(Utilisateur.matricule).where(Utilisateur.email == email)
                )
            ).scalars()
        )


@pytest.mark.asyncio
async def test_reinscription_autre_matricule_meme_email_remplace_le_squatteur(client, caplog):
    """LE BUG SIGNALEMENT : le 1er e-mail de vérification n'arrive pas, on se réinscrit
    avec un autre matricule et le même e-mail -> désormais 201 (avant : 409 répétés)."""
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r1 = await _inscrire_etudiant(client, "24G60001", "etudiant.squat@exemple.com")
        assert r1.status_code == 201, r1.text

        r2 = await _inscrire_etudiant(client, "24G60002", "etudiant.squat@exemple.com", prenom="Reprise")
        assert r2.status_code == 201, (
            f"La réinscription doit remplacer le compte jamais vérifié qui squattait "
            f"l'adresse ({r2.status_code} {r2.text[:120]})."
        )

    # l'ancien compte en attente a disparu : seul le nouveau porte l'adresse
    assert await _matricules_de_l_email("etudiant.squat@exemple.com") == ["24G60002"]

    # le nouveau compte est vérifiable -> ACTIF -> login 200
    r = await client.post(f"{BASE}/verify-email", json={"token": _jetons(caplog.records)[-1]})
    assert r.status_code == 200, r.text
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G60002", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text
    assert r.json()["utilisateur"]["statut_compte"] == "ACTIF"


@pytest.mark.asyncio
async def test_email_verifie_reste_protege(client, caplog):
    """Un compte VÉRIFIÉ (ACTIF) protège toujours son e-mail : 409 EMAIL_DEJA_UTILISE."""
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r1 = await _inscrire_etudiant(client, "24G60003", "etudiant.protege@exemple.com")
        assert r1.status_code == 201, r1.text
        jetons = _jetons(caplog.records)
    await client.post(f"{BASE}/verify-email", json={"token": jetons[-1]})

    r2 = await _inscrire_etudiant(client, "24G60004", "etudiant.protege@exemple.com")
    assert r2.status_code == 409, r2.text
    assert r2.json()["code"] == "EMAIL_DEJA_UTILISE"
    # le compte légitime est intact
    assert await _matricules_de_l_email("etudiant.protege@exemple.com") == ["24G60003"]


@pytest.mark.asyncio
async def test_reinscription_meme_matricule_meme_email_m5a_intacte(client, caplog):
    """M5a conservé : la réinscription au même matricule remplace le compte en attente."""
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r1 = await _inscrire_etudiant(client, "24G60005", "etudiant.m5a@exemple.com")
        assert r1.status_code == 201, r1.text
        r2 = await _inscrire_etudiant(client, "24G60005", "etudiant.m5a@exemple.com", prenom="Reprise")
        assert r2.status_code == 201, r2.text

    assert await _matricules_de_l_email("etudiant.m5a@exemple.com") == ["24G60005"]
    r = await client.post(f"{BASE}/verify-email", json={"token": _jetons(caplog.records)[-1]})
    assert r.status_code == 200
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G60005", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_matricule_verifie_reste_protege(client, caplog):
    """Un matricule VÉRIFIÉ reste protégé : 409 MATRICULE_DEJA_UTILISE (contrôle M5a)."""
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r1 = await _inscrire_etudiant(client, "24G60006", "etudiant.mat@exemple.com")
        assert r1.status_code == 201, r1.text
        jetons = _jetons(caplog.records)
    await client.post(f"{BASE}/verify-email", json={"token": jetons[-1]})

    r2 = await _inscrire_etudiant(client, "24G60006", "etudiant.mat2@exemple.com")
    assert r2.status_code == 409, r2.text
    assert r2.json()["code"] == "MATRICULE_DEJA_UTILISE"
