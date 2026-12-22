"""Tests Jalon 3 — Notifications (cas h).

  h. GET /notifications de l'auteur contient la décision de modération (non_lues correct) ;
     filtre lues=true / lues=false ; PATCH /notifications/{id}/read -> 200 {id, lue: true} ;
     PATCH d'une notification d'AUTRUI -> 404 INTROUVABLE ; notification inconnue -> 404 ;
     sans jeton -> 401 NON_AUTHENTIFIE (JSON uniforme partout).
"""
from sqlalchemy import text

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

NOTIFS = "/api/notifications"


async def _deposer(client, entetes, ids, titre="Depot pour notifications"):
    reponse = await client.post(
        "/api/documents",
        headers=entetes,
        data=_donnees_depot(ids, titre=titre, id_module=ids["modules"]["GL-BDA"]),
        files={"fichier": ("depot.pdf", _pdf_bytes(titre.encode()), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


# ------------------------------------------------------------------ cas h
async def test_h_notifications(client, creer_compte, creer_staff):
    from app.core.db import SessionLocale

    etudiant = await creer_compte(
        "24G00530", "24g00530@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    mod_gl = await creer_staff(
        "G130050", "g130050@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )

    # --- sans jeton : 401 NON_AUTHENTIFIE ---
    reponse = await client.get(NOTIFS)
    corps = _assert_erreur_uniforme(reponse, 401)
    assert corps["code"] == "NON_AUTHENTIFIE"

    # --- boite vide au depart ---
    reponse = await client.get(NOTIFS, headers=etudiant["entetes"])
    assert reponse.status_code == 200, reponse.text
    boite = reponse.json()
    assert set(boite.keys()) == {"items", "total", "page", "page_size", "non_lues"}
    assert boite["total"] == 0 and boite["items"] == [] and boite["non_lues"] == 0

    # --- decision VALIDE du modérateur -> notification pour l'auteur ---
    depot = await _deposer(client, etudiant["entetes"], ids, titre="Depot valide par moderation")
    file = (await client.get("/api/moderation/queue", headers=mod_gl["entetes"])).json()
    id_version = next(i["id_version"] for i in file["items"] if i["id"] == depot["id"])
    reponse = await client.post(
        f"/api/versions/{id_version}/decision",
        headers=mod_gl["entetes"],
        json={"decision": "VALIDE"},
    )
    assert reponse.status_code == 200, reponse.text

    reponse = await client.get(NOTIFS, headers=etudiant["entetes"])
    boite = reponse.json()
    assert boite["total"] == 1 and boite["non_lues"] == 1
    notification = boite["items"][0]
    assert set(notification.keys()) == {
        "id", "type", "titre", "contenu", "id_document", "lue", "date_creation",
    }
    assert notification["type"] == "DECISION_MODERATION"
    assert notification["titre"] == "Document validé : Depot valide par moderation"
    assert notification["id_document"] == depot["id"]
    assert notification["lue"] is False
    assert notification["contenu"]  # message de publication

    # --- filtre lues=false : toujours non lue ; lues=true : vide ---
    reponse = await client.get(NOTIFS, headers=etudiant["entetes"], params={"lues": False})
    assert reponse.json()["total"] == 1 and reponse.json()["non_lues"] == 1
    reponse = await client.get(NOTIFS, headers=etudiant["entetes"], params={"lues": True})
    corps = reponse.json()
    assert corps["total"] == 0 and corps["items"] == []
    assert corps["non_lues"] == 1  # le compteur reste GLOBAL (hors filtre)

    # --- PATCH read -> 200 {id, lue: true} ---
    reponse = await client.patch(
        f"{NOTIFS}/{notification['id']}/read", headers=etudiant["entetes"]
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps == {"id": notification["id"], "lue": True}

    reponse = await client.get(NOTIFS, headers=etudiant["entetes"], params={"lues": True})
    assert reponse.json()["total"] == 1
    reponse = await client.get(NOTIFS, headers=etudiant["entetes"])
    assert reponse.json()["non_lues"] == 0

    # --- PATCH d'une notification d'AUTRUI -> 404 (pas de fuite d'existence) ---
    etudiant_b = await creer_compte(
        "24G00531", "24g00531@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    reponse = await client.patch(
        f"{NOTIFS}/{notification['id']}/read", headers=etudiant_b["entetes"]
    )
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"
    # notification inconnue -> 404 aussi
    reponse = await client.patch(f"{NOTIFS}/99999/read", headers=etudiant["entetes"])
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"

    # --- decision REJETE -> notification contenant le motif ---
    depot2 = await _deposer(client, etudiant_b["entetes"], ids, titre="Depot rejete avec motif")
    file = (await client.get("/api/moderation/queue", headers=mod_gl["entetes"])).json()
    id_version2 = next(i["id_version"] for i in file["items"] if i["id"] == depot2["id"])
    reponse = await client.post(
        f"/api/versions/{id_version2}/decision",
        headers=mod_gl["entetes"],
        json={"decision": "REJETE", "motif": "Contenu hors sujet"},
    )
    assert reponse.status_code == 200, reponse.text

    reponse = await client.get(NOTIFS, headers=etudiant_b["entetes"])
    boite_b = reponse.json()
    assert boite_b["total"] == 1 and boite_b["non_lues"] == 1
    assert boite_b["items"][0]["titre"] == "Document rejeté : Depot rejete avec motif"
    assert boite_b["items"][0]["contenu"] == "Contenu hors sujet"

    async with SessionLocale() as session:
        total = (await session.execute(text("SELECT count(*) FROM notification"))).scalar_one()
        assert total == 2  # une par auteur, aucune fuite croisée
