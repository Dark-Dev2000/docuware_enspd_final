"""Lot E (revue 2026-12-24) — M9 : cohérence référentielle + titre vide.
Reproduction AVANT correctif (constats [DOCKER] du rapport du testeur) :

- un module d'un AXE (ex. GL-BDA rattaché à l'axe GL) est accepté avec un axe DIFFÉRENT
  (ex. l'axe Génie Civil) — aucune cohérence module <-> axe n'est vérifiée ;
- un AXE qui se divise dès la 3e année est accepté avec une promotion de NIVEAU 1 ;
- un titre composé d'ESPACES (ex. «     ») passe la validation min_length=1.

Correctif attendu (point unique _verifier_referentiels, partagé par le dépôt, la
création directe et le scan OCR) : 422 COHERENCE_REFERENTIEL + validation du titre
(strip, refus des titres vides ou d'espaces).

Base de test uniquement (ged_enspd_test).
"""
import io

import pytest

MOT_DE_PASSE = "MotDePasse#2026"


def _pdf_petit() -> io.BytesIO:
    contenu = (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
        b"trailer<</Root 1 0 R>>\n%%EOF\n"
    )
    return io.BytesIO(contenu)


async def _refs(client, entetes):
    return (await client.get("/api/referentiels", headers=entetes)).json()


def _axes_plats(refs: dict) -> list[dict]:
    """Axes imbriqués dans departements[*].filieres[*].axes, enrichis de id_filiere
    (le schéma AxeReferentiel ne porte pas la filière)."""
    resultat = []
    for departement in refs["departements"]:
        for filiere in departement["filieres"]:
            for axe in filiere["axes"]:
                resultat.append({**axe, "id_filiere": filiere["id"]})
    return resultat


@pytest.mark.asyncio
async def test_m9_titre_espace_seulement_refuse(client, creer_compte, creer_staff):
    """Un titre d'ESPACES ne doit pas créer de document (422 VALIDATION_ERROR)."""
    admin = await creer_staff("99A00015", "admin.m9@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133760", "enseignant.m9@enspd-udo.cm")
    refs = await _refs(client, admin["entetes"])
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    # LE DEFECT (avant correctif) : 201 — le document est créé avec un titre d'espaces.
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={
            "titre": "     ",
            "description": "",
            "id_type": 1,
            "id_module": module["id"],
            "id_promotion": 1,
            "id_axe": None,
            "visibilite": "PUBLIC",
        },
        files={"fichier": ("f.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 422, (
        f"M9 reproduit : un titre d'espaces est accepté ({r.status_code} {r.text[:120]})."
    )


@pytest.mark.asyncio
async def test_m9_module_d_un_autre_axe_refuse(client, creer_compte, creer_staff):
    """Module GL-BDA (axe GL) déposé avec l'axe Génie Civil -> 422 COHERENCE_REFERENTIEL."""
    admin = await creer_staff("99A00016", "admin.m9b@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133761", "enseignant.m9b@enspd-udo.cm")
    refs = await _refs(client, admin["entetes"])

    module = next(m for m in refs["modules"] if m["code"] == "GL-BDA")
    assert module is not None
    axes = _axes_plats(refs)
    axes_par_id = {axe["id"]: axe for axe in axes}
    axe_gl = axes_par_id.get(module.get("id_axe"))
    assert axe_gl is not None, "Seed attendu : GL-BDA rattaché à l'axe GL"
    autre_axe = next(
        (axe for axe in axes if axe["id"] != axe_gl["id"] and axe["id_filiere"] != axe_gl["id_filiere"]),
        None,
    )
    assert autre_axe is not None, "Seed attendu : au moins un axe d'une autre filière"

    # promotion de niveau >= division de l'autre axe pour isole la cohérence module/axe
    promotions = {p["id"]: p for p in refs["promotions"]}
    promotion_ok = next(
        p for p in promotions.values() if p["niveau"] >= axes_par_id[autre_axe["id"]]["niveau_debut_division"]
    )

    # LE DEFECT (avant correctif) : 201 — module GL déposé sur l'autre axe.
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={
            "titre": "TP incohérent module/axe",
            "description": "",
            "id_type": 1,
            "id_module": module["id"],
            "id_promotion": promotion_ok["id"],
            "id_axe": autre_axe["id"],
            "visibilite": "PUBLIC",
        },
        files={"fichier": ("f.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 422, (
        f"M9 reproduit : le module GL est accepté avec un axe étranger "
        f"({r.status_code} {r.text[:120]})."
    )
    assert r.json()["code"] == "COHERENCE_REFERENTIEL"


@pytest.mark.asyncio
async def test_m9_axe_avec_promotion_trop_basse_refuse(client, creer_compte, creer_staff):
    """Axe divisé dès la N3 + promotion N1 -> 422 COHERENCE_REFERENTIEL."""
    admin = await creer_staff("99A00017", "admin.m9c@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133762", "enseignant.m9c@enspd-udo.cm")
    refs = await _refs(client, admin["entetes"])

    axes = {axe["id"]: axe for axe in _axes_plats(refs)}
    promotions = {p["id"]: p for p in refs["promotions"]}
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    # LE DEFECT (avant correctif) : 201 — un axe N3 accepté avec une promotion N1.
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={
            "titre": "Axe N3 avec promotion N1",
            "description": "",
            "id_type": 1,
            "id_module": module["id"],
            "id_promotion": 1,  # promotion N1 du seed
            "id_axe": next(a for a, spec in axes.items() if spec["niveau_debut_division"] >= 3),
            "visibilite": "PUBLIC",
        },
        files={"fichier": ("f.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 422, (
        f"M9 reproduit : un axe de division N3 est accepté avec la promotion N1 "
        f"({r.status_code} {r.text[:120]})."
    )
    assert r.json()["code"] == "COHERENCE_REFERENTIEL"


@pytest.mark.asyncio
async def test_m9_depot_coherent_toujours_accepte(client, creer_compte, creer_staff):
    """Contrôle : un dépôt COHÉRENT (module tronc commun, promotion N1, pas d'axe)
    reste accepté (201 + VALIDE pour un enseignant)."""
    admin = await creer_staff("99A00018", "admin.m9d@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133763", "enseignant.m9d@enspd-udo.cm")
    refs = await _refs(client, admin["entetes"])
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={
            "titre": "Cours cohérent — Algorithmique N1",
            "description": "Dépôt de contrôle M9",
            "id_type": 1,
            "id_module": module["id"],
            "id_promotion": 1,
            "id_axe": None,
            "visibilite": "PUBLIC",
        },
        files={"fichier": ("f.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 201, r.text
    assert r.json()["statut"] == "VALIDE"

    # contrôle 2 : titre avec espaces de bord est NETTOYÉ (strip) et accepté
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={
            "titre": "   Cours avec espaces de bord   ",
            "description": "",
            "id_type": 1,
            "id_module": module["id"],
            "id_promotion": 1,
            "id_axe": None,
            "visibilite": "PUBLIC",
        },
        files={"fichier": ("f2.pdf", _pdf_petit(), "application/pdf")},
    )
    assert r.status_code == 201, r.text
    assert r.json()["titre"] == "Cours avec espaces de bord"
