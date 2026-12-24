"""Périmètre de modération, mandats et comptes suspendus — revue 2026-12-24 (C5, M1, M2).

Reproduit les défauts de l'agent de test :
  - C5 : un modérateur d'un axe GIT (GL) peut SUSPENDRE un étudiant de Génie Civil
    (hors périmètre), un ENSEIGNANT (rôle non ciblable au cahier des charges) et
    publier une ANNONCE hors périmètre (DEPARTEMENT GCI, PROMOTION quelconque) ;
  - M1 : un compte SUSPENDU continue d'appeler l'API avec son jeton d'accès (30 min)
    — get_current_user ne vérifie pas statut_compte (login/refresh seuls vérifiés) ;
  - M2 : un modérateur au MANDAT EXPIRÉ publie encore en direct (statut VALIDE sans
    re-modération) et peut toujours suspendre.

Méthode : chaque cas échoue sur le code actuel (preuve), puis repasse après correctif.
"""
from datetime import date, timedelta

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

ANNONCES = "/api/annonces"
AVERTISSEMENTS = "/api/moderation/avertissements"


async def _axes_referentiels(brut: dict) -> list[dict]:
    """Les axes sont servis via /referentiels (section axes)."""
    return brut["axes"]


async def _contexte(client, entetes):
    """ids référentiels + identités GIT (axe GL) et GCI (Génie Civil).

    Arborescence /referentiels : departements -> filieres -> axes (axes imbriqués)."""
    ids = await _referentiels(client, entetes)
    brut = ids["brut"]
    id_axe_gl = next(
        a["id"] for d in brut["departements"] if d["code"] == "GIT"
        for f in d["filieres"] for a in f["axes"] if a["code"] == "GL"
    )
    id_dept_git = next(d["id"] for d in brut["departements"] if d["code"] == "GIT")
    id_dept_gci = next(d["id"] for d in brut["departements"] if d["code"] == "GCI")
    id_filiere_git = next(
        f["id"] for d in brut["departements"] if d["code"] == "GIT"
        for f in d["filieres"] if f["code"] == "GIT"
    )
    return ids, brut, {
        "axe_gl": id_axe_gl,
        "dept_git": id_dept_git,
        "dept_gci": id_dept_gci,
        "filiere_git": id_filiere_git,
    }


# --------------------------------------------------------------------- C5 ciblage
async def test_c5_moderateur_hors_perimetre_ne_suspend_pas(client, creer_compte, creer_staff):
    await creer_staff("A139901", "a139901@enspd-udo.cm", role="ADMINISTRATEUR")
    entetes_admin_temp = (await creer_compte("24G90340", "24g90340@enspd-udo.cm"))["entetes"]
    ids, brut, ref = await _contexte(client, entetes_admin_temp)

    mod_gl = await creer_staff(
        "G139902", "g139902@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": ref["axe_gl"]}]
    )
    etudiant_gci = await creer_compte(
        "24G90341", "24g90341@enspd-udo.cm", id_promotion=1, id_departement=ref["dept_gci"]
    )
    etudiant_git = await creer_compte(
        "24G90342", "24g90342@enspd-udo.cm", id_promotion=1, id_departement=ref["dept_git"]
    )

    # BUG REPRODUIT : suspension d'un étudiant de Génie Civil par un modérateur GL
    reponse = await client.post(
        AVERTISSEMENTS, headers=mod_gl["entetes"],
        json={"id_utilisateur_cible": etudiant_gci["utilisateur"]["id"],
              "nature": "SUSPENSION", "motif": "récidive"},
    )
    assert reponse.status_code == 403, (
        f"C5: suspendre hors périmètre doit échouer (403), recu {reponse.status_code}"
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "HORS_PERIMETRE"

    # un étudiant DÉRIVABLE du périmètre (département GIT via axe GL -> filière GIT) passe
    reponse = await client.post(
        AVERTISSEMENTS, headers=mod_gl["entetes"],
        json={"id_utilisateur_cible": etudiant_git["utilisateur"]["id"],
              "nature": "AVERTISSEMENT", "motif": "langage inapproprié"},
    )
    assert reponse.status_code == 201, reponse.text


async def test_c5_moderateur_ne_cible_pas_enseignant(client, creer_compte, creer_staff):
    entetes_temp = (await creer_compte("24G90343", "24g90343@enspd-udo.cm"))["entetes"]
    ids, brut, ref = await _contexte(client, entetes_temp)
    mod_gl = await creer_staff(
        "G139904", "g139904@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": ref["axe_gl"]}]
    )
    enseignant = await creer_compte("G139905", "g139905@enspd-udo.cm", id_departement=ref["dept_git"])

    # BUG REPRODUIT : un modérateur suspend un ENSEIGNANT
    reponse = await client.post(
        AVERTISSEMENTS, headers=mod_gl["entetes"],
        json={"id_utilisateur_cible": enseignant["utilisateur"]["id"],
              "nature": "SUSPENSION", "motif": "hors cahier des charges"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE", (
        f"C5: cibler un enseignant doit être refusé (ACCES_REFUSE), recu {corps_erreur['code']}"
    )


async def test_c5_avertissement_avec_document_du_perimetre(client, creer_compte, creer_staff):
    entetes_temp = (await creer_compte("24G90346", "24g90346@enspd-udo.cm"))["entetes"]
    ids, brut, ref = await _contexte(client, entetes_temp)
    mod_gl = await creer_staff(
        "G139907", "g139907@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": ref["axe_gl"]}]
    )
    auteur_git = await creer_compte(
        "24G90347", "24g90347@enspd-udo.cm", id_promotion=1, id_departement=ref["dept_git"]
    )
    depot = await client.post(
        "/api/documents", headers=auteur_git["entetes"],
        data=_donnees_depot(ids, titre="TD à modérer axe GL", id_module=ids["modules"]["GL-BDA"]),
        files={"fichier": ("td.pdf", _pdf_bytes(b"td axe GL"), "application/pdf")},
    )
    assert depot.status_code == 201, depot.text
    id_document = depot.json()["id"]

    # l'auteur du document du périmètre peut être averti même si sa promotion ne se déduit pas
    reponse = await client.post(
        AVERTISSEMENTS, headers=mod_gl["entetes"],
        json={"id_utilisateur_cible": auteur_git["utilisateur"]["id"],
              "nature": "AVERTISSEMENT", "motif": "contenu hors sujet",
              "id_document": id_document},
    )
    assert reponse.status_code == 201, reponse.text


# --------------------------------------------------------------------- C5 annonces
async def test_c5_moderateur_annonce_hors_perimetre_403(client, creer_compte, creer_staff):
    entetes_temp = (await creer_compte("24G90348", "24g90348@enspd-udo.cm"))["entetes"]
    ids, brut, ref = await _contexte(client, entetes_temp)
    mod_gl = await creer_staff(
        "G139909", "g139909@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": ref["axe_gl"]}]
    )
    admin = await creer_staff("A139910", "a139910@enspd-udo.cm", role="ADMINISTRATEUR")

    # BUG REPRODUIT : annonce DEPARTEMENT Génie Civil par un modérateur GL
    reponse = await client.post(
        ANNONCES, headers=mod_gl["entetes"],
        json={"titre": "Annonce hors périmètre", "contenu": "test", "cible": "DEPARTEMENT",
              "id_cible": ref["dept_gci"]},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "HORS_PERIMETRE", (
        f"C5: annonce hors périmètre doit être 403 HORS_PERIMETRE, recu {corps_erreur['code']}"
    )

    # PROMOTION : non dérivable d'un périmètre AXE -> refusée pour un modérateur
    reponse = await client.post(
        ANNONCES, headers=mod_gl["entetes"],
        json={"titre": "Annonce promotion", "contenu": "test", "cible": "PROMOTION", "id_cible": 1},
    )
    assert reponse.status_code == 403, (
        f"C5: annonce PROMOTION hors périmètre dérivable doit être 403, recu {reponse.status_code}"
    )

    # cibles DANS le périmètre (département GIT via l'axe GL) -> 201
    for cible, id_cible in (("DEPARTEMENT", ref["dept_git"]),
                            ("FILIERE", ref["filiere_git"]),
                            ("AXE", ref["axe_gl"])):
        reponse = await client.post(
            ANNONCES, headers=mod_gl["entetes"],
            json={"titre": f"Annonce {cible} GIT", "contenu": "test",
                  "cible": cible, "id_cible": id_cible},
        )
        assert reponse.status_code == 201, f"{cible} dans le périmètre: {reponse.text}"

    # l'ADMINISTRATEUR n'est jamais hors périmètre (PROMOTION id=1)
    reponse = await client.post(
        ANNONCES, headers=admin["entetes"],
        json={"titre": "Annonce admin", "contenu": "test", "cible": "PROMOTION", "id_cible": 1},
    )
    assert reponse.status_code == 201, reponse.text


# --------------------------------------------------------------------- M1
async def test_m1_jeton_acces_refuse_apres_suspension(client, creer_compte, creer_staff):
    admin = await creer_staff("A139911", "a139911@enspd-udo.cm", role="ADMINISTRATEUR")
    etudiant = await creer_compte("24G90349", "24g90349@enspd-udo.cm")

    # BUG REPRODUIT : après suspension, l'ANCIEN jeton d'accès fonctionne encore
    reponse = await client.post(
        AVERTISSEMENTS, headers=admin["entetes"],
        json={"id_utilisateur_cible": etudiant["utilisateur"]["id"],
              "nature": "SUSPENSION", "motif": "test M1"},
    )
    assert reponse.status_code == 201, reponse.text

    me = await client.get("/api/auth/me", headers=etudiant["entetes"])
    assert me.status_code == 403, (
        f"M1: un compte suspendu ne doit pas pouvoir utiliser son jeton d'accès, recu {me.status_code}"
    )
    corps_erreur = _assert_erreur_uniforme(me, 403)
    assert corps_erreur["code"] == "COMPTE_SUSPENDU"


# --------------------------------------------------------------------- M2
async def test_m2_mandat_expire_ne_publie_plus_en_direct_et_ne_suspend_plus(
    client, creer_compte, creer_staff
):
    entetes_temp = (await creer_compte("24G90350", "24g90350@enspd-udo.cm"))["entetes"]
    ids, brut, ref = await _contexte(client, entetes_temp)
    hier = date.today() - timedelta(days=1)
    mod_expire = await creer_staff(
        "G139912", "g139912@enspd-udo.cm",
        perimetres=[{"type": "AXE", "id_cible": ref["axe_gl"], "date_fin_mandat": hier}],
    )
    etudiant_git = await creer_compte(
        "24G90351", "24g90351@enspd-udo.cm", id_promotion=1, id_departement=ref["dept_git"]
    )

    # BUG REPRODUIT 1 : dépôt publié en direct (VALIDE) malgré le mandat expiré
    depot = await client.post(
        "/api/documents", headers=mod_expire["entetes"],
        data=_donnees_depot(ids, titre="Dépôt mandat expiré", id_module=ids["modules"]["GL-BDA"]),
        files={"fichier": ("td.pdf", _pdf_bytes(b"mandat expire"), "application/pdf")},
    )
    assert depot.status_code == 201, depot.text
    assert depot.json()["statut"] != "VALIDE", (
        "M2: un modérateur au mandat expiré ne doit plus publier en direct (statut EN_ATTENTE)"
    )

    # BUG REPRODUIT 2 : suspension toujours possible malgré le mandat expiré
    reponse = await client.post(
        AVERTISSEMENTS, headers=mod_expire["entetes"],
        json={"id_utilisateur_cible": etudiant_git["utilisateur"]["id"],
              "nature": "SUSPENSION", "motif": "mandat expiré"},
    )
    assert reponse.status_code == 403, (
        f"M2: suspendre avec un mandat expiré doit échouer (403), recu {reponse.status_code}"
    )


async def test_m2_mandat_actif_publie_toujours_en_direct(client, creer_compte, creer_staff):
    """Contrôle : un mandat ACTIF garde la publication directe (non-régression)."""
    entetes_temp = (await creer_compte("24G90352", "24g90352@enspd-udo.cm"))["entetes"]
    ids, brut, ref = await _contexte(client, entetes_temp)
    mod_actif = await creer_staff(
        "G139913", "g139913@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": ref["axe_gl"]}]
    )
    depot = await client.post(
        "/api/documents", headers=mod_actif["entetes"],
        data=_donnees_depot(ids, titre="Dépôt mandat actif", id_module=ids["modules"]["GL-BDA"]),
        files={"fichier": ("td.pdf", _pdf_bytes(b"mandat actif"), "application/pdf")},
    )
    assert depot.status_code == 201, depot.text
    assert depot.json()["statut"] == "VALIDE", "M2: un mandat actif garde la publication directe"
