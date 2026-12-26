"""Tests Jalon 1 « Socle & Auth » — GED ENSPD.

LISTE EXPLICITE (consignes Jalon 1) :
  a. Inscription 24G00333 -> ETUDIANT ; G133656 -> ENSEIGNANT ; 1234567 -> ENSEIGNANT (AIGLES) ;
     12345678 -> HTTP 422 (JSON uniforme).
  b. Flux complet register -> verify-email -> login -> me -> refresh.
  c. DOUBLONS : matricule deja utilise -> 409 ; e-mail deja utilise (compte verifie)
     -> 409 (JSON uniforme). Reforme 2026-12-26 : un e-mail pris par un compte JAMAIS
     verifie (EN_ATTENTE_EMAIL) n'est plus un 409 — le squatteur est remplace.
  d. LOGIN AVANT VERIFICATION -> HTTP 403 (JSON uniforme) — test obligatoire.
  e. Login apres verify-email sur le meme compte -> 200 (preuve que le 403 du cas d
     vient bien de la non-verification).
  f. Register SANS id_promotion ni id_departement -> 201/200 (champs optionnels au Jalon 1).

Chaque cas d'erreur verifie le corps JSON uniforme {"code", "message", "details"}.
"""
import logging
import re

import httpx

BASE = "/api/auth"
MOT_DE_PASSE = "MotDePasse#2026"


# ------------------------------------------------------------------ outils
def _assert_erreur_uniforme(reponse: httpx.Response, statut_attendu: int) -> dict:
    """Verifie le corps JSON uniforme {"code", "message", "details"} exact."""
    assert reponse.status_code == statut_attendu, (
        f"statut {reponse.status_code} != {statut_attendu} : {reponse.text}"
    )
    corps = reponse.json()
    assert set(corps.keys()) == {"code", "message", "details"}, f"corps non uniforme : {corps}"
    assert isinstance(corps["code"], str) and corps["code"]
    assert isinstance(corps["message"], str) and corps["message"]
    assert isinstance(corps["details"], (dict, list))
    return corps


def _extraire_jeton_verification(caplog) -> str:
    """Recupere le token du lien de verification logue (DEV_LOG_VERIFICATION_LINK=true)."""
    motif = re.compile(r"token=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)")
    for enregistrement in caplog.records:
        trouve = motif.search(enregistrement.getMessage())
        if trouve:
            return trouve.group(1)
    raise AssertionError("Aucun lien de verification n'a ete logue (DEV_LOG_VERIFICATION_LINK=true attendu).")


async def _inscrire(
    client: httpx.AsyncClient,
    matricule: str,
    email: str,
    **champs: object,
) -> httpx.Response:
    corps = {
        "matricule": matricule,
        "email": email,
        "nom": "NDJANGO",
        "prenom": "Ulrich",
        "mot_de_passe": MOT_DE_PASSE,
    }
    # B3 (revue 2026-12-24) : l'inscription ETUDIANT exige promotion + département —
    # defaults de test (promotion N1 id=1, département GIT id=1) sauf override explicite.
    if re.match(r"^\d{2}G", matricule):
        corps.setdefault("id_promotion", 1)
        corps.setdefault("id_departement", 1)
    corps.update(champs)
    return await client.post(f"{BASE}/register", json=corps)


async def _verifier_email(client: httpx.AsyncClient, caplog, matricule: str, email: str) -> None:
    reponse = await _inscrire(client, matricule, email)
    assert reponse.status_code == 201, reponse.text
    jeton = _extraire_jeton_verification(caplog)
    reponse = await client.post(f"{BASE}/verify-email", json={"token": jeton})
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


# ------------------------------------------------------------------ cas a
async def test_a_inscription_detection_matricule(client, caplog):
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        # Etudiant (format 24G00333)
        r = await _inscrire(client, "24G00333", "24g00333@enspd-udo.cm")
        assert r.status_code == 201, r.text
        corps = r.json()
        assert corps["role"] == "ETUDIANT"
        assert corps["statut_compte"] == "EN_ATTENTE_EMAIL"
        assert corps["email_verifie"] is False
        assert "id" in corps and corps["matricule"] == "24G00333"

        # Enseignant ancien format SIGIPES/ANTILOPE (G133656)
        r = await _inscrire(client, "G133656", "g133656@enspd-udo.cm")
        assert r.status_code == 201, r.text
        assert r.json()["role"] == "ENSEIGNANT"

        # Enseignant nouveau format AIGLES (reforme MINFOPRA 2025) : 1234567
        r = await _inscrire(client, "1234567", "1234567@enspd-udo.cm")
        assert r.status_code == 201, r.text
        assert r.json()["role"] == "ENSEIGNANT"

    # Matricule invalide (12345678 : 8 chiffres, aucun format) -> 422 JSON uniforme
    r = await _inscrire(client, "12345678", "invalide@enspd-udo.cm")
    corps = _assert_erreur_uniforme(r, 422)
    assert corps["code"] == "MATRICULE_INVALIDE"


# ------------------------------------------------------------------ cas b
async def test_b_flux_complet_register_verify_login_me_refresh(client, caplog):
    # register
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r = await _inscrire(client, "24G00334", "24g00334@enspd-udo.cm")
        assert r.status_code == 201, r.text
        jeton = _extraire_jeton_verification(caplog)

    # verify-email
    r = await client.post(f"{BASE}/verify-email", json={"token": jeton})
    assert r.status_code == 200, r.text
    assert "message" in r.json()

    # login
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G00334", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text
    corps = r.json()
    assert set(corps.keys()) == {"access_token", "refresh_token", "token_type", "utilisateur"}
    assert corps["token_type"] == "bearer"
    assert corps["utilisateur"]["role"] == "ETUDIANT"
    assert corps["utilisateur"]["statut_compte"] == "ACTIF"
    assert corps["utilisateur"]["email_verifie"] is True

    # me
    r = await client.get(
        f"{BASE}/me", headers={"Authorization": f"Bearer {corps['access_token']}"}
    )
    assert r.status_code == 200, r.text
    profil = r.json()
    assert profil["matricule"] == "24G00334"
    assert profil["id"] == corps["utilisateur"]["id"]

    # refresh
    r = await client.post(f"{BASE}/refresh", json={"refresh_token": corps["refresh_token"]})
    assert r.status_code == 200, r.text
    jetons = r.json()
    assert set(jetons.keys()) == {"access_token", "refresh_token", "token_type"}
    assert jetons["access_token"] and jetons["refresh_token"]

    # me avec le nouveau jeton d'acces
    r = await client.get(
        f"{BASE}/me", headers={"Authorization": f"Bearer {jetons['access_token']}"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["matricule"] == "24G00334"


# ------------------------------------------------------------------ cas c
async def test_c_doublons_matricule_et_email(client, caplog):
    r = await _inscrire(client, "24G00335", "24g00335@enspd-udo.cm")
    assert r.status_code == 201, r.text

    # M5a (revue 2026-12-24) : réinscription du MÊME matricule alors que le compte est
    # JAMAIS vérifié -> le compte en attente est REMPLACÉ (le matricule ne peut plus
    # être squatté) — 201 avec l'e-mail du nouveau demandeur.
    r = await _inscrire(client, "24G00335", "autre.email@enspd-udo.cm")
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "autre.email@enspd-udo.cm"

    # le premier e-mail a été libéré par le remplacement -> réinscriptible
    r = await _inscrire(client, "24G00335", "24g00335@enspd-udo.cm")
    assert r.status_code == 201, r.text

    # Reforme 2026-12-26 : l'e-mail pris par un compte encore EN ATTENTE (autre
    # matricule) n'est PLUS un 409 — le compte jamais vérifié qui squattait l'adresse
    # est remplacé (fin du signalement « matricule déjà pris » pour un matricule neuf).
    r = await _inscrire(client, "24G00336", "24g00335@enspd-udo.cm")
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "24g00335@enspd-udo.cm"

    # M5a contrôle : un compte VÉRIFIÉ reste protégé -> 409 MATRICULE_DEJA_UTILISE
    caplog.clear()  # ne conserver que le lien émis POUR ce compte
    with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
        r = await _inscrire(client, "24G00337", "verifie.m5c@enspd-udo.cm")
        assert r.status_code == 201, r.text
        jeton = _extraire_jeton_verification(caplog)
    r = await client.post(f"{BASE}/verify-email", json={"token": jeton})
    assert r.status_code == 200, r.text
    r = await _inscrire(client, "24G00337", "attaque.m5c@enspd-udo.cm")
    corps = _assert_erreur_uniforme(r, 409)
    assert corps["code"] == "MATRICULE_DEJA_UTILISE"

    # l'EMAIL d'un compte VÉRIFIÉ est protégé lui aussi (autre matricule) -> 409
    r = await _inscrire(client, "24G00338", "verifie.m5c@enspd-udo.cm")
    corps = _assert_erreur_uniforme(r, 409)
    assert corps["code"] == "EMAIL_DEJA_UTILISE"


# ------------------------------------------------------------------ cas d
async def test_d_login_avant_verification_403(client):
    r = await _inscrire(client, "24G00337", "24g00337@enspd-udo.cm")
    assert r.status_code == 201, r.text

    # Login sur un compte cree mais dont l'e-mail N'A PAS ete verifie -> 403 (JAMAIS 200 ni 401)
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G00337", "mot_de_passe": MOT_DE_PASSE}
    )
    corps = _assert_erreur_uniforme(r, 403)
    assert corps["code"] == "EMAIL_NON_VERIFIE"


# ------------------------------------------------------------------ cas e
async def test_e_login_apres_verification_200(client, caplog):
    await _verifier_email(client, caplog, "24G00338", "24g00338@enspd-udo.cm")

    # Login sur le MEME compte apres verification -> 200 (preuve que le 403 du cas d
    # vient bien de la non-verification)
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G00338", "mot_de_passe": MOT_DE_PASSE}
    )
    assert r.status_code == 200, r.text
    assert r.json()["utilisateur"]["statut_compte"] == "ACTIF"


# ------------------------------------------------------------------ cas f
async def test_f_register_sans_id_promotion_ni_departement(client):
    # B3 (revue 2026-12-24) : l'inscription ETUDIANT SANS rattachement -> 422 CHAMP_REQUIS
    # (une annonce ciblée PROMOTION/DEPARTEMENT n'aurait sinon aucun destinataire)
    r = await _inscrire(
        client, "24G00339", "24g00339@enspd-udo.cm", id_promotion=None, id_departement=None
    )
    corps = _assert_erreur_uniforme(r, 422)
    assert corps["code"] == "CHAMP_REQUIS"


# ------------------------------------------------------------------ complements
async def test_champs_optionnels_acceptes_sils_sont_fournis(client):
    # Referentiel seede par Alembic : promotion 1 et departement 1 existent
    r = await _inscrire(
        client, "24G00340", "24g00340@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    assert r.status_code == 201, r.text
    corps = r.json()
    assert corps["id_promotion"] == 1
    assert corps["id_departement"] == 1

    # Valeur inexistante -> 404 JSON uniforme (promotion fournie pour passer le garde B3)
    r = await _inscrire(
        client, "24G00341", "24g00341@enspd-udo.cm", id_promotion=1, id_departement=99999
    )
    corps = _assert_erreur_uniforme(r, 404)
    assert corps["code"] == "DEPARTEMENT_INTROUVABLE"


async def test_corps_json_exact_champs_supplementaires_interdits(client):
    # Champ supplementaire dans le corps de login -> 422 (JSON uniforme)
    r = await client.post(
        f"{BASE}/login",
        json={"matricule": "24G00342", "mot_de_passe": MOT_DE_PASSE, "email": "interdit@enspd-udo.cm"},
    )
    corps = _assert_erreur_uniforme(r, 422)
    assert corps["code"] == "VALIDATION_ERROR"

    # Champ obligatoire manquant -> 422 (JSON uniforme)
    r = await client.post(f"{BASE}/login", json={"matricule": "24G00342"})
    corps = _assert_erreur_uniforme(r, 422)
    assert corps["code"] == "VALIDATION_ERROR"

    # Champ supplementaire dans le corps de register -> 422 (JSON uniforme)
    r = await _inscrire(client, "24G00342", "24g00342@enspd-udo.cm", username="interdit")
    corps = _assert_erreur_uniforme(r, 422)
    assert corps["code"] == "VALIDATION_ERROR"


async def test_identifiants_invalides_401(client, caplog):
    await _verifier_email(client, caplog, "24G00343", "24g00343@enspd-udo.cm")

    # Mauvais mot de passe -> 401 (JSON uniforme)
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G00343", "mot_de_passe": "MAUVAIS-mot-de-passe"}
    )
    corps = _assert_erreur_uniforme(r, 401)
    assert corps["code"] == "IDENTIFIANTS_INVALIDES"

    # Matricule inconnu -> 401 (JSON uniforme)
    r = await client.post(
        f"{BASE}/login", json={"matricule": "24G99999", "mot_de_passe": MOT_DE_PASSE}
    )
    corps = _assert_erreur_uniforme(r, 401)
    assert corps["code"] == "IDENTIFIANTS_INVALIDES"


async def test_me_sans_jeton_401(client):
    r = await client.get(f"{BASE}/me")
    corps = _assert_erreur_uniforme(r, 401)
    assert corps["code"] == "NON_AUTHENTIFIE"


async def test_refresh_jeton_invalide_401(client):
    r = await client.post(f"{BASE}/refresh", json={"refresh_token": "jeton.totalement.invalide"})
    corps = _assert_erreur_uniforme(r, 401)
    assert corps["code"] == "TOKEN_INVALIDE"


async def test_verify_email_jeton_invalide_401(client):
    r = await client.post(f"{BASE}/verify-email", json={"token": "jeton.totalement.invalide"})
    corps = _assert_erreur_uniforme(r, 401)
    assert corps["code"] == "TOKEN_INVALIDE"


async def test_openapi_documente_les_4_corps_json_exact(client):
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    openapi = r.json()

    chemins = openapi["paths"]
    for chemin in (
        "/api/auth/register",
        "/api/auth/verify-email",
        "/api/auth/login",
        "/api/auth/refresh",
    ):
        assert chemin in chemins, f"chemin manquant dans OpenAPI : {chemin}"
        assert "post" in chemins[chemin]
    assert "/api/auth/me" in chemins and "get" in chemins["/api/auth/me"]

    schemas = openapi["components"]["schemas"]

    attendus = {
        "RegisterRequest": ({"matricule", "email", "nom", "prenom", "mot_de_passe", "id_promotion", "id_departement"},
                            {"matricule", "email", "nom", "prenom", "mot_de_passe"}),
        "LoginRequest": ({"matricule", "mot_de_passe"}, {"matricule", "mot_de_passe"}),
        "VerifyEmailRequest": ({"token"}, {"token"}),
        "RefreshRequest": ({"refresh_token"}, {"refresh_token"}),
    }
    for nom_schema, (proprietes, requis) in attendus.items():
        assert nom_schema in schemas, f"schema manquant dans OpenAPI : {nom_schema}"
        assert set(schemas[nom_schema]["properties"].keys()) == proprietes, (
            f"champs de {nom_schema} != contrat : {set(schemas[nom_schema]['properties'].keys())}"
        )
        assert set(schemas[nom_schema].get("required", [])) == requis
