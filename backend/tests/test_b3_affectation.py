"""B3 — rattachement promotion/département — revue 2026-12-24.

Reproduit le défaut de l'agent de test : « L'inscription n'envoie ni promotion ni
département, et aucune route ne les ajoute ensuite : annonce à une promotion =
0 destinataire. »

Correctifs arbitrés (choix utilisateur) :
  - l'inscription ETUDIANT EXIGE id_promotion et id_departement (422 si absents) ;
  - une route admin de correction a posteriori : PATCH /admin/utilisateurs/{id}/affectation ;
  - GET /referentiels/inscription (public, lecture seule) alimente le formulaire
    d'inscription (la route /referentiels du contrat reste authentifiée).
"""
from test_documents import _referentiels


# ---------------------------------------------------- inscription exige le rattachement
async def test_b3_inscription_etudiant_sans_promotion_422(client):
    reponse = await client.post(
        "/api/auth/register",
        json={
            "matricule": "24G90401",
            "email": "24g90401@enspd-udo.cm",
            "nom": "AUDIT",
            "prenom": "B3",
            "mot_de_passe": "MotDePasse#2026",
        },
    )
    assert reponse.status_code == 422, (
        f"B3: l'inscription ETUDIANT doit exiger id_promotion/id_departement (422), "
        f"recu {reponse.status_code}"
    )
    corps = reponse.json()
    assert corps["code"] in ("CHAMP_REQUIS", "VALIDATION_ERROR")


async def test_b3_inscription_etudiant_complete_201(client):
    reponse = await client.post(
        "/api/auth/register",
        json={
            "matricule": "24G90402",
            "email": "24g90402@enspd-udo.cm",
            "nom": "AUDIT",
            "prenom": "B3-Complet",
            "mot_de_passe": "MotDePasse#2026",
            "id_promotion": 1,
            "id_departement": 1,
        },
    )
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert corps["id_promotion"] == 1 and corps["id_departement"] == 1


async def test_b3_inscription_enseignant_sans_promotion_ok(client):
    """Contrôle : l'ENSEIGNANT n'a pas de promotion (rôle détecté par le matricule)."""
    reponse = await client.post(
        "/api/auth/register",
        json={
            "matricule": "G139401",
            "email": "g139401@enspd-udo.cm",
            "nom": "AUDIT",
            "prenom": "B3-Ens",
            "mot_de_passe": "MotDePasse#2026",
        },
    )
    assert reponse.status_code == 201, reponse.text


# ---------------------------------------------------- référentiels publics inscription
async def test_b3_referentiels_inscription_public_sans_jeton(client):
    reponse = await client.get("/api/referentiels/inscription")
    assert reponse.status_code == 200, (
        f"B3: GET /referentiels/inscription doit être public (formulaire d'inscription), "
        f"recu {reponse.status_code}"
    )
    corps = reponse.json()
    assert corps.get("departements") and corps.get("promotions")
    assert {"id", "code", "nom"} <= set(corps["departements"][0])
    assert {"id", "code", "libelle", "niveau"} <= set(corps["promotions"][0])


# ---------------------------------------------------- route admin de correction
async def test_b3_route_admin_affectation(client, creer_compte, creer_staff):
    admin = await creer_staff("A139402", "a139402@enspd-udo.cm", role="ADMINISTRATEUR")
    # étudiant inscrit SANS promotion au Jalon 1 (compte legacy) — créé DIRECTEMENT en
    # base : l'API refuse désormais ce cas (B3 corrige à la source)
    legacy = await creer_staff("24G90403", "24g90403@enspd-udo.cm", role="ETUDIANT")
    assert legacy["utilisateur"]["id_promotion"] is None

    reponse = await client.patch(
        f"/api/admin/utilisateurs/{legacy['utilisateur']['id']}/affectation",
        headers=admin["entetes"],
        json={"id_promotion": 1, "id_departement": 1},
    )
    assert reponse.status_code == 200, (
        f"B3: la route admin d'affectation doit exister (200), recu {reponse.status_code}"
    )
    corps = reponse.json()
    assert corps["id_promotion"] == 1 and corps["id_departement"] == 1

    # validation des référentiels : promotion inconnue -> 404
    reponse = await client.patch(
        f"/api/admin/utilisateurs/{legacy['utilisateur']['id']}/affectation",
        headers=admin["entetes"],
        json={"id_promotion": 999999},
    )
    assert reponse.status_code == 404, reponse.text

    # body vide -> 422 (au moins un champ)
    reponse = await client.patch(
        f"/api/admin/utilisateurs/{legacy['utilisateur']['id']}/affectation",
        headers=admin["entetes"],
        json={},
    )
    assert reponse.status_code == 422, reponse.text

    # non-admin -> 403
    reponse = await client.patch(
        f"/api/admin/utilisateurs/{legacy['utilisateur']['id']}/affectation",
        headers=legacy["entetes"],
        json={"id_promotion": 1},
    )
    assert reponse.status_code == 403, reponse.text


# ---------------------------------------------------- l'annonce rejoint enfin ses destinataires
async def test_b3_annonce_promotion_rejoint_les_etudiants(client, creer_compte, creer_staff):
    enseignant = await creer_compte("G139403", "g139403@enspd-udo.cm")
    etudiant = await creer_compte(
        "24G90404", "24g90404@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    reponse = await client.post(
        "/api/annonces",
        headers=enseignant["entetes"],
        json={"titre": "Rattrapage N1", "contenu": "Séance le 12 janvier.", "cible": "PROMOTION",
              "id_cible": 1},
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["nombre_destinataires"] >= 1, (
        "B3: une annonce à une promotion doit atteindre les étudiants rattachés"
    )
    notifications = await client.get("/api/notifications", headers=etudiant["entetes"])
    assert any(n["type"] == "ANNONCE" for n in notifications.json()["items"])
