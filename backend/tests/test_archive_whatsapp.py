"""Tests Jalon 4 — cas j (archivage) et k (lien WhatsApp).

  j. Archive : modérateur du périmètre archive -> 200 + notification auteur
     ARCHIVAGE + journal ARCHIVAGE_DOCUMENT ; re-archive -> 409 DEJA_ARCHIVEE ;
     modérateur hors périmètre -> 403 HORS_PERIMETRE ; étudiant non-auteur ->
     fiche de l'archivé 404 INTROUVABLE (pas de fuite) ; auteur -> fiche 200 avec
     badge ARCHIVE et lien_whatsapp présent ; /search?q= ne renvoie plus l'archivé
     sans include_archived=true ; l'explorateur exclut ARCHIVE de tous les compteurs.
  k. WhatsApp : GET /documents/{id} renvoie lien_whatsapp commençant par
     https://wa.me/?text= et contenant le titre encodé (urllib.parse.quote).
"""
from urllib.parse import parse_qs, unquote, urlparse

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

ARCHIVE = "/api/documents/{id}/archive"


async def _types_notifications(client, entetes) -> list[dict]:
    reponse = await client.get("/api/notifications", headers=entetes)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()["items"]


def _axes_depuis_referentiels(brut: dict) -> list[dict]:
    return [a for d in brut["departements"] for f in d["filieres"] for a in f["axes"]]


# ------------------------------------------------------------------ cas j
async def test_j_archivage_logique(client, creer_compte, creer_staff):
    admin = await creer_staff("G138711", "g138711@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    brut = ids["brut"]
    id_axe_gl = next(m["id_axe"] for m in brut["modules"] if m["code"] == "GL-BDA")
    id_axe_autre = next(a["id"] for a in _axes_depuis_referentiels(brut) if a["id"] != id_axe_gl)

    auteur = await creer_compte("24G00811", "24g00811@enspd-udo.cm")
    etu2 = await creer_compte("24G00812", "24g00812@enspd-udo.cm")
    mod_gl = await creer_staff(
        "G138712", "g138712@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )
    mod_autre = await creer_staff(
        "G138713", "g138713@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_autre}]
    )

    # dépôt étudiant EN_ATTENTE sur l'axe GL, validé par le modérateur du périmètre
    reponse = await client.post(
        "/api/documents",
        headers=auteur["entetes"],
        data=_donnees_depot(
            ids,
            titre="TD archivable plein texte moteur",
            id_module=ids["modules"]["GL-BDA"],
        ),
        files={"fichier": ("td.pdf", _pdf_bytes(b"moteur"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()
    reponse = await client.post(
        f"/api/versions/{doc['version']['id']}/decision",
        headers=mod_gl["entetes"],
        json={"decision": "VALIDE", "motif": None},
    )
    assert reponse.status_code == 200, reponse.text

    # 2e document sur le même axe, pour tester HORS_PERIMETRE avec mod_autre
    reponse = await client.post(
        "/api/documents",
        headers=auteur["entetes"],
        data=_donnees_depot(
            ids,
            titre="TD secondaire hors ciblage",
            id_module=ids["modules"]["GL-BDA"],
        ),
        files={"fichier": ("td2.pdf", _pdf_bytes(b"td2"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_second = reponse.json()

    # modérateur du périmètre archive -> 200 + notification + journal
    reponse = await client.post(
        f"/api/documents/{doc['id']}/archive",
        headers=mod_gl["entetes"],
        json={"motif": "contenu obsolète, remplacé par la version 2026"},
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["id"] == doc["id"]
    assert corps["statut"] == "ARCHIVE"
    assert corps["date_archive"]

    notifications_auteur = await _types_notifications(client, auteur["entetes"])
    archivage = next(n for n in notifications_auteur if n["type"] == "ARCHIVAGE")
    assert archivage["titre"] == f"Document archivé : {doc['titre']}"
    assert archivage["contenu"] == "contenu obsolète, remplacé par la version 2026"

    reponse = await client.get(
        "/api/admin/journal", headers=admin["entetes"], params={"action": "ARCHIVAGE"}
    )
    assert reponse.json()["total"] >= 1

    # re-archive -> 409 DEJA_ARCHIVEE (nouveau code)
    reponse = await client.post(
        f"/api/documents/{doc['id']}/archive", headers=admin["entetes"], json=None
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 409)
    assert corps_erreur["code"] == "DEJA_ARCHIVEE"

    # modérateur HORS périmètre -> 403 HORS_PERIMETRE et aucune écriture
    reponse = await client.post(
        f"/api/documents/{doc_second['id']}/archive",
        headers=mod_autre["entetes"],
        json={"motif": "hors périmètre"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "HORS_PERIMETRE"
    reponse = await client.get(
        f"/api/documents/{doc_second['id']}", headers=admin["entetes"]
    )
    assert reponse.json()["statut"] == "EN_ATTENTE"

    # étudiant non-auteur -> fiche de l'archivé 404 INTROUVABLE (pas de fuite)
    reponse = await client.get(
        f"/api/documents/{doc['id']}", headers=etu2["entetes"]
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 404)
    assert corps_erreur["code"] == "INTROUVABLE"

    # auteur -> fiche 200 avec badge ARCHIVE et lien_whatsapp présent
    reponse = await client.get(
        f"/api/documents/{doc['id']}", headers=auteur["entetes"]
    )
    assert reponse.status_code == 200, reponse.text
    fiche = reponse.json()
    assert fiche["statut"] == "ARCHIVE"
    assert fiche["lien_whatsapp"].startswith("https://wa.me/?text=")

    # staff -> fiche 200 aussi
    reponse = await client.get(f"/api/documents/{doc['id']}", headers=admin["entetes"])
    assert reponse.status_code == 200

    # /search ne renvoie PLUS l'archivé sans include_archived=true
    reponse = await client.get(
        "/api/documents/search", headers=auteur["entetes"], params={"q": "moteur"}
    )
    assert reponse.json()["resultats"]["total"] == 0
    reponse = await client.get(
        "/api/documents/search",
        headers=auteur["entetes"],
        params={"q": "moteur", "include_archived": True},
    )
    assert doc["id"] in {i["id"] for i in reponse.json()["resultats"]["items"]}

    # l'explorateur exclut ARCHIVE de tous les compteurs (même pour le staff)
    reponse = await client.get("/api/documents/explorer", headers=admin["entetes"])
    explorer = reponse.json()
    assert doc["id"] not in {d["id"] for d in explorer["documents"]["items"]}
    assert doc_second["id"] in {d["id"] for d in explorer["documents"]["items"]}
    for compteur in (
        explorer["compteurs"]["departements"]
        + explorer["compteurs"]["filieres"]
        + explorer["compteurs"]["axes"]
    ):
        assert compteur["nb"] >= 0  # aucune erreur ; les compteurs excluent l'archivé
    total_departement_git = next(
        c["nb"]
        for c in explorer["compteurs"]["departements"]
        if c["code"] == "GIT"
    )
    # le document archivé (axe GL -> filière GIT -> département GIT) n'est PAS compté :
    # seul le doc_second (EN_ATTENTE, visible du staff) compte pour ce département
    assert total_departement_git == 1

    # étudiant (ni auteur ni staff) -> 403 ACCES_REFUSE sur la route d'archivage
    reponse = await client.post(
        f"/api/documents/{doc_second['id']}/archive", headers=etu2["entetes"], json=None
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"

    # document inconnu -> 404
    reponse = await client.post(
        "/api/documents/999999/archive", headers=admin["entetes"], json=None
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 404)
    assert corps_erreur["code"] == "INTROUVABLE"


# ------------------------------------------------------------------ cas k
async def test_k_lien_whatsapp(client, creer_compte):
    enseignant = await creer_compte("G138721", "g138721@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])
    titre = "Cours BD – Chapitre 2 & 3 (2026)"

    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre=titre, id_module=ids["modules"]["TCO-ANAC"]),
        files={"fichier": ("c.pdf", _pdf_bytes(b"bd"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()

    reponse = await client.get(
        f"/api/documents/{doc['id']}", headers=enseignant["entetes"]
    )
    assert reponse.status_code == 200, reponse.text
    fiche = reponse.json()
    lien = fiche["lien_whatsapp"]
    assert lien.startswith("https://wa.me/?text=")
    # le titre est encodé URL et se décode EXACTEMENT (espaces -> %20, & encodé)
    texte = parse_qs(urlparse(lien).query)["text"][0]
    assert texte == titre
    assert "%20" in lien or "+" in lien
    assert unquote(lien.split("text=", 1)[1]) == titre
