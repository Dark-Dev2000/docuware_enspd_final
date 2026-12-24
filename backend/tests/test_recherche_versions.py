"""Tests Jalon 3 — recherche plein texte (e) et versions / rollback (f, g).

  e. Recherche : q sur un titre -> trouvé ; q sur un mot du texte_ocr d'un document
     scanné (worker MOCK) -> trouvé ; document IMPORT/CREATION (sans OCR) trouvé grâce
     au search_vector écrit au dépôt (correctif Jalon 3) ; filtres id_type/niveau/annee
     combinés ; tri DATE vs PERTINENCE ; étudiant : EN_ATTENTE/TRAITEMENT_OCR d'autrui
     et RESTREINT/FILIERE non autorisés ABSENTS ; ARCHIVE absent sauf include_archived ;
     q absent -> 422 ; extrait = texte BRUT entre crochets, jamais de balise HTML.
  f. Ajout de version : enseignant auteur -> 201 v2 VALIDE, id_version_courante=v2,
     search_vector réécrit, journal AJOUT_VERSION ; étudiant auteur -> 201 v2
     EN_ATTENTE et réapparition dans la queue ; 21 Mo -> 413 ; MIME réel text/plain
     renommé .pdf -> 415 ; même SHA-256 que la v1 -> 409 DOUBLON_VERSION ; même SHA-256
     qu'un fichier d'un autre document -> 201 + alerte_doublon=true ; non-auteur -> 403 ;
     document inconnu -> 404.
  g. Rollback : restaurer la v1 -> 200 {id_version_courante: v1, numero_version: 1,
     statut_document aligné} ; version d'un autre document -> 404 ; non-auteur -> 403.

Chaque erreur vérifie le corps JSON uniforme {"code", "message", "details"}.
"""
import os
from sqlalchemy import text

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _png_bytes, _referentiels

SEARCH = "/api/documents/search"


async def _recherche(client, entetes, **query):
    reponse = await client.get(SEARCH, headers=entetes, params=query or None)
    return reponse


# ------------------------------------------------------------------ cas e
async def test_e_recherche_plein_texte(client, creer_compte):
    from app.core.db import SessionLocale
    from app.tasks.ocr_worker import traiter_jobs_disponibles

    enseignant = await creer_compte("G133680", "g133680@enspd-udo.cm")
    etudiant = await creer_compte(
        "24G00520", "24g00520@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, enseignant["entetes"])

    # 1) IMPORT sans OCR : le search_vector doit etre ecrit AU DEPOT (correctif Jalon 3)
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Architecture des ordinateurs — cours complet"),
        files={"fichier": ("archi.pdf", _pdf_bytes(b"architecture"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_archi = reponse.json()

    # 2) CREATION sans OCR : description indexee (le contenu n'est PAS dans search_vector)
    reponse = await client.post(
        "/api/documents/create",
        headers=enseignant["entetes"],
        json={
            "titre": "Analyse numérique",
            "description": "Cours d'analyse vectorielle et matrices",
            "contenu": "# Analyse\n\nContenu du chapitre.",
            "id_type": ids["types"]["COURS"],
            "id_module": ids["modules"]["TCO-MATH"],
            "id_promotion": ids["promotions"]["PROMO-2025-2026-N1"],
            "visibilite": "PUBLIC",
        },
    )
    assert reponse.status_code == 201, reponse.text
    doc_analyse = reponse.json()

    # 3) SCAN traité par le worker MOCK : le texte_ocr doit etre trouvable
    reponse = await client.post(
        "/api/ocr/scan",
        headers=etudiant["entetes"],
        data=_donnees_depot(
            ids, titre="Poly scanné", id_type=ids["types"]["AUTRE"], id_module=ids["modules"]["GL-BDA"]
        ),
        files=[("images", ("page1.png", _png_bytes(), "image/png"))],
    )
    assert reponse.status_code == 202, reponse.text
    scan = reponse.json()
    assert await traiter_jobs_disponibles() == 1

    # --- q sur un TITRE : trouvé (IMPORT, aucun OCR) ---
    reponse = await _recherche(client, enseignant["entetes"], q="ordinateurs")
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert set(corps.keys()) == {"resultats", "tri"}
    assert set(corps["resultats"].keys()) == {"items", "total", "page", "page_size"}
    ids_titres = {i["id"]: i["titre"] for i in corps["resultats"]["items"]}
    assert doc_archi["id"] in ids_titres
    assert corps["tri"] == "PERTINENCE"
    # l'extrait est du TEXTE BRUT surligné entre crochets, jamais de balise HTML
    extrait = next(i["extrait"] for i in corps["resultats"]["items"] if i["id"] == doc_archi["id"])
    assert "[" in extrait and "]" in extrait
    assert "<" not in extrait and ">" not in extrait

    # --- q sur la DESCRIPTION d'une CREATION (aucun OCR) : trouvé ---
    reponse = await _recherche(client, enseignant["entetes"], q="vectorielle")
    resultats = reponse.json()["resultats"]
    assert doc_analyse["id"] in {i["id"] for i in resultats["items"]}

    # --- q sur un mot du TEXTE_OCR (worker MOCK) : trouvé ---
    reponse = await _recherche(client, enseignant["entetes"], q="indexation")
    resultats = reponse.json()["resultats"]
    assert resultats["total"] >= 1
    assert scan["document_id"] in {i["id"] for i in resultats["items"]}

    # --- filtres combinés id_type + niveau + annee ---
    reponse = await _recherche(
        client,
        enseignant["entetes"],
        q="ordinateurs",
        id_type=ids["types"]["COURS"],
        niveau=1,
        annee="2025-2026",
    )
    resultats = reponse.json()["resultats"]
    assert resultats["total"] == 1
    assert resultats["items"][0]["id"] == doc_archi["id"]
    reponse = await _recherche(
        client, enseignant["entetes"], q="ordinateurs", id_type=ids["types"]["TD"]
    )
    assert reponse.json()["resultats"]["total"] == 0

    # --- tri DATE vs PERTINENCE : le plus pertinent est le plus ANCIEN ---
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Docker et virtualisation — Docker, Docker"),
        files={"fichier": ("docker.pdf", _pdf_bytes(b"Docker Docker Docker"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_docker = reponse.json()  # deposé en PREMIER : le plus ancien, le plus pertinent
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Introduction aux conteneurs", description="Bases de Docker pour débuter"),
        files={"fichier": ("conteneurs.pdf", _pdf_bytes(b"conteneurs"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_conteneurs = reponse.json()  # deposé ensuite : plus récent, moins pertinent (1 occurrence)

    reponse = await _recherche(client, enseignant["entetes"], q="docker")
    ordre_pertinence = [i["id"] for i in reponse.json()["resultats"]["items"]]
    assert doc_docker["id"] in ordre_pertinence and doc_conteneurs["id"] in ordre_pertinence
    reponse = await _recherche(client, enseignant["entetes"], q="docker", tri="DATE")
    ordre_date = [i["id"] for i in reponse.json()["resultats"]["items"]]
    assert ordre_pertinence[0] == doc_docker["id"]  # PERTINENCE : ts_rank DESC
    assert ordre_date[0] == doc_conteneurs["id"]  # DATE : date_creation DESC

    # --- visibilité étudiant : EN_ATTENTE d'autrui et RESTREINT/FILIERE absents ---
    etudiant_b = await creer_compte(
        "24G00521", "24g00521@enspd-udo.cm", id_promotion=2, id_departement=2
    )
    reponse = await client.post(
        "/api/documents",
        headers=etudiant_b["entetes"],
        data=_donnees_depot(ids, titre="Depot EN ATTENTE de l'etudiant B", id_module=ids["modules"]["GL-BDA"]),
        files={"fichier": ("b.pdf", _pdf_bytes(b"attente"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Archive RESTREinte du staff", visibilite="RESTREINT"),
        files={"fichier": ("r.pdf", _pdf_bytes(b"restreint"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_restreint = reponse.json()

    reponse = await _recherche(client, etudiant["entetes"], q="attente")
    assert reponse.json()["resultats"]["total"] == 0  # EN_ATTENTE d'autrui : jamais
    reponse = await _recherche(client, etudiant["entetes"], q="restreinte")
    assert reponse.json()["resultats"]["total"] == 0  # RESTREINT du staff : jamais

    # --- ARCHIVE absent sauf include_archived=true (passage ARCHIVE en base) ---
    async with SessionLocale() as session:
        await session.execute(
            text("UPDATE document SET statut = 'ARCHIVE' WHERE id = :d"),
            {"d": doc_analyse["id"]},
        )
        await session.commit()  # SessionLocale ne committe pas implicitement
    reponse = await _recherche(client, enseignant["entetes"], q="vectorielle")
    assert reponse.json()["resultats"]["total"] == 0  # ARCHIVE exclu par defaut
    reponse = await _recherche(client, enseignant["entetes"], q="vectorielle", include_archived=True)
    assert doc_analyse["id"] in {i["id"] for i in reponse.json()["resultats"]["items"]}

    # --- q absent -> 422 VALIDATION_ERROR ; q vide -> 422 ; q trop long -> 422 ---
    reponse = await _recherche(client, enseignant["entetes"])
    corps = _assert_erreur_uniforme(reponse, 422)
    assert corps["code"] == "VALIDATION_ERROR"
    reponse = await _recherche(client, enseignant["entetes"], q="")
    assert reponse.status_code == 422
    reponse = await _recherche(client, enseignant["entetes"], q="x" * 201)
    assert reponse.status_code == 422

    # --- pagination ---
    reponse = await _recherche(
        client, enseignant["entetes"], q="docker", page=1, page_size=1
    )
    page = reponse.json()["resultats"]
    assert page["total"] == 2 and len(page["items"]) == 1

    # sans jeton -> 401 NON_AUTHENTIFIE
    reponse = await _recherche(client, {}, q="docker")
    corps = _assert_erreur_uniforme(reponse, 401)
    assert corps["code"] == "NON_AUTHENTIFIE"

    # document RESTREINT reste inaccessible par la fiche depuis la recherche d'un étudiant
    reponse = await client.get(f"/api/documents/{doc_restreint['id']}", headers=etudiant["entetes"])
    assert reponse.status_code == 403


# ------------------------------------------------------------------ cas f
async def test_f_ajout_version(client, creer_compte, creer_staff):
    from app.core.db import SessionLocale

    enseignant = await creer_compte("G133681", "g133681@enspd-udo.cm")
    enseignant_b = await creer_compte("G133682", "g133682@enspd-udo.cm")
    etudiant = await creer_compte(
        "24G00522", "24g00522@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, enseignant["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    moderateur = await creer_staff(
        "G130040", "g130040@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )

    contenu_a = _pdf_bytes(b"version 1 du cours")
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Cours multi-versions"),
        files={"fichier": ("v1.pdf", contenu_a, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()
    id_doc, id_v1 = doc["id"], doc["version"]["id"]

    # --- enseignant auteur : 201 v2 VALIDE + id_version_courante + journal ---
    contenu_b = _pdf_bytes(b"version 2 corrige et augmentee")
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("v2.pdf", contenu_b, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    v2 = reponse.json()
    assert set(v2.keys()) == set(doc.keys())  # MEME FORME que POST /documents
    assert v2["version"]["numero_version"] == 2
    assert v2["statut"] == "VALIDE"
    assert v2["version"]["id"] != id_v1
    assert v2["alerte_doublon"] is False

    fiche = (await client.get(f"/api/documents/{id_doc}", headers=enseignant["entetes"])).json()
    assert fiche["id_version_courante"] == v2["version"]["id"]
    assert [v["numero_version"] for v in fiche["versions"]] == [1, 2]

    async with SessionLocale() as session:
        journal = (await session.execute(
            text("SELECT details FROM journal_activite WHERE action = 'AJOUT_VERSION'")
        )).fetchall()
        assert len(journal) == 1
        assert journal[0][0]["id_document"] == id_doc
        assert journal[0][0]["numero_version"] == 2

        # search_vector REECRIT au moment de l'ajout de version — formule M8
        # (revue 2026-12-24) : texte_index = titre || description || CODE MODULE,
        # normalisé SANS accents (même fonction que le dépôt et la requête).
        from app.services.recherche import texte_index

        ligne = (await session.execute(
            text(
                "SELECT d.titre, d.description, m.code AS code_module "
                "FROM document d JOIN module m ON m.id = d.id_module "
                "WHERE d.id = :id_document"
            ),
            {"id_document": id_doc},
        )).one()
        attendu = texte_index(ligne.titre, ligne.description, ligne.code_module, None)
        aligne = (await session.execute(
            text(
                "SELECT search_vector::text = to_tsvector('french', :attendu)::text "
                "FROM document WHERE id = :id_document"
            ),
            {"attendu": attendu, "id_document": id_doc},
        )).scalar_one()
        assert aligne is True

    # --- même SHA-256 qu'une version EXISTANTE du même document -> 409 DOUBLON_VERSION ---
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("v2bis.pdf", contenu_b, "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 409)
    assert corps["code"] == "DOUBLON_VERSION"

    # --- même SHA-256 qu'un fichier d'un AUTRE document -> 201 + alerte_doublon=true ---
    contenu_c = _pdf_bytes(b"contenu partage avec un autre document")
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Autre document source"),
        files={"fichier": ("source.pdf", contenu_c, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("v3.pdf", contenu_c, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["alerte_doublon"] is True

    # --- non-auteur (enseignant different, modérateur) -> 403 ACCES_REFUSE ---
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant_b["entetes"],
        files={"fichier": ("intrusion.pdf", _pdf_bytes(b"intrusion"), "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "ACCES_REFUSE"
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=moderateur["entetes"],
        files={"fichier": ("intrusion.pdf", _pdf_bytes(b"intrusion"), "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "ACCES_REFUSE"

    # --- document inconnu -> 404 ---
    reponse = await client.post(
        "/api/documents/99999/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("v.pdf", contenu_a, "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"

    # --- 21 Mo -> 413 FICHIER_TROP_VOLUMINEUX ---
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("gros.pdf", os.urandom(21 * 1024 * 1024), "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 413)
    assert corps["code"] == "FICHIER_TROP_VOLUMINEUX"

    # --- MIME reel text/plain renomme .pdf -> 415 TYPE_NON_AUTORISE ---
    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("faux.pdf", b"texte brut, pas du PDF du tout", "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 415)
    assert corps["code"] == "TYPE_NON_AUTORISE"

    # --- étudiant auteur : v2 EN_ATTENTE + REAPPARITION dans la queue ---
    reponse = await client.post(
        "/api/documents",
        headers=etudiant["entetes"],
        data=_donnees_depot(
            ids, titre="Depot etudiant re-modere", id_module=ids["modules"]["GL-BDA"]
        ),
        files={"fichier": ("etud.pdf", _pdf_bytes(b"premiere version etudiant"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_etudiant = reponse.json()
    reponse = await client.post(
        f"/api/documents/{doc_etudiant['id']}/versions",
        headers=etudiant["entetes"],
        files={"fichier": ("etud2.pdf", _pdf_bytes(b"seconde version etudiant"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    v2_etudiant = reponse.json()
    assert v2_etudiant["statut"] == "EN_ATTENTE"  # re-moderation COMPLETE
    assert v2_etudiant["version"]["numero_version"] == 2

    fiche = (await client.get(f"/api/documents/{doc_etudiant['id']}", headers=etudiant["entetes"])).json()
    assert fiche["statut"] == "EN_ATTENTE"
    assert fiche["id_version_courante"] == v2_etudiant["version"]["id"]

    # le modérateur AXE GL revoit le document dans la queue, cible sur la v2
    reponse = await client.get("/api/moderation/queue", headers=moderateur["entetes"])
    items = {i["id"]: i for i in reponse.json()["items"]}
    assert doc_etudiant["id"] in items
    assert items[doc_etudiant["id"]]["id_version"] == v2_etudiant["version"]["id"]


# ------------------------------------------------------------------ cas g
async def test_g_rollback_version(client, creer_compte):
    from app.core.db import SessionLocale

    enseignant = await creer_compte("G133683", "g133683@enspd-udo.cm")
    enseignant_b = await creer_compte("G133684", "g133684@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])

    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Cours a restaurer"),
        files={"fichier": ("v1.pdf", _pdf_bytes(b"premiere version"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()
    id_doc, id_v1 = doc["id"], doc["version"]["id"]

    reponse = await client.post(
        f"/api/documents/{id_doc}/versions",
        headers=enseignant["entetes"],
        files={"fichier": ("v2.pdf", _pdf_bytes(b"seconde version"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    id_v2 = reponse.json()["version"]["id"]

    # --- rollback vers la v1 : 200 + corps exact ---
    reponse = await client.post(
        f"/api/documents/{id_doc}/rollback/{id_v1}", headers=enseignant["entetes"]
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert set(corps.keys()) == {"id_document", "id_version_courante", "numero_version", "statut_document"}
    assert corps["id_document"] == id_doc
    assert corps["id_version_courante"] == id_v1
    assert corps["numero_version"] == 1
    assert corps["statut_document"] == "VALIDE"  # statut de la version restaurée

    fiche = (await client.get(f"/api/documents/{id_doc}", headers=enseignant["entetes"])).json()
    assert fiche["id_version_courante"] == id_v1
    assert [v["id"] for v in fiche["versions"]] == [id_v1, id_v2]  # AUCUNE suppression

    async with SessionLocale() as session:
        journal = (await session.execute(
            text("SELECT details FROM journal_activite WHERE action = 'ROLLBACK_VERSION'")
        )).fetchall()
        assert len(journal) == 1
        assert journal[0][0]["id_document"] == id_doc
        assert journal[0][0]["id_version_courante"] == id_v1
        assert journal[0][0]["numero_version"] == 1

    # --- version d'un AUTRE document -> 404 INTROUVABLE ---
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Second document"),
        files={"fichier": ("autre.pdf", _pdf_bytes(b"autre document"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    id_autre = reponse.json()["id"]
    id_v_autre = reponse.json()["version"]["id"]

    reponse = await client.post(
        f"/api/documents/{id_doc}/rollback/{id_v_autre}", headers=enseignant["entetes"]
    )
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"
    # version inconnue -> 404 aussi
    reponse = await client.post(
        f"/api/documents/{id_doc}/rollback/99999", headers=enseignant["entetes"]
    )
    assert reponse.status_code == 404

    # --- non-auteur -> 403 ACCES_REFUSE ---
    reponse = await client.post(
        f"/api/documents/{id_doc}/rollback/{id_v2}", headers=enseignant_b["entetes"]
    )
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "ACCES_REFUSE"
