"""Tests Jalon 3 « Modération » — cas a à d.

  a. Queue : le modérateur du périmètre AXE correspondant voit le document EN_ATTENTE
     déposé par l'étudiant (avec id_version et commentaire) ; un modérateur d'un AUTRE
     périmètre ne le voit PAS ; l'ADMINISTRATEUR le voit ; l'ÉTUDIANT -> 403 ACCES_REFUSE ;
     modérateur sans périmètre actif -> 200 liste vide.
  b. Décision VALIDE : 200, version+document VALIDE, une ligne `validation`, une
     notification DECISION_MODERATION pour l'auteur, journal DECISION_MODERATION ;
     seconde décision -> 409 DEJA_TRAITEE.
  c. Décision REJETE : sans motif -> 422 ; avec motif -> 200, document REJETE,
     nombre_rejets=1, notification contenant le motif ; après 3 rejets -> notification
     ALERTE_REJETS pour chaque administrateur + journal ALERTE_TROIS_REJETS.
  d. HORS_PÉRIMÈTRE : modérateur d'un autre axe -> 403 HORS_PERIMETRE et AUCUNE écriture
     (validation / notification / journal).

Chaque erreur vérifie le corps JSON uniforme {"code", "message", "details"}.
"""
from sqlalchemy import text

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

QUEUE = "/api/moderation/queue"


def _axes_depuis_referentiels(brut: dict) -> list[dict]:
    return [a for d in brut["departements"] for f in d["filieres"] for a in f["axes"]]


async def _deposer_document_en_attente(client, entetes, ids, *, titre="TD à valider par la modération", commentaire=None):
    """Depot ETUDIANT (EN_ATTENTE) sur le module GL-BDA (axe GL -> filiere GIT)."""
    donnees = _donnees_depot(
        ids,
        titre=titre,
        id_module=ids["modules"]["GL-BDA"],
        commentaire=commentaire,
    )
    reponse = await client.post(
        "/api/documents",
        headers=entetes,
        data=donnees,
        files={"fichier": ("td.pdf", _pdf_bytes(titre.encode()), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


async def _file(client, entetes, **query):
    reponse = await client.get(QUEUE, headers=entetes, params=query or None)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


# ------------------------------------------------------------------ cas a
async def test_a_queue_perimetres(client, creer_compte, creer_staff):
    etudiant = await creer_compte(
        "24G00510", "24g00510@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    brut = ids["brut"]
    id_axe_gl = next(m["id_axe"] for m in brut["modules"] if m["code"] == "GL-BDA")
    id_axe_autre = next(a["id"] for a in _axes_depuis_referentiels(brut) if a["id"] != id_axe_gl)
    id_dept_git = next(d["id"] for d in brut["departements"] if d["code"] == "GIT")

    depot = await _deposer_document_en_attente(
        client,
        etudiant["entetes"],
        ids,
        titre="TD d'algorithmique à valider",
        commentaire="Merci de vérifier les formules de la page 2",
    )

    # modérateur du périmètre AXE GL : voit le document, avec id_version et commentaire
    mod_gl = await creer_staff(
        "G130001", "g130001@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )
    file = await _file(client, mod_gl["entetes"])
    assert file["total"] == 1
    item = file["items"][0]
    assert item["titre"] == "TD d'algorithmique à valider"
    assert item["id_version"] == depot["version"]["id"]
    assert item["commentaire"] == "Merci de vérifier les formules de la page 2"
    assert item["statut"] == "EN_ATTENTE"
    assert item["auteur"]["id"] == etudiant["utilisateur"]["id"]
    assert item["id"] == depot["id"]

    # modérateur d'un AUTRE périmètre (autre axe) : ne le voit PAS
    mod_autre = await creer_staff(
        "G130002", "g130002@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_autre}]
    )
    file_autre = await _file(client, mod_autre["entetes"])
    assert file_autre["total"] == 0
    assert file_autre["items"] == []

    # modérateur DEPARTEMENT GIT : filiere GIT (via axe GL) -> departement GIT -> couvert
    mod_dept = await creer_staff(
        "G130003", "g130003@enspd-udo.cm", perimetres=[{"type": "DEPARTEMENT", "id_cible": id_dept_git}]
    )
    file_dept = await _file(client, mod_dept["entetes"])
    assert file_dept["total"] == 1
    assert file_dept["items"][0]["id"] == depot["id"]

    # l'ADMINISTRATEUR voit tout
    admin = await creer_staff("G130004", "g130004@enspd-udo.cm", role="ADMINISTRATEUR")
    file_admin = await _file(client, admin["entetes"])
    assert file_admin["total"] == 1
    assert file_admin["items"][0]["id"] == depot["id"]

    # l'ÉTUDIANT -> 403 ACCES_REFUSE (JSON uniforme)
    reponse = await client.get(QUEUE, headers=etudiant["entetes"])
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "ACCES_REFUSE"

    # modérateur sans périmètre actif -> 200 liste vide (pas une erreur)
    mod_sans = await creer_staff("G130005", "g130005@enspd-udo.cm")
    file_sans = await _file(client, mod_sans["entetes"])
    assert file_sans["total"] == 0
    assert file_sans["items"] == []
    assert set(file_sans.keys()) == {"items", "total", "page", "page_size"}


# ------------------------------------------------------------------ cas b
async def test_b_decision_valide_et_409(client, creer_compte, creer_staff):
    from app.core.db import SessionLocale

    etudiant = await creer_compte(
        "24G00511", "24g00511@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    mod_gl = await creer_staff(
        "G130010", "g130010@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )

    depot = await _deposer_document_en_attente(
        client, etudiant["entetes"], ids, titre="Rapport de TP signal"
    )

    file = await _file(client, mod_gl["entetes"])
    id_version = file["items"][0]["id_version"]

    reponse = await client.post(
        f"/api/versions/{id_version}/decision",
        headers=mod_gl["entetes"],
        json={"decision": "VALIDE"},
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert set(corps.keys()) == {
        "id_version", "id_document", "decision", "statut_version", "statut_document", "nombre_rejets",
    }
    assert corps["id_version"] == id_version
    assert corps["id_document"] == depot["id"]
    assert corps["decision"] == "VALIDE"
    assert corps["statut_version"] == "VALIDE"
    assert corps["statut_document"] == "VALIDE"
    assert corps["nombre_rejets"] == 0

    async with SessionLocale() as session:
        validations = (await session.execute(
            text("SELECT id_version, id_moderateur, decision, motif FROM validation")
        )).fetchall()
        assert len(validations) == 1
        assert validations[0][0] == id_version
        assert validations[0][2] == "VALIDE"

        notifications = (await session.execute(
            text(
                "SELECT id_destinataire, type, titre, contenu, id_document FROM notification "
                "WHERE id_destinataire = :dest"
            ),
            {"dest": etudiant["utilisateur"]["id"]},
        )).fetchall()
        assert len(notifications) == 1
        assert notifications[0][1] == "DECISION_MODERATION"
        assert notifications[0][2] == "Document validé : Rapport de TP signal"
        assert notifications[0][4] == depot["id"]

        journal = (await session.execute(
            text("SELECT action, details FROM journal_activite WHERE action = 'DECISION_MODERATION'")
        )).fetchall()
        assert len(journal) == 1
        assert journal[0][1]["id_document"] == depot["id"]
        assert journal[0][1]["id_version"] == id_version
        assert journal[0][1]["decision"] == "VALIDE"
        assert journal[0][1]["id_moderateur"] == mod_gl["utilisateur"]["id"]

    # fiche : version et document VALIDE
    reponse = await client.get(f"/api/documents/{depot['id']}", headers=etudiant["entetes"])
    fiche = reponse.json()
    assert fiche["statut"] == "VALIDE"
    assert fiche["versions"][0]["statut"] == "VALIDE"

    # VERROU ANTI-DOUBLE DECISION : seconde décision -> 409 DEJA_TRAITEE
    reponse = await client.post(
        f"/api/versions/{id_version}/decision",
        headers=mod_gl["entetes"],
        json={"decision": "REJETE", "motif": "tentative de double decision"},
    )
    corps = _assert_erreur_uniforme(reponse, 409)
    assert corps["code"] == "DEJA_TRAITEE"
    assert corps["details"]["statut_actuel"] == "VALIDE"


# ------------------------------------------------------------------ cas c
async def test_c_decision_rejete_et_alerte_3_rejets(client, creer_compte, creer_staff):
    from app.core.db import SessionLocale

    admin = await creer_staff("G130020", "g130020@enspd-udo.cm", role="ADMINISTRATEUR")
    etudiant = await creer_compte(
        "24G00512", "24g00512@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    mod_gl = await creer_staff(
        "G130021", "g130021@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}]
    )

    depot = await _deposer_document_en_attente(
        client, etudiant["entetes"], ids, titre="Notes de cours à corriger"
    )
    id_version = depot["version"]["id"]

    # REJETE sans motif -> 422 VALIDATION_ERROR (JSON uniforme)
    reponse = await client.post(
        f"/api/versions/{id_version}/decision", headers=mod_gl["entetes"], json={"decision": "REJETE"}
    )
    corps = _assert_erreur_uniforme(reponse, 422)
    assert corps["code"] == "VALIDATION_ERROR"

    # REJETE avec motif -> 200
    reponse = await client.post(
        f"/api/versions/{id_version}/decision",
        headers=mod_gl["entetes"],
        json={"decision": "REJETE", "motif": "Formules des pages 2-3 illisibles, à refaire"},
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["decision"] == "REJETE"
    assert corps["statut_document"] == "REJETE"
    assert corps["nombre_rejets"] == 1

    async with SessionLocale() as session:
        ligne = (await session.execute(
            text("SELECT decision, motif FROM validation WHERE id_version = :v"),
            {"v": id_version},
        )).one()
        assert ligne[0] == "REJETE" and ligne[1] == "Formules des pages 2-3 illisibles, à refaire"
        notification = (await session.execute(
            text(
                "SELECT type, titre, contenu FROM notification "
                "WHERE id_destinataire = :dest AND type = 'DECISION_MODERATION'"
            ),
            {"dest": etudiant["utilisateur"]["id"]},
        )).one()
        assert "rejeté" in notification[1]
        assert notification[2] == "Formules des pages 2-3 illisibles, à refaire"
        assert (await session.execute(
            text("SELECT nombre_rejets FROM document WHERE id = :d"),
            {"d": depot["id"]},
        )).scalar_one() == 1

    # --- rejets 2 et 3 : l'etudiant ajoute des versions (re-moderation complete) ---
    motifs = {2: "Toujours illisible, il faut reecrire", 3: "Encore des erreurs de fond"}
    for passage in (1, 2):
        reponse = await client.post(
            f"/api/documents/{depot['id']}/versions",
            headers=etudiant["entetes"],
            files={"fichier": (f"v{passage + 2}.pdf", _pdf_bytes(b"correction %d" % passage), "application/pdf")},
        )
        assert reponse.status_code == 201, reponse.text
        id_version = reponse.json()["version"]["id"]

        reponse = await client.post(
            f"/api/versions/{id_version}/decision",
            headers=mod_gl["entetes"],
            json={"decision": "REJETE", "motif": motifs[passage + 1]},
        )
        assert reponse.status_code == 200, reponse.text
        assert reponse.json()["nombre_rejets"] == passage + 1

    # --- au 3e rejet : ALERTE_REJETS pour CHAQUE administrateur + journal ---
    async with SessionLocale() as session:
        alertes = (await session.execute(
            text(
                "SELECT id_destinataire, type, titre, id_document FROM notification "
                "WHERE type = 'ALERTE_REJETS'"
            )
        )).fetchall()
        assert len(alertes) == 1  # un seul administrateur existe
        assert alertes[0][0] == admin["utilisateur"]["id"]
        assert alertes[0][2] == "Alerte : 3 rejets pour « Notes de cours à corriger »"
        assert alertes[0][3] == depot["id"]

        journal = (await session.execute(
            text("SELECT details FROM journal_activite WHERE action = 'ALERTE_TROIS_REJETS'")
        )).fetchall()
        assert len(journal) == 1
        assert journal[0][0]["id_document"] == depot["id"]
        assert journal[0][0]["nombre_rejets"] == 3

        total_rejets = (await session.execute(
            text("SELECT nombre_rejets FROM document WHERE id = :d"),
            {"d": depot["id"]},
        )).scalar_one()
        assert total_rejets == 3


# ------------------------------------------------------------------ cas d
async def test_d_hors_perimetre_aucune_ecriture(client, creer_compte, creer_staff):
    from app.core.db import SessionLocale

    etudiant = await creer_compte(
        "24G00513", "24g00513@enspd-udo.cm", id_promotion=1, id_departement=1
    )
    ids = await _referentiels(client, etudiant["entetes"])
    axes = _axes_depuis_referentiels(ids["brut"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    id_axe_autre = next(a["id"] for a in axes if a["id"] != id_axe_gl)

    # modérateur d'un AUTRE axe : jamais couvert
    mod_autre = await creer_staff(
        "G130030", "g130030@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_autre}]
    )

    depot = await _deposer_document_en_attente(
        client, etudiant["entetes"], ids, titre="Exposé hors périmètre"
    )
    id_version = depot["version"]["id"]

    reponse = await client.post(
        f"/api/versions/{id_version}/decision",
        headers=mod_autre["entetes"],
        json={"decision": "REJETE", "motif": "hors de mon axe"},
    )
    corps = _assert_erreur_uniforme(reponse, 403)
    assert corps["code"] == "HORS_PERIMETRE"

    # AUCUNE ecriture : validation / notification / journal
    async with SessionLocale() as session:
        assert (await session.execute(text("SELECT count(*) FROM validation"))).scalar_one() == 0
        assert (await session.execute(text("SELECT count(*) FROM notification"))).scalar_one() == 0
        assert (await session.execute(text("SELECT count(*) FROM journal_activite"))).scalar_one() == 0
        statut = (await session.execute(
            text("SELECT statut::text FROM document WHERE id = :d"), {"d": depot["id"]}
        )).scalar_one()
        assert statut == "EN_ATTENTE"  # rien n'a bougé

