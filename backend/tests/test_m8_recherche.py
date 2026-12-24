"""Lot D (revue 2026-12-24) — M8 : recherche plein texte. Reproduction AVANT correctif.

M8 (majeur, constat [LOCAL] + [LECTURE] du rapport du testeur) :
- « reseaux » ne trouve PAS « Réseaux » : l'index et la requête gardent les accents
  (config french de PostgreSQL sans unaccent — indisponible dans l'installation
  portable). Correctif : normalisation NFKD des accents des DEUX côtés (index et
  requête) ;
- pas de mot PARTIEL : websearch_to_tsquery ne fait pas de préfixe. Correctif :
  to_tsquery avec suffixe :* par token nettoyé ;
- le CODE du module n'est pas indexé (« GL-BDA » introuvable). Correctif : code module
  ajouté au texte indexé (dépôt, création, OCR + migration 0006) ;
- filtres AUTEUR et DATES absents de GET /documents/search (constat LECTURE, arbitré
  « API + UI »). Correctif : paramètres auteur (matricule/nom/prénom ILIKE),
  date_debut, date_fin.

Base de test uniquement (ged_enspd_test).
"""
import io

import pytest

MOT_DE_PASSE = "MotDePasse#2026"


def _pdf_petit() -> io.BytesIO:
    # plus petit PDF accepté par le dépôt (1 page blanche minimaliste)
    contenu = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF\n"
    )
    return io.BytesIO(contenu)


def _creer_tache(creer_compte, creer_staff, referentiels):
    async def _creer():
        admin = await creer_staff("99A00010", "admin.m8@enspd-udo.cm", role="ADMINISTRATEUR")
        enseignant = await creer_compte("G133750", "enseignant.m8@enspd-udo.cm")
        return admin, enseignant

    return _creer


@pytest.mark.asyncio
async def test_m8_reseaux_sans_accent_trouve_reseaux(client, creer_compte, creer_staff):
    """« reseaux » (sans accent, saisie rapide) doit trouver le document « Réseaux »."""
    admin = await creer_staff("99A00011", "admin.m8b@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133751", "enseignant.m8b@enspd-udo.cm")

    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    depot = {
        "titre": "Cours Réseaux informatiques — Introduction",
        "description": "Couche transport et adressage IP",
        "id_type": 1,
        "id_module": module["id"],
        "id_promotion": 1,
        "id_axe": None,
        "visibilite": "PUBLIC",
    }
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=depot,
        files={"fichier": ("reseau.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 201, r.text
    assert r.json()["statut"] == "VALIDE"  # publication directe enseignant

    # LE DEFECT (avant correctif) : 0 résultat.
    r = await client.get("/api/documents/search", params={"q": "reseaux"}, headers=admin["entetes"])
    assert r.status_code == 200
    titres = [item["titre"] for item in r.json()["resultats"]["items"]]
    assert any("Réseaux" in t for t in titres), (
        f"M8 reproduit : « reseaux » ne trouve pas « Réseaux informatiques » ({titres})."
    )

    # contrôles : accent exact et MAJUSCULES trouvent aussi
    for requete in ("Réseaux", "RESEAUX", "réseaux"):
        r = await client.get(
            "/api/documents/search", params={"q": requete}, headers=admin["entetes"]
        )
        titres = [item["titre"] for item in r.json()["resultats"]["items"]]
        assert any("Réseaux" in t for t in titres), f"Requête {requete!r} -> {titres}"


@pytest.mark.asyncio
async def test_m8_prefixe_partiel_trouve(client, creer_compte, creer_staff):
    """Un préfixe de mot (« resea », « intro ») doit trouver le titre complet."""
    admin = await creer_staff("99A00012", "admin.m8c@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133752", "enseignant.m8c@enspd-udo.cm")

    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))
    depot = {
        "titre": "Chapitre 1 — Introduction aux Réseaux",
        "description": None,
        "id_type": 1,
        "id_module": module["id"],
        "id_promotion": 1,
        "id_axe": None,
        "visibilite": "PUBLIC",
    }
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={k: (v if v is not None else "") for k, v in depot.items()},
        files={"fichier": ("intro.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 201, r.text

    r = await client.get("/api/documents/search", params={"q": "resea"}, headers=admin["entetes"])
    titres = [item["titre"] for item in r.json()["resultats"]["items"]]
    assert any("Introduction aux Réseaux" in t for t in titres), (
        f"M8 reproduit : pas de recherche par mot partiel (« resea ») -> {titres}."
    )


@pytest.mark.asyncio
async def test_m8_code_module_indexe(client, creer_compte, creer_staff):
    """Rechercher un CODE DE MODULE (ex. GL-BDA) doit trouver ses documents."""
    admin = await creer_staff("99A00013", "admin.m8d@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133753", "enseignant.m8d@enspd-udo.cm")

    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    module = next(m for m in refs["modules"] if m["code"] == "GL-BDA")
    assert module is not None, "Seed attendu : module GL-BDA"
    depot = {
        "titre": "TP Bases de données réparties",
        "description": None,
        "id_type": 1,
        "id_module": module["id"],
        "id_promotion": 1,
        "id_axe": None,
        "visibilite": "PUBLIC",
    }
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={k: (v if v is not None else "") for k, v in depot.items()},
        files={"fichier": ("tp.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 201, r.text

    # LE DEFECT (avant correctif) : le code module n'est pas dans l'index -> 0 résultat.
    r = await client.get("/api/documents/search", params={"q": "GL-BDA"}, headers=admin["entetes"])
    titres = [item["titre"] for item in r.json()["resultats"]["items"]]
    assert any("Bases de données réparties" in t for t in titres), (
        f"M8 reproduit : le code module n'est pas indexé ({titres})."
    )


@pytest.mark.asyncio
async def test_m8_filtre_auteur_et_dates(client, creer_compte, creer_staff):
    """Filtres auteur (matricule/nom ILIKE) + date_debut/date_fin sur la recherche."""
    admin = await creer_staff("99A00014", "admin.m8e@enspd-udo.cm", role="ADMINISTRATEUR")
    prof_a = await creer_compte("G133754", "prof.a.m8@enspd-udo.cm")
    prof_b = await creer_compte("G133755", "prof.b.m8@enspd-udo.cm")

    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    async def _depot(enseignant, titre):
        r = await client.post(
            "/api/documents",
            headers=enseignant["entetes"],
            data={
                "titre": titre,
                "description": "",
                "id_type": 1,
                "id_module": module["id"],
                "id_promotion": 1,
                "id_axe": None,
                "visibilite": "PUBLIC",
            },
            files={"fichier": ("f.pdf", _pdf_petit(), "application/pdf")},
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    await _depot(prof_a, "Algorithme distribuée de A")
    await _depot(prof_b, "Algorithme distribuée de B")

    # LE DEFECT (avant correctif) : le filtre auteur n'existe pas (param ignoré ->
    # les DEUX résultats reviennent quel que soit l'auteur demandé).
    r = await client.get(
        "/api/documents/search",
        params={"q": "Algorithme", "auteur": "G133754"},
        headers=admin["entetes"],
    )
    titres = [item["titre"] for item in r.json()["resultats"]["items"]]
    assert titres == ["Algorithme distribuée de A"], (
        f"M8 reproduit : le filtre auteur n'est pas appliqué ({titres})."
    )

    # filtre par nom de l'auteur (ILIKE insensible à la casse)
    r = await client.get(
        "/api/documents/search",
        params={"q": "Algorithme", "auteur": "G133755"},
        headers=admin["entetes"],
    )
    titres = [item["titre"] for item in r.json()["resultats"]["items"]]
    assert titres == ["Algorithme distribuée de B"], f"Filtre auteur B -> {titres}"

    # filtre par dates : aujourd'hui -> les deux ; hier -> aucun
    from datetime import date, timedelta

    aujourd_hui = date.today()
    r = await client.get(
        "/api/documents/search",
        params={
            "q": "Algorithme",
            "date_debut": str(aujourd_hui),
            "date_fin": str(aujourd_hui),
        },
        headers=admin["entetes"],
    )
    total_jour = r.json()["resultats"]["total"]
    assert total_jour == 2, f"Les deux dépôts du jour doivent revenir ({total_jour})."

    hier = aujourd_hui - timedelta(days=1)
    r = await client.get(
        "/api/documents/search",
        params={"q": "Algorithme", "date_debut": str(hier), "date_fin": str(hier)},
        headers=admin["entetes"],
    )
    assert r.json()["resultats"]["total"] == 0, "Aucun dépôt d'hier ne doit revenir."
