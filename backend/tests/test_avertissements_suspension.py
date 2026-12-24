"""Tests Jalon 4 — cas g (avertissements) et i (suspension / connexion).

  g. Avertissements : MODERATEUR avertit un étudiant -> 201 + notification ;
     MODERATEUR cible un ADMIN -> 403 ; auto-ciblage -> 403 ; SUSPENSION ->
     statut_compte=SUSPENDU puis /auth/login et /auth/refresh -> 403 COMPTE_SUSPENDU.
  i. Suspension/connexion : compte suspendu -> login 403 COMPTE_SUSPENDU, refresh 403,
     et ses documents restent visibles selon visibilité (aucune purge).

Chaque erreur vérifie le corps JSON uniforme {"code", "message", "details"}.
"""
from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

AVERTISSEMENTS = "/api/moderation/avertissements"


async def _types_notifications(client, entetes) -> list[dict]:
    reponse = await client.get("/api/notifications", headers=entetes)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()["items"]


async def _emettre(client, entetes, **corps):
    return await client.post(AVERTISSEMENTS, headers=entetes, json=corps)


# ------------------------------------------------------------------ cas g
async def test_g_avertissements(client, creer_compte, creer_staff):
    admin = await creer_staff("G139981", "g139981@enspd-udo.cm", role="ADMINISTRATEUR")
    etu_temp = await creer_compte("24G00980", "24g00980@enspd-udo.cm")
    ids = await _referentiels(client, etu_temp["entetes"])
    id_dept_git = next(d["id"] for d in ids["brut"]["departements"] if d["code"] == "GIT")
    # C5 (revue 2026-12-24) : le modérateur ne cible que DANS son périmètre — ici
    # le département GIT (les étudiants portent id_departement=GIT).
    mod = await creer_staff(
        "G139982", "g139982@enspd-udo.cm", perimetres=[{"type": "DEPARTEMENT", "id_cible": id_dept_git}]
    )
    etu1 = await creer_compte("24G00981", "24g00981@enspd-udo.cm", id_departement=id_dept_git)
    etu2 = await creer_compte("24G00982", "24g00982@enspd-udo.cm", id_departement=id_dept_git)

    # MODERATEUR avertit un étudiant -> 201 + notification AVERTISSEMENT
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=etu1["utilisateur"]["id"],
        nature="AVERTISSEMENT",
        motif="langage inapproprié dans un commentaire",
    )
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert corps["nature"] == "AVERTISSEMENT"
    assert corps["id_cible"] == etu1["utilisateur"]["id"]
    assert corps["statut_compte_cible"] == "ACTIF"
    assert corps["date_creation"]

    notifications = await _types_notifications(client, etu1["entetes"])
    avertissement = next(n for n in notifications if n["type"] == "AVERTISSEMENT")
    assert avertissement["contenu"] == "langage inapproprié dans un commentaire"

    # cible inconnue -> 404
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=999999, nature="AVERTISSEMENT", motif="fantôme",
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 404)
    assert corps_erreur["code"] == "INTROUVABLE"

    # MODERATEUR cible un ADMIN -> 403 ; cible un MODERATEUR -> 403 ;
    # C5 : cible un ENSEIGNANT -> 403 (l'avertissement au staff relève de l'admin)
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=admin["utilisateur"]["id"],
        nature="AVERTISSEMENT", motif="hiérarchie",
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=admin["utilisateur"]["id"],
        nature="SUSPENSION", motif="hiérarchie",
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"
    enseignant_hors_cible = await creer_compte("G139983", "g139983@enspd-udo.cm", id_departement=id_dept_git)
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=enseignant_hors_cible["utilisateur"]["id"],
        nature="SUSPENSION", motif="staff non ciblable par un modérateur",
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"
    # C5 : un étudiant HORS département couvert -> 403 HORS_PERIMETRE
    # (créé en base sans département : l'API exige désormais le rattachement — B3)
    etu_hors = await creer_staff("24G00984", "24g00984@enspd-udo.cm", role="ETUDIANT")
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=etu_hors["utilisateur"]["id"],
        nature="AVERTISSEMENT", motif="hors périmètre",
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "HORS_PERIMETRE"
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=mod["utilisateur"]["id"],
        nature="AVERTISSEMENT", motif="auto-modération",
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"  # auto-ciblage

    # journal AVERTISSEMENT_EMIS
    reponse = await client.get(
        "/api/admin/journal", headers=admin["entetes"], params={"action": "AVERTISSEMENT"}
    )
    assert reponse.json()["total"] >= 1

    # SUSPENSION par le MODERATEUR -> compte SUSPENDU + notification + journal
    reponse = await _emettre(
        client, mod["entetes"],
        id_utilisateur_cible=etu2["utilisateur"]["id"],
        nature="SUSPENSION",
        motif="récidive après avertissement",
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["nature"] == "SUSPENSION"
    assert reponse.json()["statut_compte_cible"] == "SUSPENDU"
    # M1 (revue 2026-12-24) : le compte suspendu ne peut PLUS utiliser son jeton
    # d'accès (403 COMPTE_SUSPENDU) — la notification est vérifiée directement en base.
    reponse = await client.get("/api/notifications", headers=etu2["entetes"])
    assert reponse.status_code == 403
    assert reponse.json()["code"] == "COMPTE_SUSPENDU"
    from sqlalchemy import text as _text
    from app.core.db import engine as _engine
    from sqlalchemy.ext.asyncio import create_async_engine as _cae
    from sqlalchemy.orm import sessionmaker as _sm
    moteur = _cae(str(_engine.url), isolation_level="AUTOCOMMIT")
    async with moteur.connect() as connexion:
        ligne = (
            await connexion.execute(
                _text(
                    "SELECT count(*) FROM notification WHERE id_destinataire = :id "
                    "AND type = 'SUSPENSION'"
                ),
                {"id": etu2["utilisateur"]["id"]},
            )
        ).scalar()
    await moteur.dispose()
    assert ligne >= 1, "la notification SUSPENSION doit exister pour la cible"
    reponse = await client.get(
        "/api/admin/journal", headers=admin["entetes"], params={"action": "SUSPENSION"}
    )
    assert reponse.json()["total"] >= 1

    # login ET refresh -> 403 COMPTE_SUSPENDU (garde Jalon 1, code uniforme testé)
    reponse = await client.post(
        "/api/auth/login",
        json={"matricule": "24G00982", "mot_de_passe": "MotDePasse#2026"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "COMPTE_SUSPENDU"
    reponse = await client.post(
        "/api/auth/refresh", json={"refresh_token": etu2["refresh_token"]}
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "COMPTE_SUSPENDU"

    # l'ADMINISTRATEUR peut cibler un MODERATEUR (tout rôle sauf lui-même)
    reponse = await _emettre(
        client, admin["entetes"],
        id_utilisateur_cible=mod["utilisateur"]["id"],
        nature="AVERTISSEMENT", motif="revue par l'administration",
    )
    assert reponse.status_code == 201, reponse.text


# ------------------------------------------------------------------ cas i
async def test_i_suspension_sans_purge(client, creer_compte, creer_staff):
    admin = await creer_staff("G139991", "g139991@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G138991", "g138991@enspd-udo.cm")
    etudiant = await creer_compte("24G00991", "24g00991@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])

    # l'enseignant (suspendu ensuite) a déposé un cours VALIDE PUBLIC
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Cours d'un compte suspendu reste visible"),
        files={"fichier": ("c.pdf", _pdf_bytes(b"contenu"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()

    # suspension de l'enseignant par l'ADMINISTRATEUR
    reponse = await _emettre(
        client, admin["entetes"],
        id_utilisateur_cible=enseignant["utilisateur"]["id"],
        nature="SUSPENSION",
        motif="suspension administrative",
    )
    assert reponse.status_code == 201, reponse.text

    # login + refresh -> 403 COMPTE_SUSPENDU
    reponse = await client.post(
        "/api/auth/login",
        json={"matricule": "G138991", "mot_de_passe": "MotDePasse#2026"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "COMPTE_SUSPENDU"
    reponse = await client.post(
        "/api/auth/refresh", json={"refresh_token": enseignant["refresh_token"]}
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "COMPTE_SUSPENDU"

    # AUCUNE purge : le document reste visible selon la visibilité (étudiant)
    reponse = await client.get(
        "/api/documents/search",
        headers=etudiant["entetes"],
        params={"q": "suspendu"},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["resultats"]["total"] == 1
    assert reponse.json()["resultats"]["items"][0]["id"] == doc["id"]

    reponse = await client.get(
        f"/api/documents/{doc['id']}", headers=etudiant["entetes"]
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["statut"] == "VALIDE"

    reponse = await client.get(
        "/api/documents/explorer", headers=etudiant["entetes"]
    )
    assert doc["id"] in {d["id"] for d in reponse.json()["documents"]["items"]}
