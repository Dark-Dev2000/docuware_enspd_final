"""Tests Jalon 4 « Admin » — cas a à e.

  a. Nomination : l'admin nomme un étudiant MODERATEUR (périmètre AXE) -> 201, role
     MODERATEUR, notification NOMINATION_MODERATEUR, journal NOMINATION_MODERATEUR ;
     la queue du nouveau modérateur voit les dépôts du périmètre (contrôle croisé Jalon 3).
  b. Quota : axe quota_max=2 (seed) -> 1re et 2e nominations OK, 3e -> 409
     QUOTA_EXCEEDED et AUCUN périmètre créé ; PATCH d'un périmètre d'un 1er modérateur
     vers le même axe plein -> 409 QUOTA_EXCEEDED.
  c. Périmètre : PATCH actif=false -> sortie de la couverture (queue vide) ;
     date_fin_mandat passée -> même effet ; date_fin_mandat passée à la création -> 422.
  c2. Sémantique PATCH (revue 2026-12-23) : date_fin_mandat OMIS -> inchangée ;
     null EXPLICITE -> effacement volontaire ; coordonnées en remplacement.
  d. Révocation : DELETE -> role=ETUDIANT, périmètres désactivés, 2e DELETE ->
     409 PAS_MODERATEUR ; le compte peut toujours se connecter.
  e. Journal : GET /admin/journal contient NOMINATION_MODERATEUR / DECISION_MODERATION /
     ARCHIVAGE_DOCUMENT ; filtre action=ARCHIVAGE ; pagination ; étudiant -> 403.

Chaque erreur vérifie le corps JSON uniforme {"code", "message", "details"}.
"""
from datetime import date, timedelta

from test_auth import _assert_erreur_uniforme
from test_documents import _donnees_depot, _pdf_bytes, _referentiels

MODERATEURS = "/api/admin/moderateurs"
JOURNAL = "/api/admin/journal"
NOTIFICATIONS = "/api/notifications"


def _axes_depuis_referentiels(brut: dict) -> list[dict]:
    return [a for d in brut["departements"] for f in d["filieres"] for a in f["axes"]]


async def _nommer(client, entetes_admin, id_utilisateur: int, **surcharge) -> object:
    corps = {
        "id_utilisateur": id_utilisateur,
        "type_perimetre": "AXE",
        "id_cible": 1,
        "niveau": None,
        "id_axe": None,
        "date_fin_mandat": None,
    }
    corps.update(surcharge)
    return await client.post(MODERATEURS, headers=entetes_admin, json=corps)


async def _depot_en_attente(client, entetes, ids, *, module="GL-BDA", promotion="PROMO-2025-2026-N3", titre="TD à valider (Jalon 4)"):
    reponse = await client.post(
        "/api/documents",
        headers=entetes,
        data=_donnees_depot(
            ids,
            titre=titre,
            id_module=ids["modules"][module],
            id_promotion=ids["promotions"][promotion],
        ),
        files={"fichier": ("td.pdf", _pdf_bytes(titre.encode()), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


async def _types_notifications(client, entetes) -> list[str]:
    reponse = await client.get(NOTIFICATIONS, headers=entetes)
    assert reponse.status_code == 200, reponse.text
    return [n["type"] for n in reponse.json()["items"]]


# ------------------------------------------------------------------ cas a
async def test_a_nomination_moderateur(client, creer_compte, creer_staff):
    admin = await creer_staff("G139901", "g139901@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    brut = ids["brut"]
    id_axe_gl = next(m["id_axe"] for m in brut["modules"] if m["code"] == "GL-BDA")
    id_dept_git = next(d["id"] for d in brut["departements"] if d["code"] == "GIT")
    promo_n3 = ids["promotions"]["PROMO-2025-2026-N3"]

    etudiant = await creer_compte(
        "24G00601", "24g00601@enspd-udo.cm", id_promotion=promo_n3, id_departement=id_dept_git
    )
    auteur = await creer_compte(
        "24G00602", "24g00602@enspd-udo.cm", id_promotion=promo_n3, id_departement=id_dept_git
    )
    depot = await _depot_en_attente(
        client, auteur["entetes"], ids, titre="TD d'algorithmique à valider par le nouveau modérateur"
    )

    # nomination : 201 + role MODERATEUR + quota
    reponse = await _nommer(
        client, admin["entetes"], etudiant["utilisateur"]["id"], id_cible=id_axe_gl
    )
    assert reponse.status_code == 201, reponse.text
    corps = reponse.json()
    assert corps["id_utilisateur"] == etudiant["utilisateur"]["id"]
    assert corps["role"] == "MODERATEUR"
    assert corps["perimetre"]["type_perimetre"] == "AXE"
    assert corps["perimetre"]["id_cible"] == id_axe_gl
    assert corps["perimetre"]["libelle_cible"]
    assert corps["quota"] == {"actifs": 1, "quota_max": 2}

    # notification NOMINATION_MODERATEUR pour l'intéressé
    types = await _types_notifications(client, etudiant["entetes"])
    assert "NOMINATION_MODERATEUR" in types

    # journal NOMINATION_MODERATEUR
    reponse = await client.get(
        JOURNAL, headers=admin["entetes"], params={"action": "NOMINATION_MODERATEUR"}
    )
    assert reponse.status_code == 200, reponse.text
    journal = reponse.json()
    assert journal["total"] >= 1
    assert any(
        e["details"]["id_utilisateur"] == etudiant["utilisateur"]["id"]
        for e in journal["items"]
    )

    # contrôle croisé Jalon 3 : la queue du nouveau modérateur voit le dépôt du périmètre
    reponse = await client.get("/api/moderation/queue", headers=etudiant["entetes"])
    assert reponse.status_code == 200, reponse.text
    file = reponse.json()
    assert file["total"] == 1
    assert file["items"][0]["id"] == depot["id"]
    assert file["items"][0]["id_version"] == depot["version"]["id"]

    # nomination d'un ADMINISTRATEUR -> 409 ROLE_INCOMPATIBLE (pas de rétrogradation)
    reponse = await _nommer(
        client, admin["entetes"], admin["utilisateur"]["id"], id_cible=id_axe_gl
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 409)
    assert corps_erreur["code"] == "ROLE_INCOMPATIBLE"

    # étudiant -> 403 ACCES_REFUSE sur les routes admin
    reponse = await client.get(MODERATEURS, headers=etudiant["entetes"])
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"


# ------------------------------------------------------------------ cas b
async def test_b_quota_409_sans_ecriture(client, creer_compte, creer_staff):
    admin = await creer_staff("G139911", "g139911@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    brut = ids["brut"]
    id_axe_gl = next(m["id_axe"] for m in brut["modules"] if m["code"] == "GL-BDA")
    id_axe_autre = next(a["id"] for a in _axes_depuis_referentiels(brut) if a["id"] != id_axe_gl)

    u1 = await creer_compte("24G00701", "24g00701@enspd-udo.cm")
    u2 = await creer_compte("24G00702", "24g00702@enspd-udo.cm")
    u3 = await creer_compte("24G00703", "24g00703@enspd-udo.cm")

    # 1re et 2e nominations : OK (axe GL, quota_max = 2 dans le seed)
    r1 = await _nommer(client, admin["entetes"], u1["utilisateur"]["id"], id_cible=id_axe_gl)
    assert r1.status_code == 201, r1.text
    assert r1.json()["quota"] == {"actifs": 1, "quota_max": 2}
    r2 = await _nommer(client, admin["entetes"], u2["utilisateur"]["id"], id_cible=id_axe_gl)
    assert r2.status_code == 201, r2.text
    assert r2.json()["quota"] == {"actifs": 2, "quota_max": 2}

    # 3e nomination sur le même axe plein -> 409 QUOTA_EXCEEDED, AUCUN périmètre créé
    r3 = await _nommer(client, admin["entetes"], u3["utilisateur"]["id"], id_cible=id_axe_gl)
    corps = _assert_erreur_uniforme(r3, 409)
    assert corps["code"] == "QUOTA_EXCEEDED"
    assert "quota maximum" in corps["message"]

    # u3 reste ETUDIANT (aucune écriture) et n'a pas de périmètre
    reponse = await client.get(
        "/api/admin/users", headers=admin["entetes"], params={"q": "24G00703"}
    )
    assert reponse.status_code == 200, reponse.text
    items = reponse.json()["items"]
    assert len(items) == 1 and items[0]["role"] == "ETUDIANT"

    # quota_par_niveau reflète l'occupation : axe GL actifs=2, quota_max=2
    reponse = await client.get(MODERATEURS, headers=admin["entetes"])
    quotas = reponse.json()["quota_par_niveau"]
    pleine = next((q for q in quotas if q["type_perimetre"] == "AXE"), None)
    assert pleine is not None
    assert pleine["actifs"] == 2
    assert pleine["quota_max"] == 2
    assert pleine["source_quota"] == "axe"
    assert pleine["libelle"]
    assert set(pleine.keys()) == {
        "type_perimetre", "libelle", "niveau", "actifs", "quota_max", "source_quota",
    }

    # PATCH d'un périmètre d'un 1er modérateur (sur un autre axe) vers l'axe PLEIN -> 409
    u1_mod = await creer_staff(
        "G139912", "g139912@enspd-udo.cm", perimetres=[{"type": "AXE", "id_cible": id_axe_autre}]
    )
    reponse = await client.get(MODERATEURS, headers=admin["entetes"])
    item_u1 = next(
        m
        for m in reponse.json()["items"]
        if m["id_utilisateur"] == u1_mod["utilisateur"]["id"]
    )
    assert len(item_u1["perimetres"]) == 1
    id_perimetre = item_u1["perimetres"][0]["id"]
    reponse = await client.patch(
        f"{MODERATEURS}/{u1_mod['utilisateur']['id']}/perimetre",
        headers=admin["entetes"],
        json={
            "id_perimetre": id_perimetre,
            "type_perimetre": "AXE",
            "id_cible": id_axe_gl,
            "niveau": None,
            "id_axe": None,
            "actif": True,
            "date_fin_mandat": None,
        },
    )
    corps_patch = _assert_erreur_uniforme(reponse, 409)
    assert corps_patch["code"] == "QUOTA_EXCEEDED"

    # le périmètre d'origine est INTACT (toujours sur l'autre axe)
    reponse = await client.get(MODERATEURS, headers=admin["entetes"])
    item_u1 = next(
        m
        for m in reponse.json()["items"]
        if m["id_utilisateur"] == u1_mod["utilisateur"]["id"]
    )
    assert item_u1["perimetres"][0]["id_cible"] == id_axe_autre


# ------------------------------------------------------------------ cas c
async def test_c_perimetre_desactivation_et_mandat(client, creer_compte, creer_staff):
    admin = await creer_staff("G139921", "g139921@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")

    auteur = await creer_compte("24G00801", "24g00801@enspd-udo.cm")
    depot = await _depot_en_attente(client, auteur["entetes"], ids, titre="TD périmètre désactivé")

    etudiant = await creer_compte("24G00802", "24g00802@enspd-udo.cm")
    reponse = await _nommer(
        client, admin["entetes"], etudiant["utilisateur"]["id"], id_cible=id_axe_gl
    )
    assert reponse.status_code == 201, reponse.text
    id_perimetre = reponse.json()["perimetre"]["id"]

    reponse = await client.get("/api/moderation/queue", headers=etudiant["entetes"])
    assert reponse.json()["total"] == 1

    # PATCH actif=false -> sortie IMMEDIATE de la couverture
    reponse = await client.patch(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}/perimetre",
        headers=admin["entetes"],
        json={
            "id_perimetre": id_perimetre,
            "type_perimetre": "AXE",
            "id_cible": id_axe_gl,
            "niveau": None,
            "id_axe": None,
            "actif": False,
            "date_fin_mandat": None,
        },
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["actif"] is False
    assert corps["quota"] == {"actifs": 0, "quota_max": 2}

    reponse = await client.get("/api/moderation/queue", headers=etudiant["entetes"])
    assert reponse.json()["total"] == 0
    assert depot["id"] not in {i["id"] for i in reponse.json()["items"]}

    # notification MODIFICATION_PERIMETRE (fin de mandat) pour l'intéressé
    types = await _types_notifications(client, etudiant["entetes"])
    assert "MODIFICATION_PERIMETRE" in types

    # réactivation AVEC date_fin_mandat PASSEE -> le mandat est expiré, queue toujours vide
    hier = date.today() - timedelta(days=1)
    reponse = await client.patch(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}/perimetre",
        headers=admin["entetes"],
        json={
            "id_perimetre": id_perimetre,
            "type_perimetre": "AXE",
            "id_cible": id_axe_gl,
            "niveau": None,
            "id_axe": None,
            "actif": True,
            "date_fin_mandat": hier.isoformat(),
        },
    )
    assert reponse.status_code == 200, reponse.text
    reponse = await client.get("/api/moderation/queue", headers=etudiant["entetes"])
    assert reponse.json()["total"] == 0

    # historique : actifs_seulement=false inclut le mandat clos
    reponse = await client.get(
        MODERATEURS, headers=admin["entetes"], params={"actifs_seulement": False}
    )
    item = next(
        m
        for m in reponse.json()["items"]
        if m["id_utilisateur"] == etudiant["utilisateur"]["id"]
    )
    assert item["perimetres"][0]["date_fin_mandat"] == hier.isoformat()

    # date_fin_mandat PASSEE à la création -> 422
    reponse = await _nommer(
        client,
        admin["entetes"],
        etudiant["utilisateur"]["id"],
        id_cible=id_axe_gl,
        date_fin_mandat=hier.isoformat(),
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 422)
    assert corps_erreur["code"] == "VALIDATION_ERROR"


# ------------------------------------------------------------------ cas c2 (revue 2026-12-23)
async def test_c2_patch_date_fin_mandat_semantique(client, creer_compte, creer_staff):
    """Sémantique PATCH de date_fin_mandat : OMIS = inchangé (aucun effacement
    silencieux), `null` EXPLICITE = effacement volontaire. Les coordonnées du
    périmètre restent en remplacement."""
    admin = await creer_staff("G139921", "g139921@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")

    etudiant = await creer_compte("24G00803", "24g00803@enspd-udo.cm")
    futur = date.today() + timedelta(days=30)
    reponse = await _nommer(
        client,
        admin["entetes"],
        etudiant["utilisateur"]["id"],
        id_cible=id_axe_gl,
        date_fin_mandat=futur.isoformat(),
    )
    assert reponse.status_code == 201, reponse.text
    id_perimetre = reponse.json()["perimetre"]["id"]
    assert reponse.json()["perimetre"]["date_fin_mandat"] == futur.isoformat()

    # PATCH SANS date_fin_mandat (ex. désactivation qui ne veut pas toucher le mandat)
    # -> la date est CONSERVÉE, jamais écrasée à None
    corps_sans_date = {
        "id_perimetre": id_perimetre,
        "type_perimetre": "AXE",
        "id_cible": id_axe_gl,
        "niveau": None,
        "id_axe": None,
        "actif": False,  # le scénario exact de la revue : désactiver sans toucher la date
    }
    reponse = await client.patch(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}/perimetre",
        headers=admin["entetes"],
        json=corps_sans_date,
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["date_fin_mandat"] == futur.isoformat()

    # réactivation, toujours sans la clé -> date TOUJOURS inchangée
    reponse = await client.patch(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}/perimetre",
        headers=admin["entetes"],
        json={**corps_sans_date, "actif": True},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["date_fin_mandat"] == futur.isoformat()

    # effacement VOLONTAIRE : date_fin_mandat null EXPLICITE -> mandat sans échéance
    reponse = await client.patch(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}/perimetre",
        headers=admin["entetes"],
        json={**corps_sans_date, "actif": True, "date_fin_mandat": None},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["date_fin_mandat"] is None

    # lecture (actifs_seulement) : le périmètre est bien actif SANS date de fin
    reponse = await client.get(MODERATEURS, headers=admin["entetes"])
    item = next(
        m
        for m in reponse.json()["items"]
        if m["id_utilisateur"] == etudiant["utilisateur"]["id"]
    )
    assert item["perimetres"][0]["actif"] is True
    assert item["perimetres"][0]["date_fin_mandat"] is None


# ------------------------------------------------------------------ cas d
async def test_d_revocation(client, creer_compte, creer_staff):
    admin = await creer_staff("G139931", "g139931@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")

    etudiant = await creer_compte("24G00901", "24g00901@enspd-udo.cm")
    reponse = await _nommer(
        client, admin["entetes"], etudiant["utilisateur"]["id"], id_cible=id_axe_gl
    )
    assert reponse.status_code == 201, reponse.text

    # DELETE -> role=ETUDIANT, périmètres désactivés
    reponse = await client.delete(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}", headers=admin["entetes"]
    )
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps == {
        "id_utilisateur": etudiant["utilisateur"]["id"],
        "role": "ETUDIANT",
        "perimetres_desactives": 1,
    }

    # notification + journal REVOCATION_MODERATEUR
    types = await _types_notifications(client, etudiant["entetes"])
    assert "REVOCATION_MODERATEUR" in types
    reponse = await client.get(
        JOURNAL, headers=admin["entetes"], params={"action": "REVOCATION"}
    )
    assert reponse.json()["total"] >= 1

    # le modérateur sort de la liste (role != MODERATEUR)
    reponse = await client.get(MODERATEURS, headers=admin["entetes"])
    assert reponse.json()["total"] == 0

    # 2e DELETE -> 409 PAS_MODERATEUR
    reponse = await client.delete(
        f"{MODERATEURS}/{etudiant['utilisateur']['id']}", headers=admin["entetes"]
    )
    corps_erreur = _assert_erreur_uniforme(reponse, 409)
    assert corps_erreur["code"] == "PAS_MODERATEUR"

    # le compte peut toujours se CONNECTER (règle littérale : « sans supprimer le compte »)
    reponse = await client.post(
        "/api/auth/login",
        json={"matricule": "24G00901", "mot_de_passe": "MotDePasse#2026"},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["utilisateur"]["role"] == "ETUDIANT"


# ------------------------------------------------------------------ cas e
async def test_e_journal(client, creer_compte, creer_staff):
    admin = await creer_staff("G139941", "g139941@enspd-udo.cm", role="ADMINISTRATEUR")
    ids = await _referentiels(client, admin["entetes"])
    id_axe_gl = next(m["id_axe"] for m in ids["brut"]["modules"] if m["code"] == "GL-BDA")

    etudiant = await creer_compte("24G00951", "24g00951@enspd-udo.cm")
    auteur = await creer_compte("24G00952", "24g00952@enspd-udo.cm")
    enseignant = await creer_compte("G138951", "g138951@enspd-udo.cm")

    # 1) NOMINATION_MODERATEUR
    reponse = await _nommer(
        client, admin["entetes"], etudiant["utilisateur"]["id"], id_cible=id_axe_gl
    )
    assert reponse.status_code == 201, reponse.text

    # 2) DECISION_MODERATION (le modérateur nommé valide le dépôt EN_ATTENTE)
    depot = await _depot_en_attente(client, auteur["entetes"], ids, titre="TD validé pour le journal")
    reponse = await client.post(
        f"/api/versions/{depot['version']['id']}/decision",
        headers=etudiant["entetes"],
        json={"decision": "VALIDE", "motif": None},
    )
    assert reponse.status_code == 200, reponse.text

    # 3) ARCHIVAGE_DOCUMENT (le modérateur archive un dépôt VALIDE du même axe)
    reponse = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=_donnees_depot(
            ids,
            titre="Cours archivé pour le journal",
            id_module=ids["modules"]["GL-BDA"],
            id_promotion=ids["promotions"]["PROMO-2025-2026-N3"],
        ),
        files={"fichier": ("c.pdf", _pdf_bytes(b"cours"), "application/pdf")},
    )
    assert reponse.status_code == 201, reponse.text
    doc = reponse.json()
    reponse = await client.post(
        f"/api/documents/{doc['id']}/archive",
        headers=etudiant["entetes"],
        json={"motif": "contenu obsolète"},
    )
    assert reponse.status_code == 200, reponse.text

    # le journal contient les trois actions
    reponse = await client.get(JOURNAL, headers=admin["entetes"])
    assert reponse.status_code == 200, reponse.text
    journal = reponse.json()
    actions = {e["action"] for e in journal["items"]}
    assert {"NOMINATION_MODERATEUR", "DECISION_MODERATION", "ARCHIVAGE_DOCUMENT"} <= actions
    # tri date_action DESC + référence utilisateur
    dates = [e["date_action"] for e in journal["items"]]
    assert dates == sorted(dates, reverse=True)
    assert all(e["utilisateur"] is not None for e in journal["items"])
    assert set(journal.keys()) == {"items", "total", "page", "page_size"}

    # filtre action=ARCHIVAGE (préfixe)
    reponse = await client.get(JOURNAL, headers=admin["entetes"], params={"action": "ARCHIVAGE"})
    filtré = reponse.json()
    assert filtré["total"] >= 1
    assert all(e["action"] == "ARCHIVAGE_DOCUMENT" for e in filtré["items"])

    # pagination : page_size=1, page=2 -> une autre entrée
    reponse = await client.get(
        JOURNAL, headers=admin["entetes"], params={"page": 1, "page_size": 1}
    )
    page1 = reponse.json()
    assert len(page1["items"]) == 1
    reponse = await client.get(
        JOURNAL, headers=admin["entetes"], params={"page": 2, "page_size": 1}
    )
    page2 = reponse.json()
    assert len(page2["items"]) == 1
    assert page1["items"][0]["id"] != page2["items"][0]["id"]
    assert page2["total"] == page1["total"] == journal["total"]

    # étudiant -> 403 ACCES_REFUSE
    reponse = await client.get(JOURNAL, headers=auteur["entetes"])
    corps_erreur = _assert_erreur_uniforme(reponse, 403)
    assert corps_erreur["code"] == "ACCES_REFUSE"
