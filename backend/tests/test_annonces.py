"""Tests Jalon 4 — cas h (annonces, résolution des destinataires).

  h. Annonces : enseignant publie PROMOTION id=N3 -> notifications ANNONCE créées
     pour chaque étudiant N3 ACTIF (fan-out), pas de notification à l'auteur ;
     CLASSE sans id_promotion -> 422 ; cible inexistante -> 404 ; FILIERE ->
     étudiants du département au niveau >= niveau_debut_division (l'étudiant N2 du
     même département est EXCLU) ; AXE -> mêmes destinataires que la filière
     porteuse ; étudiant -> 403 ACCES_REFUSE.
"""
from test_auth import _assert_erreur_uniforme
from test_documents import _referentiels

ANNONCES = "/api/annonces"
ANNEE = "PROMO-2025-2026"


async def _notifications(client, entetes) -> list[dict]:
    reponse = await client.get("/api/notifications", headers=entetes)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()["items"]


async def _publier(client, entetes, **corps):
    corps_defaut = {
        "titre": "Annonce de test",
        "contenu": "Contenu de l'annonce de test (Jalon 4).",
        "cible": "PROMOTION",
        "id_cible": 1,
        "id_promotion": None,
    }
    corps_defaut.update(corps)
    return await client.post(ANNONCES, headers=entetes, json=corps_defaut)


# ------------------------------------------------------------------ cas h
async def test_h_annonces_destinataires(client, creer_compte):
    enseignant = await creer_compte("G138701", "g138701@enspd-udo.cm")
    ids = await _referentiels(client, enseignant["entetes"])
    brut = ids["brut"]
    promo_n2 = ids["promotions"][f"{ANNEE}-N2"]
    promo_n3 = ids["promotions"][f"{ANNEE}-N3"]
    id_dept_git = next(d["id"] for d in brut["departements"] if d["code"] == "GIT")
    filiere_git = next(
        f for d in brut["departements"] if d["code"] == "GIT" for f in d["filieres"] if f["code"] == "GIT"
    )
    axe_gl = next(m["id_axe"] for m in brut["modules"] if m["code"] == "GL-BDA")

    etu_n3_a = await creer_compte(
        "24G00871", "24g00871@enspd-udo.cm", id_promotion=promo_n3, id_departement=id_dept_git
    )
    etu_n3_b = await creer_compte(
        "24G00872", "24g00872@enspd-udo.cm", id_promotion=promo_n3, id_departement=id_dept_git
    )
    etu_n2 = await creer_compte(
        "24G00873", "24g00873@enspd-udo.cm", id_promotion=promo_n2, id_departement=id_dept_git
    )

    # PROMOTION N3 -> fan-out aux 2 étudiants N3 ACTIF, pas à l'auteur, pas au N2
    reponse = await _publier(
        client, enseignant["entetes"],
        titre="Réunion de rentrée N3", contenu="Merci d'assister à la réunion.",
        cible="PROMOTION", id_cible=promo_n3,
    )
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert corps["cible"] == "PROMOTION"
    assert corps["id_cible"] == promo_n3
    assert corps["nombre_destinataires"] == 2

    notifs_a = await _notifications(client, etu_n3_a["entetes"])
    assert len(notifs_a) == 1
    assert notifs_a[0]["type"] == "ANNONCE"
    assert notifs_a[0]["titre"] == "Réunion de rentrée N3"
    assert notifs_a[0]["id_document"] is None
    notifs_b = await _notifications(client, etu_n3_b["entetes"])
    assert len(notifs_b) == 1
    # ni l'auteur, ni l'étudiant N2
    assert await _notifications(client, enseignant["entetes"]) == []
    assert await _notifications(client, etu_n2["entetes"]) == []

    # CLASSE sans id_promotion -> 422 (id_cible = id MODULE)
    reponse = await _publier(
        client, enseignant["entetes"],
        cible="CLASSE", id_cible=ids["modules"]["GL-BDA"],
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 422)
    assert corps_erreur["code"] == "VALIDATION_ERROR"

    # CLASSE avec id_promotion -> destinataires = étudiants de la promotion (module cible existant)
    reponse = await _publier(
        client, enseignant["entetes"],
        titre="Séance de rattrapage", cible="CLASSE",
        id_cible=ids["modules"]["GL-BDA"], id_promotion=promo_n3,
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["nombre_destinataires"] == 2

    # cible inexistante -> 404 INTROUVABLE
    reponse = await _publier(client, enseignant["entetes"], cible="PROMOTION", id_cible=999999)
    corps_erreur = _assert_erreur_uniforme(reponse, 404)
    assert corps_erreur["code"] == "INTROUVABLE"
    reponse = await _publier(
        client, enseignant["entetes"], cible="DEPARTEMENT", id_cible=999999
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 404)
    assert corps_erreur["code"] == "INTROUVABLE"

    # FILIERE GIT (division dès la 3e année) -> étudiants du département au niveau >= 3 ;
    # l'étudiant N2 du même département est EXCLU
    reponse = await _publier(
        client, enseignant["entetes"],
        titre="Seminaire filiere GIT", cible="FILIERE", id_cible=filiere_git["id"],
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["nombre_destinataires"] == 2
    notifs_n2 = await _notifications(client, etu_n2["entetes"])
    assert notifs_n2 == []
    notifs_a = await _notifications(client, etu_n3_a["entetes"])
    assert len(notifs_a) == 3  # PROMOTION + CLASSE + FILIERE

    # AXE GL -> mêmes destinataires que la filière porteuse (GIT)
    reponse = await _publier(
        client, enseignant["entetes"],
        titre="Projet axe GL", cible="AXE", id_cible=axe_gl,
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["nombre_destinataires"] == 2

    # DEPARTEMENT -> tous les ACTIF du département (N2 inclus)
    reponse = await _publier(
        client, enseignant["entetes"],
        titre="Information departement", cible="DEPARTEMENT", id_cible=id_dept_git,
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["nombre_destinataires"] == 3
    notifs_n2 = await _notifications(client, etu_n2["entetes"])
    assert len(notifs_n2) == 1

    # étudiant -> 403 ACCES_REFUSE (routes Enseignant/Modérateur/Admin)
    reponse = await _publier(client, etu_n3_a["entetes"], cible="PROMOTION", id_cible=promo_n2)
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"

    # corps invalide : titre vide -> 422 ; champ inconnu -> 422 (extra="forbid")
    reponse = await client.post(
        ANNONCES,
        headers=enseignant["entetes"],
        json={"titre": "", "contenu": "x", "cible": "PROMOTION", "id_cible": promo_n3},
    )
    assert reponse.status_code == 422
    reponse = await client.post(
        ANNONCES,
        headers=enseignant["entetes"],
        json={
            "titre": "x", "contenu": "y", "cible": "PROMOTION",
            "id_cible": promo_n3, "champ_bonus": True,
        },
    )
    assert reponse.status_code == 422
