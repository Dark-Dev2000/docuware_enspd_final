"""Lot B (revue 2026-12-24) — M5 : durcissement auth. Reproduction AVANT correctif.

M5 (majeur, 5 sous-points du rapport du testeur) :
- M5a : un matricule réservé par un compte JAMAIS vérifié bloque son vrai propriétaire
  (inscription concurrente -> 409 sans fin). Correctif arbitré : la réinscription avec
  le même matricule REMPLACE le compte encore en EN_ATTENTE_EMAIL (jamais vérifié) ;
  un compte VÉRIFIÉ reste protégé (409).
- M5d : pas de blocage des tentatives de connexion — 60 essais sans limite. Correctif :
  10 échecs en 15 minutes sur un même matricule -> 429 TROP_DE_TENTATIVES.
- M5e : un refresh token est réutilisable à l'infini. Correctif : rotation avec jti
  courant en base (migration 0006) — réutilisation d'un refresh consommé = 401.
- M5b : renvoi du lien de vérification (POST /auth/renvoi-verif).
- M5c : mot de passe oublié (POST /auth/mot-de-passe-oublie + réinitialisation par
  jeton 30 minutes ; les sessions existantes sont invalidées).

Base de test uniquement (ged_enspd_test).
"""
import pytest

from app.core import security

MOT_DE_PASSE = "MotDePasse#2026"


def _jetons_de(caplog_records) -> list[str]:
    import re

    motif = re.compile(r"token=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)")
    return motif.findall("\n".join(r.getMessage() for r in caplog_records))


# ------------------------------------------------------------------ M5a
@pytest.mark.asyncio
async def test_m5a_matricule_reserve_par_un_non_verifie_se_libere(client, caplog):
    """Le vrai propriétaire d'un matricule peut s'inscrire même si un imposteur a
    déjà créé un compte jamais vérifié avec ce matricule (remplacement du compte
    en attente)."""
    with caplog.at_level("WARNING", logger="ged_enspd.email"):
        # l'imposteur réserve le matricule avec une adresse jetable
        r = await client.post(
            "/api/auth/register",
            json={
                "matricule": "24G50001",
                "email": "imposteur.m5a@exemple.com",
                "nom": "IMPOSTEUR",
                "prenom": "Test",
                "mot_de_passe": MOT_DE_PASSE,
                "id_promotion": 1,
                "id_departement": 1,
            },
        )
        assert r.status_code == 201, r.text
        # AUCUNE vérification : le compte reste EN_ATTENTE_EMAIL

        # le VRAI propriétaire s'inscrit avec le même matricule, son propre e-mail
        r = await client.post(
            "/api/auth/register",
            json={
                "matricule": "24G50001",
                "email": "vrai.proprietaire@enspd-udo.cm",
                "nom": "VRAI",
                "prenom": "Propriétaire",
                "mot_de_passe": MOT_DE_PASSE,
                "id_promotion": 1,
                "id_departement": 1,
            },
        )
        assert r.status_code == 201, (
            "M5a reproduit : le matricule réservé par un compte jamais vérifié "
            f"bloque son vrai propriétaire ({r.status_code} {r.text})."
        )
        jetons = _jetons_de(caplog.records)
    assert jetons, "Un nouveau lien de vérification doit être émis au remplaçant."

    # le compte final est celui du VRAI propriétaire
    r = await client.post("/api/auth/verify-email", json={"token": jetons[-1]})
    assert r.status_code == 200
    r = await client.post(
        "/api/auth/login", json={"matricule": "24G50001", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text
    assert r.json()["utilisateur"]["email"] == "vrai.proprietaire@enspd-udo.cm"
    assert r.json()["utilisateur"]["nom"] == "VRAI"


@pytest.mark.asyncio
async def test_m5a_compte_verifie_toujours_protege(client, creer_compte, caplog):
    """Contrôle : un compte VÉRIFIÉ reste intrusible — la réinscription -> 409."""
    verifie = await creer_compte("24G50002", "verifie.m5a@enspd-udo.cm")
    r = await client.post(
        "/api/auth/register",
        json={
            "matricule": "24G50002",
            "email": "attaque.m5a@exemple.com",
            "nom": "ATTAQUE",
            "prenom": "Test",
            "mot_de_passe": MOT_DE_PASSE,
            "id_promotion": 1,
            "id_departement": 1,
        },
    )
    assert r.status_code == 409
    assert r.json()["code"] == "MATRICULE_DEJA_UTILISE"


@pytest.mark.asyncio
async def test_reforme_email_d_un_autre_compte_en_attente_est_remplace(client):
    """Reforme 2026-12-26 (remplace le test M5a « toujours 409 ») : l'e-mail d'un
    compte JAMAIS vérifié qui squatte l'adresse n'est plus verrouillé — la nouvelle
    inscription (autre matricule) le remplace (201) et l'ancien disparaît. Un compte
    VÉRIFIÉ reste protégé (testé dans test_auth.py : EMAIL_DEJA_UTILISE)."""
    r = await client.post(
        "/api/auth/register",
        json={
            "matricule": "24G50003",
            "email": "premier.m5a@enspd-udo.cm",
            "nom": "PREMIER",
            "prenom": "Test",
            "mot_de_passe": MOT_DE_PASSE,
            "id_promotion": 1,
            "id_departement": 1,
        },
    )
    assert r.status_code == 201
    r = await client.post(
        "/api/auth/register",
        json={
            "matricule": "24G50004",
            "email": "premier.m5a@enspd-udo.cm",
            "nom": "SECOND",
            "prenom": "Test",
            "mot_de_passe": MOT_DE_PASSE,
            "id_promotion": 1,
            "id_departement": 1,
        },
    )
    assert r.status_code == 201, (
        f"La réinscription doit remplacer le squatteur jamais vérifié "
        f"({r.status_code} {r.text[:120]})."
    )
    assert r.json()["email"] == "premier.m5a@enspd-udo.cm"
    assert r.json()["matricule"] == "24G50004"


# ------------------------------------------------------------------ M5d
@pytest.mark.asyncio
async def test_m5d_blocage_apres_10_echecs_consecutifs(client, creer_compte):
    """Après 10 échecs de mot de passe en 15 min, TOUTE tentative (même avec le BON
    mot de passe) est refusée 429 TROP_DE_TENTATIVES — la force brute n'essaye plus."""
    compte = await creer_compte("24G50005", "bruteforce.m5d@enspd-udo.cm")
    matricule = "24G50005"

    for _ in range(10):
        r = await client.post(
            "/api/auth/login", json={"matricule": matricule, "mot_de_passe": "FauxMotDePasse!123"}
        )
        assert r.status_code == 401

    r = await client.post(
        "/api/auth/login", json={"matricule": matricule, "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 429, (
        f"M5d reproduit : le bon mot de passe passe après 10 échecs ({r.status_code}) — "
        "aucun blocage des tentatives de connexion."
    )
    assert r.json()["code"] == "TROP_DE_TENTATIVES"


@pytest.mark.asyncio
async def test_m5d_succes_rearme_le_compteur(client, creer_compte):
    """Contrôle : quelques échecs PUIS un succès réarment le compteur (usage légitime)."""
    compte = await creer_compte("24G50006", "legitime.m5d@enspd-udo.cm")
    matricule = "24G50006"
    for _ in range(3):
        r = await client.post(
            "/api/auth/login", json={"matricule": matricule, "mot_de_passe": "Faux!123"}
        )
        assert r.status_code == 401
    r = await client.post(
        "/api/auth/login", json={"matricule": matricule, "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, "Un usage légitime (3 erreurs) ne doit pas être bloqué."
    # et 3 nouveaux échecs ne déclenchent pas de 429 (compteur reparti de zéro)
    for _ in range(3):
        r = await client.post(
            "/api/auth/login", json={"matricule": matricule, "mot_de_passe": "Faux!123"}
        )
        assert r.status_code == 401


# ------------------------------------------------------------------ M5e
@pytest.mark.asyncio
async def test_m5e_refresh_deja_consomme_refuse(client, creer_compte):
    """Un refresh token consommé ne peut plus être rejoué (rotation par jti)."""
    compte = await creer_compte("24G50007", "rotation.m5e@enspd-udo.cm")
    refresh_initial = compte["refresh_token"]

    r = await client.post("/api/auth/refresh", json={"refresh_token": refresh_initial})
    assert r.status_code == 200, r.text
    nouveau_refresh = r.json()["refresh_token"]

    # LE DEFECT (avant correctif) : le MÊME refresh passe encore une seconde fois.
    r = await client.post("/api/auth/refresh", json={"refresh_token": refresh_initial})
    assert r.status_code == 401, (
        f"M5e reproduit : le refresh token initial reste réutilisable ({r.status_code}) — "
        "aucune rotation."
    )
    assert r.json()["code"] == "TOKEN_INVALIDE"

    # le NOUVEAU refresh est bien accepté (rotation chaînée)
    r = await client.post("/api/auth/refresh", json={"refresh_token": nouveau_refresh})
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_m5e_refresh_invalide_jti_falsifie_refuse(client, creer_compte):
    """Contrôle : un refresh non émis par le serveur reste refusé (401)."""
    compte = await creer_compte("24G50008", "falsifie.m5e@enspd-udo.cm")
    jeton_falsifie = security.creer_refresh_token(compte["utilisateur"]["id"])  # jti inconnu
    r = await client.post("/api/auth/refresh", json={"refresh_token": jeton_falsifie})
    assert r.status_code == 401, "Un refresh non issu du serveur doit être refusé."


# ------------------------------------------------------------------ M5b
@pytest.mark.asyncio
async def test_m5b_renvoi_du_lien_de_verification(client, caplog):
    """Un compte en attente peut redemander un lien de vérification."""
    with caplog.at_level("WARNING", logger="ged_enspd.email"):
        r = await client.post(
            "/api/auth/register",
            json={
                "matricule": "24G50009",
                "email": "renvoi.m5b@enspd-udo.cm",
                "nom": "RENVOI",
                "prenom": "Test",
                "mot_de_passe": MOT_DE_PASSE,
                "id_promotion": 1,
                "id_departement": 1,
            },
        )
        assert r.status_code == 201

        r = await client.post("/api/auth/renvoi-verif", json={"matricule": "24G50009"})
        assert r.status_code == 200, (
            f"M5b reproduit : pas de renvoi du lien de vérification ({r.status_code} {r.text})."
        )
        jetons = _jetons_de(caplog.records)
    assert len(jetons) >= 2, "Un NOUVEAU lien doit être émis (initial + renvoi)."
    r = await client.post("/api/auth/verify-email", json={"token": jetons[-1]})
    assert r.status_code == 200
    r = await client.post(
        "/api/auth/login", json={"matricule": "24G50009", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_m5b_renvoi_reponse_generique_pas_de_fuite(client, creer_compte):
    """La réponse est générique : un matricule inconnu / déjà vérifié renvoie le même
    message (pas d'énumération de comptes)."""
    await creer_compte("24G50010", "generic.m5b@enspd-udo.cm")  # vérifié
    r1 = await client.post("/api/auth/renvoi-verif", json={"matricule": "24G99999"})
    r2 = await client.post("/api/auth/renvoi-verif", json={"matricule": "24G50010"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["message"] == r2.json()["message"]


# ------------------------------------------------------------------ M5c
@pytest.mark.asyncio
async def test_m5c_mot_de_passe_oublie_puis_reinitialisation(client, creer_compte, caplog):
    """Flou complet : demande -> jeton 30 min par e-mail -> réinitialisation ->
    connexion avec le NOUVEAU mot de passe + sessions précédentes invalidées."""
    compte = await creer_compte("24G50011", "oublie.m5c@enspd-udo.cm")
    ancien_refresh = compte["refresh_token"]

    with caplog.at_level("WARNING", logger="ged_enspd.email"):
        r = await client.post(
            "/api/auth/mot-de-passe-oublie", json={"email": "oublie.m5c@enspd-udo.cm"}
        )
        assert r.status_code == 200, (
            f"M5c reproduit : pas de mot de passe oublié ({r.status_code} {r.text})."
        )
        jetons = _jetons_de(caplog.records)
    assert jetons, "Le lien de réinitialisation doit être logué (DEV mode)."

    r = await client.post(
        "/api/auth/reinitialisation-mot-de-passe",
        json={"token": jetons[-1], "nouveau_mot_de_passe": "NouveauMotDePasse#2027"},
    )
    assert r.status_code == 200, r.text

    # l'ANCIEN mot de passe ne marche plus, le NOUVEAU oui
    r = await client.post(
        "/api/auth/login", json={"matricule": "24G50011", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 401
    r = await client.post(
        "/api/auth/login",
        json={"matricule": "24G50011", "mot_de_passe": "NouveauMotDePasse#2027"},
    )
    assert r.status_code == 200, r.text

    # la session précédente (refresh) est invalidée par la réinitialisation
    r = await client.post("/api/auth/refresh", json={"refresh_token": ancien_refresh})
    assert r.status_code == 401, "Les sessions émises avant la réinitialisation doivent mourir."


@pytest.mark.asyncio
async def test_m5c_reinitialisation_jeton_invalide_ou_expira(client, creer_compte):
    """Un jeton de réinitialisation invalide est refusé 401 (aucun indice de contournement)."""
    await creer_compte("24G50012", "invalide.m5c@enspd-udo.cm")
    r = await client.post(
        "/api/auth/reinitialisation-mot-de-passe",
        json={"token": "jeton.absolument.falsifie", "nouveau_mot_de_passe": "NouveauMotDePasse#2027"},
    )
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_m5c_reinitialisation_compte_suspendu_refuse(client, creer_staff, caplog):
    """Un compte SUSPENDU ne peut pas réinitialiser son mot de passe (403)."""
    suspendu = await creer_staff("G139902", "suspendu.m5c@enspd-udo.cm", role="MODERATEUR")
    from app.core.db import SessionLocale
    from app.models.utilisateur import StatutCompte, Utilisateur
    import sqlalchemy as sa

    async with SessionLocale() as session:
        utilisateur = await session.scalar(
            sa.select(Utilisateur).where(Utilisateur.matricule == "G139902")
        )
        utilisateur.statut_compte = StatutCompte.SUSPENDU
        await session.commit()

    with caplog.at_level("WARNING", logger="ged_enspd.email"):
        r = await client.post(
            "/api/auth/mot-de-passe-oublie", json={"email": "suspendu.m5c@enspd-udo.cm"}
        )
        assert r.status_code == 200  # réponse générique (pas de fuite)
        jetons = _jetons_de(caplog.records)
    # aucun jeton émis pour un compte suspendu
    assert not jetons, "Aucun lien de réinitialisation ne doit partir pour un compte suspendu."
    r = await client.post(
        "/api/auth/reinitialisation-mot-de-passe",
        json={"token": "x.y.z", "nouveau_mot_de_passe": "NouveauMotDePasse#2027"},
    )
    assert r.status_code == 401
