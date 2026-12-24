"""Tests Jalon 2 — OCR asynchrone (i, l) et explorateur / visibilite (j, k).

  i. POST /ocr/scan (1 PNG, etudiant) -> 202 TRAITEMENT_OCR + document_id/job_id ;
     GET /ocr/status immediat -> TRAITEMENT_OCR progression < 100 ; apres passage du
     worker (MOCK) -> PRET, texte_ocr non vide, document passe EN_ATTENTE (etudiant) ;
     refaire avec un enseignant -> VALIDE.
  j. GET /versions/{id}/download -> 200 (octets identiques) ; ?inline=true -> Content-Disposition
     inline ; document RESTREINT d'autrui en etudiant -> 403 ACCES_REFUSE (fiche ET download).
  k. Explorer : compteurs + liste pour enseignant (tout) vs etudiant (PUBLIC + sa promotion
     + les siens seulement ; EN_ATTENTE et TRAITEMENT_OCR d'autrui absents, RESTREINT/FILIERE non autorises).
  l. OCR en echec (moteur indisponible) -> job ECHEC, GET /ocr/status -> ECHEC +
     message_erreur, l'API reste operationnelle.

Chaque erreur verifie le corps JSON uniforme {"code", "message", "details"}.
"""
import re
import zipfile

from sqlalchemy import text

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _png_bytes, _referentiels

OCR = "/api/ocr"
EXPLORER = "/api/documents/explorer"


async def _statut(client, entetes: dict, document_id: int) -> dict:
    reponse = await client.get(f"{OCR}/status/{document_id}", headers=entetes)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


# ------------------------------------------------------------------ cas i
async def test_i_scan_ocr_flux_complet(client, creer_compte):
    from app.core.db import SessionLocale
    from app.services.storage import chemin_absolu
    from app.tasks.ocr_worker import traiter_jobs_disponibles

    etudiant = await creer_compte(
        "24G00503", "24g00503@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    png = _png_bytes()
    donnees = _donnees_depot(
        ids,
        titre="Notes de cours scannées",
        id_type=ids["types"]["AUTRE"],
        id_module=ids["modules"]["TCO-MATH"],
    )

    reponse = await client.post(
        f"{OCR}/scan",
        headers=etudiant["entetes"],
        data=donnees,
        files=[("images", ("page1.png", png, "image/png"))],
    )
    assert reponse.status_code == 202, reponse.text  # JAMAIS de traitement OCR synchrone
    scan = reponse.json()
    assert set(scan.keys()) == {"document_id", "job_id", "statut", "progression"}
    assert scan["statut"] == "TRAITEMENT_OCR"
    assert scan["progression"] == 0
    assert scan["document_id"] > 0 and scan["job_id"] > 0

    # statut IMMEDIAT : toujours TRAITEMENT_OCR, progression < 100
    statut = await _statut(client, etudiant["entetes"], scan["document_id"])
    assert statut["statut"] == "TRAITEMENT_OCR"
    assert statut["progression"] < 100
    assert statut["statut_document"] == "TRAITEMENT_OCR"
    assert statut["message_erreur"] is None

    # attente du worker (moteur MOCK) : une iteration reelle de la boucle du worker
    assert await traiter_jobs_disponibles() == 1

    statut = await _statut(client, etudiant["entetes"], scan["document_id"])
    assert statut["statut"] == "PRET"
    assert statut["progression"] == 100
    assert statut["statut_document"] == "EN_ATTENTE"  # conclusion pour un ETUDIANT
    assert statut["message_erreur"] is None

    # fiche : texte_ocr non vide + PDF recherchable remplace l'archive des pages
    reponse = await client.get(f"/api/documents/{scan['document_id']}", headers=etudiant["entetes"])
    assert reponse.status_code == 200, reponse.text
    fiche = reponse.json()
    assert fiche["statut"] == "EN_ATTENTE"
    assert fiche["origine"] == "SCAN"
    assert len(fiche["versions"]) == 1
    v1 = fiche["versions"][0]
    assert v1["statut"] == "EN_ATTENTE"

    async with SessionLocale() as session:
        ligne = (await session.execute(
            text(
                "SELECT v.texte_ocr, v.chemin_fichier, v.nom_original "
                "FROM version_document v WHERE v.id = :id"
            ),
            {"id": v1["id"]},
        )).one()
    texte_ocr, chemin_relatif, nom_original = ligne
    assert texte_ocr and len(texte_ocr) > 50  # texte factice non vide
    assert chemin_relatif.endswith(".pdf")  # l'archive zip a ete remplacee par le PDF
    assert chemin_absolu(chemin_relatif).read_bytes()[:5] == b"%PDF-"
    assert nom_original.endswith(".pdf")

    # --- refaire avec un ENSEIGNANT -> VALIDE ---
    enseignant = await creer_compte("G133666", "g133666@enspd-udo.cm")
    reponse = await client.post(
        f"{OCR}/scan",
        headers=enseignant["entetes"],
        data=_donnees_depot(
            ids,
            titre="Poly scanné enseignant",
            id_type=ids["types"]["COURS"],
            id_module=ids["modules"]["TCO-MATH"],
        ),
        files=[("images", ("cours-1.png", png, "image/png"))],
    )
    assert reponse.status_code == 202, reponse.text
    scan_enseignant = reponse.json()
    assert await traiter_jobs_disponibles() == 1

    statut = await _statut(client, enseignant["entetes"], scan_enseignant["document_id"])
    assert statut["statut"] == "PRET"
    assert statut["statut_document"] == "VALIDE"  # conclusion pour un ENSEIGNANT

    # apres traitement, le document n'est plus TRAITEMENT_OCR -> il passe VALIDE pour l'enseignant
    reponse = await client.get(EXPLORER, headers=enseignant["entetes"])
    assert reponse.status_code == 200
    assert reponse.json()["documents"]["total"] == 2


# ------------------------------------------------------------------ cas j
async def test_j_download_et_controle_acces_restreint(client, creer_compte):
    enseignant = await creer_compte("G133667", "g133667@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])
    contenu = _pdf_bytes(b"contenu telechargeable identique")

    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Cours public telechargeable"),
        files={"fichier": ("public.pdf", contenu, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_public = reponse.json()
    id_version = doc_public["version"]["id"]

    # octets IDENTIQUES a l'upload
    reponse = await client.get(f"/api/versions/{id_version}/download", headers=enseignant["entetes"])
    assert reponse.status_code == 200, reponse.text
    assert reponse.content == contenu
    assert "attachment" in reponse.headers["content-disposition"]
    assert reponse.headers["content-type"].startswith("application/pdf")
    # nom servi = titre du document + extension reelle (filename* UTF-8, espaces -> %20)
    assert "Cours%20public%20telechargeable.pdf" in reponse.headers["content-disposition"]

    # ?inline=true -> Content-Disposition inline (apercu PDF navigateur)
    reponse = await client.get(
        f"/api/versions/{id_version}/download?inline=true", headers=enseignant["entetes"]
    )
    assert reponse.status_code == 200
    assert reponse.headers["content-disposition"].startswith("inline")

    # version inconnue -> 404 INTROUVABLE
    reponse = await client.get("/api/versions/99999/download", headers=enseignant["entetes"])
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"

    # document RESTREINT d'autrui : un ETUDIANT n'y accede ni par la fiche ni par le download
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Archives internes restreintes", visibilite="RESTREINT"),
        files={"fichier": ("restreint.pdf", _pdf_bytes(b"restreint"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_restreint = reponse.json()

    etudiant = await creer_compte(
        "24G00504", "24g00504@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    reponse = await client.get(
        f"/api/documents/{doc_restreint['id']}", headers=etudiant["entetes"]
    )
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "ACCES_REFUSE"

    reponse = await client.get(
        f"/api/versions/{doc_restreint['version']['id']}/download", headers=etudiant["entetes"]
    )
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "ACCES_REFUSE"

    # l'auteur, lui, telecharge son document RESTREINT
    reponse = await client.get(
        f"/api/versions/{doc_restreint['version']['id']}/download", headers=enseignant["entetes"]
    )
    assert reponse.status_code == 200


# ------------------------------------------------------------------ cas k
async def test_k_explorer_visibilite_enseignant_vs_etudiant(client, creer_compte):
    enseignant = await creer_compte("G133668", "g133668@enspd-udo.cm")
    etudiant_a = await creer_compte(
        "24G00505", "24g00505@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    etudiant_b = await creer_compte(
        "24G00506", "24g00506@enspd-udo.cm", id_promotion=2, id_departement=2
    )
    ids = await _referentiels(client, enseignant["entetes"])

    async def _depot(entetes, titre, visibilite, **surcharge):
        reponse = await client.post(
            "/api/documents",
            headers=entetes,
            data=_donnees_depot(ids, titre=titre, visibilite=visibilite, **surcharge),
            files={"fichier": (f"{titre}.pdf", _pdf_bytes(titre.encode()), "application/pdf")},
        )
        assert reponse.status_code == 201, reponse.text
        return reponse.json()

    # depots de l'enseignant (tous VALIDE, publication directe)
    titre_public = "Doc PUBLIC de l'enseignant"
    titre_restreint = "Doc RESTREINT de l'enseignant"
    titre_filiere = "Doc FILIERE de l'enseignant"
    titre_promo1 = "Doc PROMOTION niveau 1"
    titre_departement = "Doc DEPARTEMENT GIT"
    doc_public = await _depot(enseignant["entetes"], titre_public, "PUBLIC")
    await _depot(enseignant["entetes"], titre_restreint, "RESTREINT")
    await _depot(enseignant["entetes"], titre_filiere, "FILIERE")
    await _depot(
        enseignant["entetes"],
        titre_promo1,
        "PROMOTION",
        id_promotion=ids["promotions"]["PROMO-2025-2026-N1"],
    )
    # DEPARTEMENT : module GL-BDA -> axe GL -> filiere GIT -> departement GIT (id 1)
    await _depot(
        enseignant["entetes"],
        titre_departement,
        "DEPARTEMENT",
        id_module=ids["modules"]["GL-BDA"],
    )

    # depots des etudiants (tous EN_ATTENTE)
    titre_a = "Depot de l'etudiant A (PROMOTION)"
    titre_b = "Depot de l'etudiant B (PUBLIC)"
    await _depot(etudiant_a["entetes"], titre_a, "PROMOTION")
    await _depot(etudiant_b["entetes"], titre_b, "PUBLIC")

    # --- ENSEIGNANT : tout voir + compteurs coherents ---
    reponse = await client.get(EXPLORER, headers=enseignant["entetes"])
    assert reponse.status_code == 200, reponse.text
    vue_enseignant = reponse.json()
    assert vue_enseignant["documents"]["total"] == 7
    titres_enseignant = {i["titre"] for i in vue_enseignant["documents"]["items"]}
    assert {titre_public, titre_restreint, titre_filiere, titre_promo1, titre_departement, titre_a, titre_b} == titres_enseignant
    assert set(vue_enseignant["compteurs"].keys()) == {"departements", "filieres", "axes", "promotions"}
    assert sum(c["nb"] for c in vue_enseignant["compteurs"]["promotions"]) == 7
    assert all(set(c.keys()) == {"id", "code", "nom", "nb"} for c in vue_enseignant["compteurs"]["departements"])
    assert all(
        set(c.keys()) == {"id", "libelle", "niveau", "annee_academique", "nb"}
        for c in vue_enseignant["compteurs"]["promotions"]
    )

    # --- ETUDIANT A : PUBLIC + sa promotion (n1) + son departement (GIT) + les siens ---
    reponse = await client.get(EXPLORER, headers=etudiant_a["entetes"])
    assert reponse.status_code == 200
    vue_a = reponse.json()
    titres_a = {i["titre"] for i in vue_a["documents"]["items"]}
    # visibles
    assert titre_public in titres_a       # PUBLIC VALIDE
    assert titre_promo1 in titres_a       # PROMOTION de sa promotion
    assert titre_departement in titres_a  # DEPARTEMENT de son departement (GIT)
    assert titre_a in titres_a            # son propre depot (EN_ATTENTE)
    # jamais visibles
    assert titre_restreint not in titres_a  # RESTREINT d'autrui
    assert titre_filiere not in titres_a    # FILIERE reserve au staff au Jalon 2
    assert titre_b not in titres_a          # EN_ATTENTE d'un autre utilisateur
    assert vue_a["documents"]["total"] == 4

    # l'EN_ATTENTE de l'etudiant B porte bien le statut cache pour A mais est visible pour B
    reponse = await client.get(EXPLORER, headers=etudiant_b["entetes"])
    titres_b = {i["titre"] for i in reponse.json()["documents"]["items"]}
    assert titre_b in titres_b
    assert titre_a not in titres_b

    # --- pagination + filtre ---
    reponse = await client.get(
        f"{EXPLORER}?page=1&page_size=2", headers=enseignant["entetes"]
    )
    page = reponse.json()["documents"]
    assert page["total"] == 7 and len(page["items"]) == 2 and page["page"] == 1 and page["page_size"] == 2

    reponse = await client.get(
        f"{EXPLORER}?id_module={ids['modules']['GL-BDA']}", headers=enseignant["entetes"]
    )
    corps = reponse.json()
    assert corps["documents"]["total"] == 1
    assert corps["documents"]["items"][0]["titre"] == titre_departement

    # filtre departement : le document DEPARTEMENT est rattache au departement GIT (via axe GL)
    dept_git = next(
        d for d in vue_enseignant["compteurs"]["departements"] if d["code"] == "GIT"
    )
    assert dept_git["nb"] == 1
    reponse = await client.get(
        f"{EXPLORER}?id_departement={dept_git['id']}", headers=enseignant["entetes"]
    )
    assert reponse.json()["documents"]["total"] == 1

    # page_size borne : max 100
    reponse = await client.get(f"{EXPLORER}?page_size=101", headers=enseignant["entetes"])
    corps = _assert_erreur_uniforme(reponse, 422)
    assert corps["code"] == "VALIDATION_ERROR"


# ------------------------------------------------------------------ cas l
async def test_l_ocr_echec_api_reste_operationnelle(client, creer_compte, monkeypatch):
    from app.core.config import get_settings
    from app.tasks.ocr_worker import traiter_jobs_disponibles

    # moteur PADDLE : le moteur est rendu INDISPONIBLE de façon déterministe
    # (simulation des extras OCR absents). L'ancienne méthode — s'appuyer sur
    # l'absence réelle du paquet paddleocr — cassait dès que les extras sont
    # installés (l'environnement réel installe ".[ocr]") : le job réussissait
    # au lieu d'échouer. La simulation garde l'intention du cas L intacte.
    reglages = get_settings()
    monkeypatch.setattr(reglages, "ocr_engine", "PADDLE")
    from app.services import ocr_service

    def _moteur_indisponible(*args, **kwargs):
        raise ocr_service.ErreurMoteurOcr(
            "PaddleOCR est indisponible : installez les extras OCR (simulation)."
        )

    monkeypatch.setattr(ocr_service, "_initialiser_moteur", _moteur_indisponible)

    etudiant = await creer_compte(
        "24G00507", "24g00507@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    reponse = await client.post(
        f"{OCR}/scan",
        headers=etudiant["entetes"],
        data=_donnees_depot(ids, titre="Scan voue a l'echec", id_type=ids["types"]["AUTRE"]),
        files=[("images", ("page1.png", _png_bytes(), "image/png"))],
    )
    assert reponse.status_code == 202, reponse.text
    scan = reponse.json()

    # le worker tourne, le moteur echoue, le job passe ECHEC — sans exception non geree
    assert await traiter_jobs_disponibles() == 1

    statut = await _statut(client, etudiant["entetes"], scan["document_id"])
    assert statut["statut"] == "ECHEC"
    assert statut["progression"] < 100
    # B2 (revue 2026-12-24) : le document NE reste PAS bloqué en TRAITEMENT_OCR —
    # il repart EN_ATTENTE pour être modéré / re-scanné par l'auteur.
    assert statut["statut_document"] == "EN_ATTENTE"
    assert statut["message_erreur"], "message_erreur doit expliquer l'echec"
    assert "PaddleOCR" in statut["message_erreur"]

    # le RESTE de l'API n'est JAMAIS impacte
    reponse = await client.get("/api/referentiels", headers=etudiant["entetes"])
    assert reponse.status_code == 200
    reponse = await client.get(EXPLORER, headers=etudiant["entetes"])
    assert reponse.status_code == 200
    vue = reponse.json()
    assert vue["documents"]["total"] == 1  # son propre document reste visible pour lui (auteur)
    # B2 (revue 2026-12-24) : le document a quitté TRAITEMENT_OCR -> plus de progression OCR
    assert vue["documents"]["items"][0]["progression_ocr"] is None

    # depot classique toujours operationnel apres l'echec OCR
    reponse = await client.post(
        "/api/documents",
        headers=etudiant["entetes"],
        data=_donnees_depot(ids, titre="Depot apres echec OCR"),
        files={"fichier": ("cours.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["statut"] == "EN_ATTENTE"
