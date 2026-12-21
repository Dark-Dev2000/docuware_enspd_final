"""Tests Jalon 2 « Depot, Scan OCR & Explorateur » — cas a a h + OpenAPI.

LISTE EXPLICITE (consignes Jalon 2) :
  a. GET /referentiels avec jeton -> 200 (departements, filieres, axes, promotions, modules,
     types_documents, extensions) ; sans jeton -> 401 NON_AUTHENTIFIE.
  b. Upload ENSEIGNANT d'un vrai PDF (< 20 Mo) type COURS -> 201, VALIDE, IMPORT,
     badge ENSEIGNANT, version v1, hash 64 hex, alerte_doublon false, 1 entree journal_activite.
  c. Upload ETUDIANT -> 201, EN_ATTENTE, badge ETUDIANT.
  d. Re-upload du meme fichier (meme SHA-256) -> 201 + alerte_doublon true.
  e. Fichier de 21 Mo (bytes aleatoires) -> 413 FICHIER_TROP_VOLUMINEUX.
  f. JPEG reel renomme en .pdf -> 415 TYPE_NON_AUTORISE ; extension .exe -> 415.
  g. id_module inconnu -> 404 INTROUVABLE ; visibilite manquante -> 422 VALIDATION_ERROR.
  h. POST /documents/create avec contenu Markdown -> 201, origine CREATION, version .pdf
     generee (chemin existe sur disque, contenu %PDF).

Les 13 tests du Jalon 1 restent verts (test_auth.py) ; chaque erreur verifie le JSON uniforme.
"""
import os
import re
import struct
import zlib

from sqlalchemy import text

from test_auth import _assert_erreur_uniforme

BASE = "/api/documents"


# ------------------------------------------------------------------ fichiers de test
def _pdf_bytes(motif: bytes = b"GED ENSPD - document de test") -> bytes:
    """PDF minimal REELlement reconnu par libmagic (application/pdf)."""
    corps = b"BT /F1 12 Tf 72 720 Td (" + motif + b") Tj ET"
    return (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        + corps
        + b"\ntrailer<</Root 1 0 R>>\n%%EOF"
    )


def _jpeg_bytes() -> bytes:
    """JPEG minimal reconnu par libmagic (image/jpeg)."""
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 300
    )


def _png_bytes() -> bytes:
    """PNG 2x2 valide (image/png) construit avec la bibliotheque standard uniquement."""
    def chunk(type_chunk: bytes, donnees: bytes) -> bytes:
        return (
            struct.pack(">I", len(donnees))
            + type_chunk
            + donnees
            + struct.pack(">I", zlib.crc32(type_chunk + donnees) & 0xFFFFFFFF)
        )

    en_tete = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)  # 2x2, 8 bits, RGB
    pixels = (b"\x00\xff\x00\x00\x00\xff\x00\x00") * 2  # 2 lignes (filtre 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", en_tete)
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


# ------------------------------------------------------------------ outils
async def _referentiels(client, entetes: dict) -> dict:
    reponse = await client.get("/api/referentiels", headers=entetes)
    assert reponse.status_code == 200, reponse.text
    brut = reponse.json()
    return {
        "types": {t["code"]: t["id"] for t in brut["types_documents"]},
        "modules": {m["code"]: m["id"] for m in brut["modules"]},
        "promotions": {p["code"]: p["id"] for p in brut["promotions"]},
        "brut": brut,
    }


def _donnees_depot(ids: dict, **surcharge) -> dict:
    donnees = {
        "titre": "Chapitre 1 — Architecture des ordinateurs",
        "id_type": ids["types"]["COURS"],
        "id_module": ids["modules"]["TCO-ANAC"],
        "id_promotion": ids["promotions"]["PROMO-2025-2026-N1"],
        "visibilite": "PUBLIC",
    }
    donnees.update(surcharge)
    return donnees


# ------------------------------------------------------------------ cas a
async def test_a_referentiels_avec_et_sans_jeton(client, creer_compte):
    # sans jeton -> 401 NON_AUTHENTIFIE (JSON uniforme)
    reponse = await client.get("/api/referentiels")
    corps = _assert_erreur_uniforme(reponse, 401)
    assert corps["code"] == "NON_AUTHENTIFIE"

    compte = await creer_compte("24G00500", "24g00500@enspd-udo.cm")
    reponse = await client.get("/api/referentiels", headers=compte["entetes"])
    assert reponse.status_code == 200, reponse.text
    ref = reponse.json()

    assert set(ref.keys()) == {
        "departements",
        "filieres_tronc_commun",
        "promotions",
        "modules",
        "types_documents",
        "extensions",
    }
    assert len(ref["departements"]) == 10
    assert {f["code"] for f in ref["filieres_tronc_commun"]} == {"TCO", "SCO"}

    dept_git = next(d for d in ref["departements"] if d["code"] == "GIT")
    assert dept_git["filieres"], "la filiere GIT doit etre rattachee a son departement"
    filiere_git = dept_git["filieres"][0]
    assert filiere_git["axes"], "GIT se divise des la 3e annee : axes attendus"
    assert {a["niveau_debut_division"] for a in filiere_git["axes"]} == {3, 4}

    assert {t["code"] for t in ref["types_documents"]} == {
        "COURS", "TD", "TP", "ANCIEN_SUJET", "RAPPORT", "AUTRE",
    }
    cours = next(t for t in ref["types_documents"] if t["code"] == "COURS")
    assert set(cours["extensions"]) == {"pdf", "docx", "pptx"}
    autre = next(t for t in ref["types_documents"] if t["code"] == "AUTRE")
    assert set(autre["extensions"]) == {"pdf", "docx", "pptx", "jpg", "jpeg", "png", "txt", "md"}

    assert len(ref["promotions"]) == 5
    assert all(set(p.keys()) == {"id", "code", "libelle", "niveau", "annee_academique"} for p in ref["promotions"])
    assert len(ref["modules"]) >= 50  # 2 par tronc commun + 2 par axe du seed 0002
    assert all(set(m.keys()) == {"id", "code", "nom", "id_filiere", "id_axe"} for m in ref["modules"])
    assert len(ref["extensions"]) == 8
    assert all(set(e.keys()) == {"id", "extension", "mime"} for e in ref["extensions"])


# ------------------------------------------------------------------ cas b
async def test_b_depot_enseignant_pdf_cours_valide(client, creer_compte):
    compte = await creer_compte("G133660", "g133660@enspd-udo.cm")
    ids = await _referentiels(client, compte["entetes"])
    contenu = _pdf_bytes()

    reponse = await client.post(
        BASE,
        headers=compte["entetes"],
        data=_donnees_depot(ids, description="Cours du semestre 1"),
        files={"fichier": ("cours.pdf", contenu, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()

    assert doc["statut"] == "VALIDE"  # publication directe ENSEIGNANT
    assert doc["origine"] == "IMPORT"
    assert doc["badge_source"] == "ENSEIGNANT"
    assert doc["visibilite"] == "PUBLIC"
    assert doc["annee_academique"] == "2025-2026"  # derivee de la promotion
    assert doc["alerte_doublon"] is False
    assert doc["type"]["code"] == "COURS"
    assert doc["module"]["code"] == "TCO-ANAC"
    assert doc["promotion"]["niveau"] == 1
    assert doc["auteur"]["role"] == "ENSEIGNANT"

    version = doc["version"]
    assert version["numero_version"] == 1
    assert re.fullmatch(r"[0-9a-f]{64}", version["hash_sha256"])  # 64 hex
    assert version["nom_original"] == "cours.pdf"
    assert version["taille_octets"] == len(contenu)

    # UNE entree journal_activite (tracabilite obligatoire des depots VALIDE)
    from app.core.db import SessionLocale

    async with SessionLocale() as session:
        lignes = (await session.execute(
            text("SELECT action, details FROM journal_activite")
        )).all()
    depot = [l for l in lignes if l.action == "DEPOT_DOCUMENT"]
    assert len(depot) == 1
    details = depot[0].details
    assert details["id_document"] == doc["id"]
    assert details["id_version"] == version["id"]
    assert details["statut"] == "VALIDE"
    assert details["visibilite"] == "PUBLIC"
    assert details["origine"] == "IMPORT"


# ------------------------------------------------------------------ cas c
async def test_c_depot_etudiant_en_attente(client, creer_compte):
    compte = await creer_compte(
        "24G00501", "24g00501@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, compte["entetes"])

    reponse = await client.post(
        BASE,
        headers=compte["entetes"],
        data=_donnees_depot(ids),
        files={"fichier": ("cours-etudiant.pdf", _pdf_bytes(b"depot etudiant"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()
    assert doc["statut"] == "EN_ATTENTE"  # un etudiant ne publie jamais directement
    assert doc["badge_source"] == "ETUDIANT"
    assert doc["alerte_doublon"] is False

    # aucun journal : le journal obligatoire concerne les depots directs VALIDE
    from app.core.db import SessionLocale

    async with SessionLocale() as session:
        nb = (await session.execute(text("SELECT count(*) FROM journal_activite"))).scalar()
    assert nb == 0


# ------------------------------------------------------------------ cas d
async def test_d_reupload_doublon_alerte(client, creer_compte):
    enseignant = await creer_compte("G133661", "g133661@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])
    contenu = _pdf_bytes(b"contenu identique pour les deux depots")

    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Premier depot"),
        files={"fichier": ("original.pdf", contenu, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["alerte_doublon"] is False

    # re-upload du MEME fichier (meme SHA-256) -> 201 + alerte_doublon=true (pas une erreur)
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, titre="Second depot identique"),
        files={"fichier": ("copie.pdf", contenu, "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()
    assert doc["alerte_doublon"] is True
    assert doc["titre"] == "Second depot identique"


# ------------------------------------------------------------------ cas e
async def test_e_fichier_21_mo_413(client, creer_compte):
    enseignant = await creer_compte("G133662", "g133662@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])
    gros = os.urandom(21 * 1024 * 1024)  # 21 Mo de bytes aleatoires (en memoire)

    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids),
        files={"fichier": ("gros.pdf", gros, "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 413)
    assert corps["code"] == "FICHIER_TROP_VOLUMINEUX"
    assert corps["details"]["taille_max_octets"] == 20 * 1024 * 1024


# ------------------------------------------------------------------ cas f
async def test_f_mime_incoherent_et_exe_415(client, creer_compte):
    enseignant = await creer_compte("G133663", "g133663@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])

    # JPEG reel renomme en .pdf : MIME reel image/jpeg != extension declaree pdf -> 415
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids),
        files={"fichier": ("photo.pdf", _jpeg_bytes(), "application/pdf")},
    )
    corps = _assert_erreur_uniforme(reponse, 415)
    assert corps["code"] == "TYPE_NON_AUTORISE"
    assert corps["details"]["mime_detecte"] == "image/jpeg"

    # extension .exe : absente du referentiel (aucune regle type <-> extension) -> 415
    exe = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00" + b"\x00" * 200
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids),
        files={"fichier": ("programme.exe", exe, "application/octet-stream")},
    )
    corps = _assert_erreur_uniforme(reponse, 415)
    assert corps["code"] == "TYPE_NON_AUTORISE"

    # couple type <-> extension non autorise : ANCIEN_SUJET n'accepte que pdf -> 415
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(
            ids,
            titre="Sujet d'examen",
            id_type=ids["types"]["ANCIEN_SUJET"],
        ),
        files={"fichier": ("sujet.docx", _pdf_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    corps = _assert_erreur_uniforme(reponse, 415)
    assert corps["code"] == "TYPE_NON_AUTORISE"
    assert corps["details"]["extensions_autorisees"] == ["pdf"]


# ------------------------------------------------------------------ cas g
async def test_g_ids_inconnus_et_visibilite_manquante(client, creer_compte):
    enseignant = await creer_compte("G133664", "g133664@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])
    fichier = {"fichier": ("cours.pdf", _pdf_bytes(), "application/pdf")}

    # id_module inconnu -> 404 INTROUVABLE
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, id_module=99999),
        files=fichier,
    )
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"
    assert corps["details"]["champ"] == "id_module"

    # id_type inconnu -> 404 INTROUVABLE
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, id_type=99999),
        files=fichier,
    )
    corps = _assert_erreur_uniforme(reponse, 404)
    assert corps["code"] == "INTROUVABLE"

    # visibilite manquante -> 422 VALIDATION_ERROR
    donnees = _donnees_depot(ids)
    del donnees["visibilite"]
    reponse = await client.post(BASE, headers=enseignant["entetes"], data=donnees, files=fichier)
    corps = _assert_erreur_uniforme(reponse, 422)
    assert corps["code"] == "VALIDATION_ERROR"

    # visibilite invalide -> 422 VALIDATION_ERROR
    reponse = await client.post(
        BASE,
        headers=enseignant["entetes"],
        data=_donnees_depot(ids, visibilite="INCONNU"),
        files=fichier,
    )
    corps = _assert_erreur_uniforme(reponse, 422)
    assert corps["code"] == "VALIDATION_ERROR"


# ------------------------------------------------------------------ cas h
async def test_h_creation_directe_markdown_pdf(client, creer_compte):
    enseignant = await creer_compte("G133665", "g133665@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])

    payload = {
        "titre": "Plan de cours — GL",
        "description": "Plan du semestre",
        "contenu": (
            "# Plan de cours\n\n## Semaine 1\n- Introduction au genie logiciel\n"
            "- Cycle en V et methodes agiles\n\n**Lecture obligatoire** avant la premiere seance.\n"
        ),
        "id_type": ids["types"]["COURS"],
        "id_module": ids["modules"]["GL-UML"],
        "id_promotion": ids["promotions"]["PROMO-2025-2026-N1"],
        "visibilite": "PUBLIC",
        "commentaire": "Genere depuis Markdown",
    }
    reponse = await client.post(f"{BASE}/create", headers=enseignant["entetes"], json=payload)
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()

    assert doc["origine"] == "CREATION"
    assert doc["statut"] == "VALIDE"
    assert doc["badge_source"] == "ENSEIGNANT"
    assert doc["alerte_doublon"] is False
    assert doc["version"]["numero_version"] == 1
    assert doc["version"]["nom_original"].endswith(".pdf")

    # le fichier .pdf genere existe sur le stockage (chemin UUID, jamais le nom original)
    from app.core.config import get_settings
    from app.core.db import SessionLocale
    from app.services.storage import chemin_absolu

    async with SessionLocale() as session:
        chemin_relatif = (await session.execute(
            text("SELECT chemin_fichier FROM version_document WHERE id = :id"),
            {"id": doc["version"]["id"]},
        )).scalar_one()
    chemin = chemin_absolu(chemin_relatif)
    assert chemin.is_file(), f"le fichier genere doit exister : {chemin}"
    assert chemin.name.endswith(".pdf")
    assert chemin.name != doc["version"]["nom_original"]  # UUID, pas le nom original
    assert chemin.read_bytes()[:5] == b"%PDF-"
    assert doc["version"]["taille_octets"] == chemin.stat().st_size

    # meme journee : un etudiant peut aussi creer (statut EN_ATTENTE)
    etudiant = await creer_compte(
        "24G00502", "24g00502@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    payload_etudiant = dict(payload)
    payload_etudiant.update({"titre": "Notes de lecture", "visibilite": "PROMOTION"})
    reponse = await client.post(f"{BASE}/create", headers=etudiant["entetes"], json=payload_etudiant)
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["statut"] == "EN_ATTENTE"


# ------------------------------------------------------------------ OpenAPI
async def test_openapi_documente_les_8_nouvelles_routes(client):
    reponse = await client.get("/openapi.json")
    assert reponse.status_code == 200
    openapi = reponse.json()
    chemins = openapi["paths"]

    attendues = {
        "/api/referentiels": ["get"],
        "/api/documents": ["post"],
        "/api/documents/create": ["post"],
        "/api/documents/explorer": ["get"],
        "/api/documents/{id_document}": ["get"],
        "/api/ocr/scan": ["post"],
        "/api/ocr/status/{document_id}": ["get"],
        "/api/versions/{id_version}/download": ["get"],
    }
    for chemin, methodes in attendues.items():
        assert chemin in chemins, f"chemin manquant dans OpenAPI : {chemin}"
        for methode in methodes:
            assert methode in chemins[chemin], f"{methode.upper()} manquante sur {chemin}"

    # le depot multipart est bien documente en multipart/form-data
    depot = chemins["/api/documents"]["post"]
    assert "multipart/form-data" in depot.get("requestBody", {}).get("content", {})

    # corps JSON EXACT de /documents/create (extra="forbid")
    schemas = openapi["components"]["schemas"]
    assert "CreationDirecteRequest" in schemas
    assert set(schemas["CreationDirecteRequest"]["properties"].keys()) == {
        "titre", "description", "contenu", "id_type", "id_module", "id_promotion",
        "id_axe", "visibilite", "commentaire",
    }
    assert set(schemas["CreationDirecteRequest"].get("required", [])) == {
        "titre", "contenu", "id_type", "id_module", "id_promotion", "visibilite",
    }
