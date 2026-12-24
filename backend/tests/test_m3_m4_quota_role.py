"""Lot A (revue 2026-12-24) — M3 + M4 : reproduction AVANT correctif.

M3 (majeur, race) : le contrôle de quota de POST /api/admin/moderateurs compte les
périmètres ACTIFS puis écrit, SANS verrou sur l'entité cible. 8 nominations concurrentes
sur le même groupe (AXE, id_cible, niveau) acceptent jusqu'à 5 modérateurs avec un quota
de 2 (constat intermittent du rapport ; répété ici sur 10 appels simultanés).
Correctif attendu : SELECT ... FOR UPDATE sur la ligne axe/filiere/departement cible,
sérialisant comptage + écriture dans une même transaction.

M4 (arbitré par le propriétaire 2026-12-24) : un ENSEIGNANT modérateur révoqué doit
retrouver son rôle d'origine ENSEIGNANT (publication directe VALIDE), PAS ETUDIANT
(la règle littérale « remet en ETUDIANT » de la route E est remplacée). Un contrôleur
vérifie qu'un ETUDIANT modérateur révoqué reste ETUDIANT et qu'une re-nomination
fonctionne sans perdre le rôle d'origine.

Base de test uniquement (ged_enspd_test).
"""
import asyncio

import httpx
import pytest

QUOTA_AXE = 2  # seed 0002 : quota_max_moderateurs = 2 sur chaque axe


async def _nominer(client: httpx.AsyncClient, entetes: dict, id_utilisateur: int) -> httpx.Response:
    return await client.post(
        "/api/admin/moderateurs",
        headers=entetes,
        json={"id_utilisateur": id_utilisateur, "type_perimetre": "AXE", "id_cible": 3, "niveau": 3},
    )


# ------------------------------------------------------------------ M3
@pytest.mark.asyncio
async def test_m3_nominations_concurrentes_respectent_quota(client, creer_compte, creer_staff):
    """10 nominations SIMULTANEES sur (AXE 3, niveau 3) : au plus QUOTA_AXE acceptées."""
    admin = await creer_staff("99A00003", "admin.m3@enspd-udo.cm", role="ADMINISTRATEUR")
    comptes = [
        await creer_compte(f"24G40{index:03d}", f"etudiant.m3.{index}@enspd-udo.cm")
        for index in range(10)
    ]

    reponses = await asyncio.gather(
        *(_nominer(client, admin["entetes"], compte["utilisateur"]["id"]) for compte in comptes)
    )

    acceptees = [r for r in reponses if r.status_code == 201]
    refusees = [r for r in reponses if r.status_code == 409]
    autres = [r for r in reponses if r.status_code not in (201, 409)]
    assert not autres, f"Codes inattendus : {[r.status_code for r in autres]} {autres[0].text}"

    # LE DEFECT (avant correctif) : plus de QUOTA_AXE nominations acceptées.
    assert len(acceptees) <= QUOTA_AXE, (
        f"M3 reproduit : {len(acceptees)} nominations acceptées pour un quota de {QUOTA_AXE} "
        f"(course critique comptage/écriture sans verrou)."
    )
    assert len(refusees) == 10 - len(acceptees)
    assert all(r.json()["code"] == "QUOTA_EXCEEDED" for r in refusees)


@pytest.mark.asyncio
async def test_m3_patch_perimetre_verrouille_avant_comptage(client, creer_compte, creer_staff):
    """PATCH /admin/moderateurs/{id}/perimetre (route D) subit la même course : le
    correctif doit verrouiller l'entité cible AVANT le comptage hors périmètre modifié."""
    admin = await creer_staff("99A00004", "admin.m3b@enspd-udo.cm", role="ADMINISTRATEUR")
    premier = await creer_compte("24G41000", "etudiant.m3b0@enspd-udo.cm")
    second = await creer_compte("24G41001", "etudiant.m3b1@enspd-udo.cm")

    # 2 nominations successives : le groupe (AXE 3, niveau 3) est PLEIN (quota 2)
    reponse = await _nominer(client, admin["entetes"], premier["utilisateur"]["id"])
    assert reponse.status_code == 201, reponse.text
    perimetre_premier = reponse.json()["perimetre"]["id"]
    reponse = await _nominer(client, admin["entetes"], second["utilisateur"]["id"])
    assert reponse.status_code == 201, reponse.text
    perimetre_second = reponse.json()["perimetre"]["id"]

    troisieme = await creer_compte("24G41002", "etudiant.m3b2@enspd-udo.cm")

    async def _patch(entetes, id_cible, niveau):
        return await client.patch(
            f"/api/admin/moderateurs/{id_cible}/perimetre",
            headers=entetes,
            json={"id_perimetre": perimetre_premier, "type_perimetre": "AXE", "id_cible": 3, "niveau": niveau, "actif": True},
        )

    # le PATCH déplace le 1er périmètre vers (AXE 3, niveau null) — groupe différent,
    # il doit passer ; puis re-nommer le 3e dans le groupe (AXE 3, niveau 3) plein → 409
    reponse = await _patch(admin["entetes"], premier["utilisateur"]["id"], None)
    assert reponse.status_code == 200, reponse.text
    reponse = await _nominer(client, admin["entetes"], troisieme["utilisateur"]["id"])
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["quota"]["actifs"] == QUOTA_AXE

    # VRAIE course sur route D : trois périmètres DIFFÉRENTS (AXE 4, AXE 5,
    # DEPARTEMENT 1) convergent SIMULTANÉMENT vers le même groupe cible (AXE 3,
    # niveau null), vide au départ. Sans verrou, chaque comptage « hors périmètre
    # modifié » voit 0 actif -> 3 PATCH acceptés pour un quota de 2.
    cibles = []
    for index, spec in enumerate([("AXE", 4, 3), ("AXE", 5, 3), ("DEPARTEMENT", 1, None)]):
        compte = await creer_compte(f"24G43{index:03d}", f"etudiant.m3c{index}@enspd-udo.cm")
        type_p, id_c, niveau = spec
        reponse = await client.post(
            "/api/admin/moderateurs",
            headers=admin["entetes"],
            json={"id_utilisateur": compte["utilisateur"]["id"], "type_perimetre": type_p, "id_cible": id_c, "niveau": niveau},
        )
        assert reponse.status_code == 201, reponse.text
        cibles.append((reponse.json()["perimetre"]["id"], compte["utilisateur"]["id"]))

    async def _patch_vers_axe3_null(id_cible, id_perimetre):
        return await client.patch(
            f"/api/admin/moderateurs/{id_cible}/perimetre",
            headers=admin["entetes"],
            json={"id_perimetre": id_perimetre, "type_perimetre": "AXE", "id_cible": 3, "niveau": None, "actif": True},
        )

    reponses = await asyncio.gather(
        *(_patch_vers_axe3_null(id_cible, id_perimetre) for id_perimetre, id_cible in cibles)
    )
    acceptes = [r for r in reponses if r.status_code == 200]
    assert len(acceptes) <= QUOTA_AXE, (
        f"M3 reproduit sur route D : {len(acceptes)} PATCH concurrents acceptés dans le "
        f"groupe cible (AXE 3, niveau null) pour un quota de {QUOTA_AXE}."
    )


# ------------------------------------------------------------------ M4
@pytest.mark.asyncio
async def test_m4_revocation_enseignant_restaure_role(client, creer_compte, creer_staff):
    """Un ENSEIGNANT modérateur révoqué doit redevenir ENSEIGNANT (arbitrage 2026-12-24)."""
    admin = await creer_staff("99A00005", "admin.m4@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133656", "enseignant.m4@enspd-udo.cm")
    assert enseignant["utilisateur"]["role"] == "ENSEIGNANT"

    reponse = await _nominer(client, admin["entetes"], enseignant["utilisateur"]["id"])
    assert reponse.status_code == 201, reponse.text

    reponse = await client.delete(
        f"/api/admin/moderateurs/{enseignant['utilisateur']['id']}", headers=admin["entetes"]
    )
    assert reponse.status_code == 200, reponse.text

    # LE DEFECT (avant correctif) : role == "ETUDIANT" (règle littérale route E).
    assert reponse.json()["role"] == "ENSEIGNANT", (
        "M4 reproduit : la révocation d'un enseignant le remet ETUDIANT au lieu de "
        "restaurer son rôle d'origine ENSEIGNANT."
    )

    # contrôle métier : le compte restauré redevient utilisable en publication directe
    reponse = await client.get("/api/auth/me", headers=enseignant["entetes"])
    assert reponse.status_code == 200
    assert reponse.json()["role"] == "ENSEIGNANT"


@pytest.mark.asyncio
async def test_m4_revocation_etudiant_reste_etudiant(client, creer_compte, creer_staff):
    """Contrôle : un ETUDIANT modérateur révoqué reste ETUDIANT (pas de régression)."""
    admin = await creer_staff("99A00006", "admin.m4b@enspd-udo.cm", role="ADMINISTRATEUR")
    etudiant = await creer_compte("24G42000", "etudiant.m4@enspd-udo.cm")

    reponse = await _nominer(client, admin["entetes"], etudiant["utilisateur"]["id"])
    assert reponse.status_code == 201, reponse.text
    reponse = await client.delete(
        f"/api/admin/moderateurs/{etudiant['utilisateur']['id']}", headers=admin["entetes"]
    )
    assert reponse.status_code == 200
    assert reponse.json()["role"] == "ETUDIANT"


@pytest.mark.asyncio
async def test_m4_renomination_apres_revocation_conserve_origine(client, creer_compte, creer_staff):
    """Re-nommer un enseignant révoqué : MODERATEUR puis, à la révocation suivante,
    toujours ENSEIGNANT (le rôle d'origine n'est pas écrasé par la nomination)."""
    admin = await creer_staff("99A00007", "admin.m4c@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133657", "enseignant.m4c@enspd-udo.cm")

    for tour in range(2):
        reponse = await _nominer(client, admin["entetes"], enseignant["utilisateur"]["id"])
        assert reponse.status_code == 201, reponse.text
        reponse = await client.delete(
            f"/api/admin/moderateurs/{enseignant['utilisateur']['id']}", headers=admin["entetes"]
        )
        assert reponse.status_code == 200
        assert reponse.json()["role"] == "ENSEIGNANT", (
            f"Renomination tour {tour + 1} : rôle d'origine perdu à la révocation."
        )
