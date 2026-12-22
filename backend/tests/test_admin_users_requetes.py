"""Tests Jalon 4 — cas l (liste utilisateurs v1.1) et f (requêtes modérateur → admin).

  l. Liste utilisateurs : admin -> 200 (items SANS mot_de_passe_hash, champs
     contractuels, total/page/page_size cohérents), q=<matricule> filtre correct,
     role= filtre correct ; MODERATEUR -> 403 ; étudiant -> 403.
  f. Requêtes : le modérateur peut suggérer pour tout document qu'il VOIT (le
     périmètre n'est PAS vérifié à la suggestion) -> 201 + notification
     NOUVELLE_REQUETE aux admins ; doublon EN_ATTENTE même cible -> 409
     REQUETE_EXISTANTE ; admin traite ACCEPTEE -> document ARCHIVE + notification
     auteur + notification requérant ; REJETEE -> notification requérant seul ;
     2e traitement -> 409 DEJA_TRAITEE ; requête COMPTE ACCEPTEE -> compte SUSPENDU.
"""
from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

USERS = "/api/admin/users"
REQUETES_ADMIN = "/api/admin/requetes"
REQUETES_MOD = "/api/moderation/requetes"


async def _types_notifications(client, entetes) -> list[dict]:
    reponse = await client.get("/api/notifications", headers=entetes)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()["items"]


async def _depot_valide(client, entetes, ids, *, module, titre):
    reponse = await client.post(
        "/api/documents",
        headers=entetes,
        data=_donnees_depot(ids, titre=titre, id_module=ids["modules"][module]),
        files={"fichier": ("c.pdf", _pdf_bytes(titre.encode()), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


# ------------------------------------------------------------------ cas l
async def test_l_liste_utilisateurs_v11(client, creer_compte, creer_staff):
    admin = await creer_staff("G139961", "g139961@enspd-udo.cm", role="ADMINISTRATEUR")
    etu1 = await creer_compte("24G00961", "24g00961@enspd-udo.cm", id_promotion=1, id_departement=1)
    etu2 = await creer_compte("24G00962", "24g00962@enspd-udo.cm")
    enseignant = await creer_compte("G138961", "g138961@enspd-udo.cm")

    # admin -> 200, pagination cohérente
    reponse = await client.get(USERS, headers=admin["entetes"])
    assert reponse.status_code == 200, reponse.text
    page = reponse.json()
    assert set(page.keys()) == {"items", "total", "page", "page_size"}
    assert page["total"] == 4  # admin + 2 étudiants + enseignant
    assert page["page"] == 1 and page["page_size"] == 20
    assert len(page["items"]) == 4

    champs_attendus = {
        "id", "matricule", "nom", "prenom", "email", "role", "statut_compte",
        "id_promotion", "id_departement",
    }
    for item in page["items"]:
        assert set(item.keys()) == champs_attendus
        assert "mot_de_passe_hash" not in item
        assert "mot_de_passe" not in item

    # tri nom ASC puis prenom ASC
    noms = [(i["nom"], i["prenom"]) for i in page["items"]]
    assert noms == sorted(noms)

    # q=<matricule> filtre correct
    reponse = await client.get(
        USERS, headers=admin["entetes"], params={"q": "24G00961"}
    )
    filtre = reponse.json()
    assert filtre["total"] == 1
    assert filtre["items"][0]["matricule"] == "24G00961"
    assert filtre["items"][0]["id_promotion"] == 1
    assert filtre["items"][0]["id_departement"] == 1

    # role= filtre correct
    reponse = await client.get(USERS, headers=admin["entetes"], params={"role": "ETUDIANT"})
    etudiants = reponse.json()
    assert etudiants["total"] == 2
    assert all(i["role"] == "ETUDIANT" for i in etudiants["items"])
    reponse = await client.get(USERS, headers=admin["entetes"], params={"role": "ENSEIGNANT"})
    assert reponse.json()["total"] == 1

    # pagination page_size=2 -> 2 items, page 2 -> les 2 restants
    reponse = await client.get(USERS, headers=admin["entetes"], params={"page_size": 2})
    assert len(reponse.json()["items"]) == 2
    reponse = await client.get(
        USERS, headers=admin["entetes"], params={"page_size": 2, "page": 2}
    )
    assert len(reponse.json()["items"]) == 2

    # q insensible à la casse (prénom) : les 4 comptes créés portent prenom=Ulrich
    reponse = await client.get(USERS, headers=admin["entetes"], params={"q": "ulrich"})
    assert reponse.json()["total"] == 4

    # MODERATEUR -> 403 ; étudiant -> 403 (JSON uniforme)
    mod = await creer_staff("G139962", "g139962@enspd-udo.cm", role="MODERATEUR")
    reponse = await client.get(USERS, headers=mod["entetes"])
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"
    reponse = await client.get(USERS, headers=etu1["entetes"])
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"


# ------------------------------------------------------------------ cas f
async def test_f_requetes_moderateur_admin(client, creer_compte, creer_staff):
    admin = await creer_staff("G139971", "g139971@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")

    mod = await creer_staff(
        "G139972", "g139972@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )
    auteur = await creer_compte("24G00971", "24g00971@enspd-udo.cm")
    cible_compte = await creer_compte("24G00972", "24g00972@enspd-udo.cm")
    enseignant = await creer_compte("G138971", "g138971@enspd-udo.cm")

    # document A : dépôt étudiant EN_ATTENTE sur le périmètre du modérateur
    reponse = await client.post(
        "/api/documents",
        headers=auteur["entetes"],
        data=_donnees_depot(
            ids,
            titre="TD à faire supprimer",
            id_module=ids["modules"]["GL-BDA"],
        ),
        files={"fichier": ("a.pdf", _pdf_bytes(b"a"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc_a = reponse.json()

    # document B : dépôt ENSEIGNANT VALIDE HORS périmètre (module tronc commun TCO-ANAC)
    # — le modérateur le VOIT (staff), le périmètre n'est PAS vérifié à la suggestion
    doc_b = await _depot_valide(
        client, enseignant["entetes"], ids, module="TCO-ANAC", titre="Cours à faire supprimer aussi"
    )

    # suggestion DOCUMENT A : 201 + notification NOUVELLE_REQUETE aux admins
    reponse = await client.post(
        REQUETES_MOD,
        headers=mod["entetes"],
        json={"cible": "DOCUMENT", "id_cible": doc_a["id"], "motif": "contenu non conforme"},
    )
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert corps["cible"] == "DOCUMENT"
    assert corps["statut"] == "EN_ATTENTE"
    assert corps["id_cible"] == doc_a["id"]
    id_requete_a = corps["id"]

    notifications_admin = await _types_notifications(client, admin["entetes"])
    nouvelle = next(n for n in notifications_admin if n["type"] == "NOUVELLE_REQUETE")
    assert "TD à faire supprimer" in nouvelle["titre"]

    # suggestion DOCUMENT B (hors périmètre, vu en tant que staff) : 201 aussi
    reponse = await client.post(
        REQUETES_MOD,
        headers=mod["entetes"],
        json={"cible": "DOCUMENT", "id_cible": doc_b["id"], "motif": "doublon obsolète"},
    )
    assert reponse.status_code == 201, reponse.text
    id_requete_b = reponse.json()["id"]

    # doublon EN_ATTENTE même cible -> 409 REQUETE_EXISTANTE
    reponse = await client.post(
        REQUETES_MOD,
        headers=mod["entetes"],
        json={"cible": "DOCUMENT", "id_cible": doc_a["id"], "motif": "encore"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 409)
    assert corps_erreur["code"] == "REQUETE_EXISTANTE"

    # cible inconnue -> 404
    reponse = await client.post(
        REQUETES_MOD,
        headers=mod["entetes"],
        json={"cible": "DOCUMENT", "id_cible": 999999, "motif": "fantôme"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 404)
    assert corps_erreur["code"] == "INTROUVABLE"

    # ADMINISTRATEUR -> 403 ACCES_REFUSE sur la suggestion (route réservée au MODERATEUR)
    reponse = await client.post(
        REQUETES_MOD,
        headers=admin["entetes"],
        json={"cible": "DOCUMENT", "id_cible": doc_a["id"], "motif": "auto-suggestion"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"

    # file admin : tri date_creation ASC, resume_cible = titre du document
    reponse = await client.get(REQUETES_ADMIN, headers=admin["entetes"])
    assert reponse.status_code == 200, reponse.text
    file = reponse.json()
    assert file["total"] == 2
    assert file["items"][0]["id"] == id_requete_a  # la plus ancienne d'abord
    assert file["items"][0]["resume_cible"] == "TD à faire supprimer"
    assert file["items"][0]["requerant"]["id"] == mod["utilisateur"]["id"]

    # ACCEPTEE (requête A) -> document ARCHIVE + notification auteur + requérant
    reponse = await client.post(
        f"{REQUETES_ADMIN}/{id_requete_a}/traiter",
        headers=admin["entetes"],
        json={"decision": "ACCEPTEE", "commentaire_admin": "Archivé après revue."},
    )
    assert reponse.status_code == 200, reponse.text
    traitement = reponse.json()
    assert traitement["statut"] == "ACCEPTEE"
    assert traitement["effet"] == "DOCUMENT_ARCHIVE"

    reponse = await client.get(
        f"/api/documents/{doc_a['id']}", headers=admin["entetes"]
    )
    assert reponse.json()["statut"] == "ARCHIVE"
    notifications_auteur = await _types_notifications(client, auteur["entetes"])
    suppression = next(n for n in notifications_auteur if n["type"] == "SUPPRESSION_DOCUMENT")
    assert suppression["titre"] == f"Document retiré : {doc_a['titre']}"
    notifications_mod = await _types_notifications(client, mod["entetes"])
    traitee = next(n for n in notifications_mod if n["type"] == "REQUETE_TRAITEE")
    assert traitee["titre"] == "Votre requête a été acceptée"

    # 2e traitement -> 409 DEJA_TRAITEE (code réutilisé du Jalon 3)
    reponse = await client.post(
        f"{REQUETES_ADMIN}/{id_requete_a}/traiter",
        headers=admin["entetes"],
        json={"decision": "REJETEE"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 409)
    assert corps_erreur["code"] == "DEJA_TRAITEE"

    # REJETEE (requête B) -> notification requérant SEULE, document intouché
    reponse = await client.post(
        f"{REQUETES_ADMIN}/{id_requete_b}/traiter",
        headers=admin["entetes"],
        json={"decision": "REJETEE", "commentaire_admin": "Contenu conforme, conservé."},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["effet"] == "AUCUN"
    reponse = await client.get(f"/api/documents/{doc_b['id']}", headers=admin["entetes"])
    assert reponse.json()["statut"] == "VALIDE"
    notifications_mod = await _types_notifications(client, mod["entetes"])
    rejetee = next(n for n in notifications_mod if n["titre"] == "Votre requête a été rejetée")
    assert rejetee["contenu"] == "Contenu conforme, conservé."

    # requête COMPTE ACCEPTEE -> compte SUSPENDU (plus de connexion)
    reponse = await client.post(
        REQUETES_MOD,
        headers=mod["entetes"],
        json={
            "cible": "COMPTE",
            "id_cible": cible_compte["utilisateur"]["id"],
            "motif": "comportement répété hors charte",
        },
    )
    assert reponse.status_code == 201, reponse.text
    id_requete_c = reponse.json()["id"]
    reponse = await client.post(
        f"{REQUETES_ADMIN}/{id_requete_c}/traiter",
        headers=admin["entetes"],
        json={"decision": "ACCEPTEE"},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["effet"] == "COMPTE_SUSPENDU"
    reponse = await client.post(
        "/api/auth/login",
        json={"matricule": "24G00972", "mot_de_passe": "MotDePasse#2026"},
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "COMPTE_SUSPENDU"

    # la requête traitée sort de la file EN_ATTENTE (défaut) mais figure en ACCEPTEE
    reponse = await client.get(REQUETES_ADMIN, headers=admin["entetes"])
    assert reponse.json()["total"] == 0
    reponse = await client.get(
        REQUETES_ADMIN, headers=admin["entetes"], params={"statut": "ACCEPTEE"}
    )
    acceptees = reponse.json()
    assert acceptees["total"] == 2
    item = next(r for r in acceptees["items"] if r["id"] == id_requete_a)
    assert item["id_admin_traitant"] == admin["utilisateur"]["id"]
    assert item["date_traitement"] is not None
    assert item["commentaire_admin"] == "Archivé après revue."
