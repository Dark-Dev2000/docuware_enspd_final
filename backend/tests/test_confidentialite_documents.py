"""Confidentialité des documents et versions — revue technique 2026-12-24 (C1, C2, C3).

Reproduit les défauts de l'agent de test :
  - C1 : un document REJETE reste consultable et telechargeable par un AUTRE etudiant
    (fiche, telechargement, recherche, explorateur) ; une ANCIENNE version rejetee
    d'un document VALIDE reste telechargeable ;
  - C2 : v1 deposee, v2 ajoutee, approbation de v1 (NON courante) -> la v2 non relue
    devient le statut du document et donc telechargeable par les autres ;
  - C3 : apres ARCHIVAGE par le staff, l'auteur desarchive par rollback OU par ajout
    d'une version (le statut est ecrase).

Methode exige par l'architecte : test AVANT correctif — chaque test echoue sur le
code actuel (preuve), puis repasse apres la correction.
"""
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

BASE = "/api/documents"


async def _deposer(client, entetes, ids, *, module="GL-BDA", titre="TD confidentiel audit C1", fichier=None):
    donnees = _donnees_depot(ids, titre=titre, id_module=ids["modules"][module])
    reponse = await client.post(
        BASE,
        headers=entetes,
        data=donnees,
        files={
            "fichier": (
                "td.pdf",
                fichier or _pdf_bytes(titre.encode()),
                "application/pdf",
            )
        },
    )
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


async def _ajouter_version(client, entetes, id_document, *, fichier=None):
    reponse = await client.post(
        f"{BASE}/{id_document}/versions",
        headers=entetes,
        files={
            "fichier": (
                "td-v2.pdf",
                fichier or _pdf_bytes(b"contenu version 2 differente"),
                "application/pdf",
            )
        },
    )
    return reponse


async def _decider(client, entetes, id_version, decision, motif=None):
    corps = {"decision": decision}
    if motif:
        corps["motif"] = motif
    return await client.post(f"/api/versions/{id_version}/decision", headers=entetes, json=corps)


async def _setup_rejete(client, creer_compte, creer_staff, ids):
    """Etudiant A depose un document PUBLIC (EN_ATTENTE), le moderateur le REJETE."""
    auteur = await creer_compte("24G90301", "24g90301@enspd-udo.cm", id_promotion=1, id_departement=1)
    lecteur = await creer_compte("24G90302", "24g90302@enspd-udo.cm", id_promotion=1, id_departement=1)
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    mod_gl = await creer_staff("G130901", "g130901@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}])
    depot = await _deposer(client, auteur["entetes"], ids)
    id_version = depot["version"]["id"]
    reponse = await _decider(client, mod_gl["entetes"], id_version, "REJETE", motif="hors sujet")
    assert reponse.status_code == 200, reponse.text
    return auteur, lecteur, mod_gl, depot


# --------------------------------------------------------------------- C1
async def test_c1_document_rejete_invisible_et_non_telechargeable(
    client, creer_compte, creer_staff
):
    ids = await _referentiels(client, (await creer_compte("24G90300", "24g90300@enspd-udo.cm"))["entetes"])
    auteur, lecteur, mod_gl, depot = await _setup_rejete(client, creer_compte, creer_staff, ids)
    id_document, id_version = depot["id"], depot["version"]["id"]

    # BUG REPRODUIT : la fiche et le fichier d'un document REJETE sont servis a un autre etudiant
    fiche = await client.get(f"{BASE}/{id_document}", headers=lecteur["entetes"])
    assert fiche.status_code != 200, "C1: un document REJETE ne doit pas etre consultable par un autre etudiant"
    telechargement = await client.get(f"/api/versions/{id_version}/download", headers=lecteur["entetes"])
    assert telechargement.status_code != 200, "C1: le fichier d'un document REJETE ne doit pas etre telechargeable"

    # l'auteur garde ses droits (fiche + telechargement)
    assert (await client.get(f"{BASE}/{id_document}", headers=auteur["entetes"])).status_code == 200
    assert (await client.get(f"/api/versions/{id_version}/download", headers=auteur["entetes"])).status_code == 200
    # le staff garde la moderation (fiche accessible)
    assert (await client.get(f"{BASE}/{id_document}", headers=mod_gl["entetes"])).status_code == 200


async def test_c1_recherche_et_explorateur_excluent_rejete(client, creer_compte, creer_staff):
    ids = await _referentiels(client, (await creer_compte("24G90300", "24g90300@enspd-udo.cm"))["entetes"])
    _, lecteur, _, depot = await _setup_rejete(client, creer_compte, creer_staff, ids)

    recherche = await client.get(
        f"{BASE}/search", headers=lecteur["entetes"], params={"q": "TD confidentiel audit C1"}
    )
    assert recherche.status_code == 200, recherche.text
    totaux = [item["id"] for item in recherche.json()["resultats"]["items"]]
    assert depot["id"] not in totaux, "C1: la recherche expose un document REJETE a un autre etudiant"

    exploration = await client.get(f"{BASE}/explorer", headers=lecteur["entetes"])
    assert exploration.status_code == 200
    documents = [item["id"] for item in exploration.json()["documents"]["items"]]
    assert depot["id"] not in documents, "C1: l'explorateur expose un document REJETE a un autre etudiant"


async def test_c1_ancienne_version_rejetee_non_telechargeable(client, creer_compte, creer_staff):
    ids = await _referentiels(client, (await creer_compte("24G90300", "24g90300@enspd-udo.cm"))["entetes"])
    auteur, lecteur, mod_gl, depot = await _setup_rejete(client, creer_compte, creer_staff, ids)
    id_document = depot["id"]
    id_v1 = depot["version"]["id"]  # REJETE

    v2 = await _ajouter_version(client, auteur["entetes"], id_document)
    assert v2.status_code == 201, v2.text
    id_v2 = v2.json()["version"]["id"]
    reponse = await _decider(client, mod_gl["entetes"], id_v2, "VALIDE")
    assert reponse.status_code == 200, reponse.text  # document VALIDE, version courante = v2

    # BUG REPRODUIT : v1 (REJETE) reste telechargeable par un autre etudiant
    fuite = await client.get(f"/api/versions/{id_v1}/download", headers=lecteur["entetes"])
    assert fuite.status_code != 200, "C1: une ancienne version REJETE ne doit pas etre telechargeable"
    # l'auteur et le staff gardent l'acces a l'historique
    assert (await client.get(f"/api/versions/{id_v1}/download", headers=auteur["entetes"])).status_code == 200
    assert (await client.get(f"/api/versions/{id_v2}/download", headers=lecteur["entetes"])).status_code == 200


# --------------------------------------------------------------------- C2
async def test_c2_decision_sur_version_non_courante_409(client, creer_compte, creer_staff):
    ids = await _referentiels(client, (await creer_compte("24G90300", "24g90300@enspd-udo.cm"))["entetes"])
    auteur, lecteur, mod_gl, depot = await _setup_v1_v2(client, creer_compte, creer_staff, ids)
    id_document, id_v1, id_v2 = depot["id"], depot["version"]["id"], depot["id_v2"]

    # BUG REPRODUIT : approuver v1 (NON courante) fait passer le document VALIDE alors
    # que la version courante v2 n'a jamais ete relue
    approbation = await _decider(client, mod_gl["entetes"], id_v1, "VALIDE")
    assert approbation.status_code == 409, (
        f"C2: decider sur une version non courante doit echouer (409), recu {approbation.status_code}"
    )

    # la version courante v2 reste traitable normalement
    reponse = await _decider(client, mod_gl["entetes"], id_v2, "VALIDE")
    assert reponse.status_code == 200, reponse.text
    # la v1 rejetee plus tard reste refusee aussi
    assert (await _decider(client, mod_gl["entetes"], id_v1, "VALIDE")).status_code == 409


async def _setup_v1_v2(client, creer_compte, creer_staff, ids):
    auteur = await creer_compte("24G90301", "24g90301@enspd-udo.cm", id_promotion=1, id_departement=1)
    lecteur = await creer_compte("24G90302", "24g90302@enspd-udo.cm", id_promotion=1, id_departement=1)
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")
    mod_gl = await creer_staff("G130901", "g130901@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_gl}])
    depot = await _deposer(client, auteur["entetes"], ids)
    v2 = await _ajouter_version(client, auteur["entetes"], depot["id"])
    assert v2.status_code == 201, v2.text
    depot["id_v2"] = v2.json()["version"]["id"]
    return auteur, lecteur, mod_gl, depot


# --------------------------------------------------------------------- C3
async def test_c3_ajout_version_sur_document_archive_409(client, creer_compte, creer_staff):
    ids = await _referentiels(client, (await creer_compte("24G90300", "24g90300@enspd-udo.cm"))["entetes"])
    auteur, lecteur, mod_gl, depot = await _setup_rejete(client, creer_compte, creer_staff, ids)
    admin = await creer_staff("A130902", "a130902@enspd-udo.cm", role="ADMINISTRATEUR")
    id_document = depot["id"]

    # VALIDE par moderation puis archivage LOGIQUE par l'administrateur
    id_v2 = (await _ajouter_version(client, auteur["entetes"], id_document)).json()["version"]["id"]
    assert (await _decider(client, mod_gl["entetes"], id_v2, "VALIDE")).status_code == 200
    archivage = await client.post(f"{BASE}/{id_document}/archive", headers=admin["entetes"], json={"motif": "doublon officiel"})
    assert archivage.status_code == 200, archivage.text

    # BUG REPRODUIT : l'auteur desarchive en ajoutant une version (statut ecrase)
    nouvelle = await _ajouter_version(
        client, auteur["entetes"], id_document, fichier=_pdf_bytes(b"contenu v3 unique archive C3")
    )
    assert nouvelle.status_code == 409, (
        f"C3: ajouter une version sur un document ARCHIVE doit echouer (409), recu {nouvelle.status_code}"
    )


async def test_c3_rollback_sur_document_archive_409(client, creer_compte, creer_staff):
    ids = await _referentiels(client, (await creer_compte("24G90300", "24g90300@enspd-udo.cm"))["entetes"])
    auteur, lecteur, mod_gl, depot = await _setup_rejete(client, creer_compte, creer_staff, ids)
    admin = await creer_staff("A130902", "a130902@enspd-udo.cm", role="ADMINISTRATEUR")
    id_document, id_v1 = depot["id"], depot["version"]["id"]

    id_v2 = (await _ajouter_version(client, auteur["entetes"], id_document)).json()["version"]["id"]
    assert (await _decider(client, mod_gl["entetes"], id_v2, "VALIDE")).status_code == 200
    assert (await client.post(f"{BASE}/{id_document}/archive", headers=admin["entetes"], json={"motif": None})).status_code == 200

    # BUG REPRODUIT : le rollback restaure un statut VALIDE -> document de nouveau visible
    rollback = await client.post(f"{BASE}/{id_document}/rollback/{id_v2}", headers=auteur["entetes"])
    assert rollback.status_code == 409, (
        f"C3: rollback sur un document ARCHIVE doit echouer (409), recu {rollback.status_code}"
    )
