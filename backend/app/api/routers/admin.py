"""Routes Admin du contrat (section 6, Jalon 4) — réservées au rôle ADMINISTRATEUR :

A. GET    /admin/moderateurs                — modérateurs + périmètres + quotas (route A)
B. GET    /admin/users                      — annuaire paginé v1.1, LECTURE SEULE (route B)
C. POST   /admin/moderateurs                — nomination avec contrôle QUOTA en transaction
D. PATCH  /admin/moderateurs/{id}/perimetre — modification périmètre / mandat (contrôle quota)
E. DELETE /admin/moderateurs/{id}           — révocation (remet en ETUDIANT, règle littérale)
F. GET    /admin/journal                    — lecture paginée de journal_activite
G. GET    /admin/requetes                   — file des requêtes des modérateurs
H. POST   /admin/requetes/{id}/traiter      — traitement ACCEPTEE / REJETEE

RÈGLE DE QUOTA (contrat 4.4) : le nombre de périmètres ACTIFS (colonne actif=true) de
même (type_perimetre, id_cible, niveau renseigné ou null) est comparé au
quota_max_moderateurs de l'entité source (departement / filiere / axe ; TRONC_COMMUN vise
une filière tronc commun). Dépassement = 409 QUOTA_EXCEEDED, AUCUNE écriture.
"""
from datetime import date, datetime, timedelta, timezone

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Literal

from app.api.deps import get_db, require_role
from app.core.errors import ErreurAPI
from app.models.academic import Axe, Departement, Filiere, Promotion
from app.models.audit import JournalActivite
from app.models.document import Document, StatutDocument
from app.models.moderation import (
    Avertissement,
    CibleRequete,
    Notification,
    PerimetreModerateur,
    RequeteModerateur,
    StatutRequete,
    TypePerimetre,
)
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur
from app.schemas.admin import (
    AffectationBody,
    AffectationResponse,
    JournalItem,
    JournalResponse,
    JournalUtilisateurRef,
    ModerateurItem,
    ModerateursResponse,
    NominationBody,
    NominationResponse,
    OccupationQuota,
    PerimetreCree,
    PerimetreItem,
    PerimetrePatchBody,
    PerimetrePatchResponse,
    QuotaNiveau,
    RequerantRef,
    RequeteItem,
    RequetesResponse,
    RevocationResponse,
    TraitementBody,
    TraitementResponse,
    UtilisateurItem,
    UtilisateursResponse,
)

router = APIRouter(prefix="/admin", tags=["Admin"])

# quels rôles sont rétrogradés à MODERATEUR par une nomination (route C)
ROLES_NOMINABLES = (RoleUtilisateur.ETUDIANT, RoleUtilisateur.ENSEIGNANT)


# ------------------------------------------------------------------ moteur de périmètre/quota
def _condition_groupe_perimetre(
    type_perimetre: TypePerimetre,
    id_cible: int,
    niveau: int | None,
    *,
    hors_id_perimetre: int | None = None,
    id_utilisateur: int | None = None,
) -> sa.ColumnElement:
    """Périmètres ACTIFS d'un même groupe (type_perimetre, id_cible, niveau) —
    égalité NULL-safe sur niveau (null == null). Options : exclure un périmètre
    (contrôle quota du PATCH, « compté hors périmètre modifié ») / restreindre à un utilisateur."""
    conditions: list = [
        PerimetreModerateur.actif.is_(True),
        PerimetreModerateur.type_perimetre == type_perimetre,
        PerimetreModerateur.id_cible == id_cible,
        (
            PerimetreModerateur.niveau.is_(None)
            if niveau is None
            else PerimetreModerateur.niveau == niveau
        ),
    ]
    if hors_id_perimetre is not None:
        conditions.append(PerimetreModerateur.id != hors_id_perimetre)
    if id_utilisateur is not None:
        conditions.append(PerimetreModerateur.id_utilisateur == id_utilisateur)
    return sa.and_(*conditions)


async def _compte_actifs_groupe(
    db: AsyncSession,
    type_perimetre: TypePerimetre,
    id_cible: int,
    niveau: int | None,
    *,
    hors_id_perimetre: int | None = None,
) -> int:
    return (
        await db.scalar(
            sa.select(sa.func.count(PerimetreModerateur.id)).where(
                _condition_groupe_perimetre(
                    type_perimetre, id_cible, niveau, hors_id_perimetre=hors_id_perimetre
                )
            )
        )
    ) or 0


async def _verrouiller_cible_quota(
    db: AsyncSession, type_perimetre: TypePerimetre, id_cible: int
) -> None:
    """M3 (revue 2026-12-24) : SELECT ... FOR UPDATE sur la LIGNE de l'entité cible
    (departement / filiere / axe) AVANT le comptage du quota. Les nominations (route C)
    et PATCH de périmètre (route D) concurrentes sont ainsi sérialisées : le comptage
    d'une transaction ne peut plus être calculé avant le commit des écritures d'une
    autre (sinon 10 nominations simultanées acceptaient 6 modérateurs pour un quota
    de 2 — reproduit par tests/test_m3_m4_quota_role.py). Le verrou est posé dans la
    même transaction que le comptage + les écritures, libéré au commit/rollback."""
    if type_perimetre == TypePerimetre.DEPARTEMENT:
        requete = sa.select(Departement.id).where(Departement.id == id_cible)
    elif type_perimetre in (TypePerimetre.FILIERE, TypePerimetre.TRONC_COMMUN):
        requete = sa.select(Filiere.id).where(Filiere.id == id_cible)
    else:
        requete = sa.select(Axe.id).where(Axe.id == id_cible)
    await db.execute(requete.with_for_update())


async def _entite_cible(
    db: AsyncSession, type_perimetre: TypePerimetre, id_cible: int
) -> tuple[str, int, str] | None:
    """Résout la cible d'un périmètre : (libelle_cible, quota_max, source_quota).
    None si l'entité n'existe pas (404 INTROUVABLE côté routes). TRONC_COMMUN vise
    une filière tronc commun (id_departement NULL) — quota lu sur la filière."""
    if type_perimetre == TypePerimetre.DEPARTEMENT:
        entite = await db.get(Departement, id_cible)
        if entite is None:
            return None
        return entite.nom, entite.quota_max_moderateurs, "departement"
    if type_perimetre in (TypePerimetre.FILIERE, TypePerimetre.TRONC_COMMUN):
        entite = await db.get(Filiere, id_cible)
        if entite is None:
            return None
        return entite.nom, entite.quota_max_moderateurs, "filiere"
    if type_perimetre == TypePerimetre.AXE:
        entite = await db.get(Axe, id_cible)
        if entite is None:
            return None
        return entite.nom, entite.quota_max_moderateurs, "axe"
    return None


async def _exiger_entite_cible(db, type_perimetre, id_cible) -> tuple[str, int, str]:
    entite = await _entite_cible(db, type_perimetre, id_cible)
    if entite is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="La cible indiquee (departement / filiere / axe) n'existe pas.",
            details={"type_perimetre": type_perimetre.value, "id_cible": id_cible},
        )
    return entite


def _erreur_quota(libelle: str) -> ErreurAPI:
    return ErreurAPI(
        status_code=409,
        code="QUOTA_EXCEEDED",
        message=f"Le quota maximum de modérateurs est atteint pour {libelle}.",
        details={"libelle": libelle},
    )


def _notification(
    id_destinataire: int,
    *,
    type: str,
    titre: str,
    contenu: str | None = None,
    id_document: int | None = None,
) -> Notification:
    """Notification à un destinataire (type String(50) extensible, contrat 5.8)."""
    return Notification(
        id_destinataire=id_destinataire,
        type=type,
        titre=titre[:200],
        contenu=contenu,
        id_document=id_document,
    )


# ------------------------------------------------------------------ A. GET /admin/moderateurs
@router.get(
    "/moderateurs",
    response_model=ModerateursResponse,
    summary="Liste des modérateurs, périmètres et taux d'occupation des quotas (route A)",
)
async def lister_moderateurs(
    actifs_seulement: bool = Query(
        True, description="false : inclure aussi les mandats clos (historique)"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> ModerateursResponse:
    condition_role = Utilisateur.role == RoleUtilisateur.MODERATEUR
    total = (
        await db.scalar(sa.select(sa.func.count(Utilisateur.id)).where(condition_role))
    ) or 0
    moderateurs = (
        await db.scalars(
            sa.select(Utilisateur)
            .where(condition_role)
            .order_by(Utilisateur.nom.asc(), Utilisateur.prenom.asc(), Utilisateur.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    ids = [m.id for m in moderateurs]

    # périmètres (page) + compteur d'avertissements reçus, chargés en 2 requêtes
    perimetres_par_user: dict[int, list[PerimetreModerateur]] = {}
    avertissements_par_user: dict[int, int] = {}
    if ids:
        condition_perimetres = PerimetreModerateur.id_utilisateur.in_(ids)
        if actifs_seulement:
            condition_perimetres = sa.and_(
                condition_perimetres, PerimetreModerateur.actif.is_(True)
            )
        for perimetre in (
            await db.scalars(
                sa.select(PerimetreModerateur)
                .where(condition_perimetres)
                .order_by(PerimetreModerateur.id.asc())
            )
        ).all():
            perimetres_par_user.setdefault(perimetre.id_utilisateur, []).append(perimetre)
        lignes_avertissements = await db.execute(
            sa.select(Avertissement.id_cible, sa.func.count(Avertissement.id))
            .where(Avertissement.id_cible.in_(ids))
            .group_by(Avertissement.id_cible)
        )
        avertissements_par_user = dict(lignes_avertissements.all())

    # libellés résolus avec cache (filiere.nom / axe.nom / departement.nom)
    cache_entites: dict[tuple[TypePerimetre, int], tuple[str, int, str]] = {}

    async def _cible_avec_cache(type_p: TypePerimetre, id_cible: int):
        cle = (type_p, id_cible)
        if cle not in cache_entites:
            cache_entites[cle] = await _entite_cible(db, type_p, id_cible) or ("?", 0, "?")
        return cache_entites[cle]

    items: list[ModerateurItem] = []
    for moderateur in moderateurs:
        perimetres_item: list[PerimetreItem] = []
        for perimetre in perimetres_par_user.get(moderateur.id, []):
            libelle, _, _ = await _cible_avec_cache(perimetre.type_perimetre, perimetre.id_cible)
            perimetres_item.append(
                PerimetreItem(
                    id=perimetre.id,
                    type_perimetre=perimetre.type_perimetre.value,
                    id_cible=perimetre.id_cible,
                    libelle_cible=libelle,
                    id_axe=perimetre.id_axe,
                    niveau=perimetre.niveau,
                    actif=perimetre.actif,
                    date_designation=perimetre.date_designation,
                    date_fin_mandat=perimetre.date_fin_mandat,
                )
            )
        items.append(
            ModerateurItem(
                id_utilisateur=moderateur.id,
                matricule=moderateur.matricule,
                nom=moderateur.nom,
                prenom=moderateur.prenom,
                email=moderateur.email,
                role=moderateur.role,
                role_avant_nomination=moderateur.role_avant_nomination,
                statut_compte=moderateur.statut_compte,
                date_creation_compte=moderateur.date_creation,
                perimetres=perimetres_item,
                nombre_avertissements_recus=avertissements_par_user.get(moderateur.id, 0),
            )
        )

    # quota_par_niveau : pour chaque groupe (type, id_cible, niveau) de périmètres ACTIFS
    # existants : occupation vs quota_max de l'entité source (contrat 4.4)
    lignes_groupes = (
        await db.execute(
            sa.select(
                PerimetreModerateur.type_perimetre,
                PerimetreModerateur.id_cible,
                PerimetreModerateur.niveau,
                sa.func.count(PerimetreModerateur.id).label("actifs"),
            )
            .where(PerimetreModerateur.actif.is_(True))
            .group_by(
                PerimetreModerateur.type_perimetre,
                PerimetreModerateur.id_cible,
                PerimetreModerateur.niveau,
            )
            .order_by(PerimetreModerateur.type_perimetre, PerimetreModerateur.id_cible)
        )
    ).all()
    quota_par_niveau: list[QuotaNiveau] = []
    for type_p, id_cible, niveau, actifs in lignes_groupes:
        libelle, quota_max, source = await _cible_avec_cache(type_p, id_cible)
        quota_par_niveau.append(
            QuotaNiveau(
                type_perimetre=type_p.value,
                libelle=libelle,
                niveau=niveau,
                actifs=actifs,
                quota_max=quota_max,
                source_quota=source,
            )
        )

    return ModerateursResponse(items=items, quota_par_niveau=quota_par_niveau, total=total)


# ------------------------------------------------------------------ B. GET /admin/users (v1.1)
@router.get(
    "/users",
    response_model=UtilisateursResponse,
    summary="Annuaire paginé des utilisateurs, LECTURE SEULE (v1.1, option B) — jamais de mot_de_passe_hash",
)
async def lister_utilisateurs(
    q: str | None = Query(None, description="Recherche insensible a la casse (matricule, nom, prenom, email)"),
    role: Literal["ETUDIANT", "ENSEIGNANT", "MODERATEUR", "ADMINISTRATEUR"] | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> UtilisateursResponse:
    conditions: list = []
    if q:
        modele = f"%{q.lower()}%"
        conditions.append(
            sa.or_(
                sa.func.lower(Utilisateur.matricule).like(modele),
                sa.func.lower(Utilisateur.nom).like(modele),
                sa.func.lower(Utilisateur.prenom).like(modele),
                sa.func.lower(Utilisateur.email).like(modele),
            )
        )
    if role is not None:
        conditions.append(Utilisateur.role == RoleUtilisateur(role))
    filtre = sa.and_(*conditions) if conditions else sa.true()

    total = (
        await db.scalar(sa.select(sa.func.count(Utilisateur.id)).where(filtre))
    ) or 0
    utilisateurs = (
        await db.scalars(
            sa.select(Utilisateur)
            .where(filtre)
            .order_by(Utilisateur.nom.asc(), Utilisateur.prenom.asc(), Utilisateur.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    return UtilisateursResponse(
        items=[UtilisateurItem.model_validate(u) for u in utilisateurs],
        total=total,
        page=page,
        page_size=page_size,
    )


# ------------------------------------------------------------------ B3. PATCH /admin/utilisateurs/{id}/affectation
# ------------------------------------------------------------------ C4. POST /admin/utilisateurs/{id}/activer-enseignant
@router.post(
    "/utilisateurs/{id_utilisateur}/activer-enseignant",
    response_model=AffectationResponse,
    status_code=200,
    summary="C4 (revue 2026-12-24, arbitre « les deux ») : VALIDE un compte ENSEIGNANT "
    "vérifié resté EN_ATTENTE_VALIDATION (le compte passe ACTIF ; journal + notification)",
)
async def activer_enseignant(
    id_utilisateur: int,
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> AffectationResponse:
    cible = await db.get(Utilisateur, id_utilisateur)
    if cible is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cet utilisateur n'existe pas.",
            details={"id_utilisateur": id_utilisateur},
        )
    # seule cible valide : un ENSEIGNANT vérifié en attente de validation
    if cible.role != RoleUtilisateur.ENSEIGNANT or (
        cible.statut_compte != StatutCompte.EN_ATTENTE_VALIDATION
    ):
        raise ErreurAPI(
            status_code=409,
            code="STATUT_INCOMPATIBLE",
            message="Ce compte n'est pas un enseignant en attente de validation : rien à activer.",
            details={
                "id_utilisateur": id_utilisateur,
                "role": cible.role.value,
                "statut_compte": cible.statut_compte.value,
            },
        )

    cible.statut_compte = StatutCompte.ACTIF
    db.add(
        JournalActivite(
            id_utilisateur=_admin.id,
            action="ACTIVATION_ENSEIGNANT",
            details={"id_utilisateur_cible": cible.id, "id_admin": _admin.id},
        )
    )
    db.add(
        _notification(
            cible.id,
            type="ACTIVATION_ENSEIGNANT",
            titre="Votre compte enseignant est validé",
            contenu=(
                "Votre compte ENSEIGNANT a été vérifié puis validé par l'administration : "
                "vous pouvez vous connecter et publier directement vos documents."
            ),
        )
    )
    await db.commit()
    await db.refresh(cible)
    return AffectationResponse(
        id=cible.id,
        matricule=cible.matricule,
        role=cible.role.value,
        id_promotion=cible.id_promotion,
        id_departement=cible.id_departement,
    )


# ------------------------------------------------------------------ B3. PATCH /admin/utilisateurs/{id}/affectation
@router.patch(
    "/utilisateurs/{id_utilisateur}/affectation",
    response_model=AffectationResponse,
    summary="B3 (revue 2026-12-24) : rattachement promotion/département d'un compte (correction a posteriori)",
)
async def affecter_utilisateur(
    id_utilisateur: int,
    payload: AffectationBody,
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> AffectationResponse:
    cible = await db.get(Utilisateur, id_utilisateur)
    if cible is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cet utilisateur n'existe pas.",
            details={"id_utilisateur": id_utilisateur},
        )
    if payload.id_promotion is None and payload.id_departement is None:
        raise ErreurAPI(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Fournir au moins id_promotion ou id_departement.",
            details={"champ": "id_promotion"},
        )
    if payload.id_promotion is not None and await db.get(Promotion, payload.id_promotion) is None:
        raise ErreurAPI(
            status_code=404,
            code="PROMOTION_INTROUVABLE",
            message="La promotion indiquée n'existe pas.",
            details={"champ": "id_promotion", "valeur": payload.id_promotion},
        )
    if (
        payload.id_departement is not None
        and await db.get(Departement, payload.id_departement) is None
    ):
        raise ErreurAPI(
            status_code=404,
            code="DEPARTEMENT_INTROUVABLE",
            message="Le département indiqué n'existe pas.",
            details={"champ": "id_departement", "valeur": payload.id_departement},
        )

    cible.id_promotion = payload.id_promotion
    cible.id_departement = payload.id_departement
    db.add(
        JournalActivite(
            id_utilisateur=_admin.id,
            action="ACTUALISATION_AFFECTATION",
            details={
                "id_utilisateur_cible": cible.id,
                "id_promotion": payload.id_promotion,
                "id_departement": payload.id_departement,
            },
        )
    )
    await db.commit()
    await db.refresh(cible)
    return AffectationResponse(
        id=cible.id,
        matricule=cible.matricule,
        role=cible.role.value,
        id_promotion=cible.id_promotion,
        id_departement=cible.id_departement,
    )


# ------------------------------------------------------------------ C. POST /admin/moderateurs
@router.post(
    "/moderateurs",
    response_model=NominationResponse,
    status_code=201,
    summary="Nomme un modérateur avec un périmètre (contrôle QUOTA en transaction, contrat 4.4)",
)
async def nommer_moderateur(
    payload: NominationBody,
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> NominationResponse:
    utilisateur = await db.get(Utilisateur, payload.id_utilisateur)
    if utilisateur is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cet utilisateur n'existe pas.",
            details={"id_utilisateur": payload.id_utilisateur},
        )
    if utilisateur.role == RoleUtilisateur.ADMINISTRATEUR:
        # on ne rétrograde pas un administrateur via la nomination
        raise ErreurAPI(
            status_code=409,
            code="ROLE_INCOMPATIBLE",
            message="Cet utilisateur est deja ADMINISTRATEUR : la nomination n'est pas possible.",
            details={"id_utilisateur": utilisateur.id, "role": utilisateur.role.value},
        )

    type_perimetre = TypePerimetre(payload.type_perimetre)
    libelle, quota_max, _source = await _exiger_entite_cible(
        db, type_perimetre, payload.id_cible
    )
    # M3 : verrou d'intégrité AVANT le comptage (cf. _verrouiller_cible_quota)
    await _verrouiller_cible_quota(db, type_perimetre, payload.id_cible)
    # TRONC_COMMUN exige niveau (même règle que le script du Jalon 3)
    if type_perimetre == TypePerimetre.TRONC_COMMUN and payload.niveau is None:
        raise ErreurAPI(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Le champ niveau est obligatoire pour un perimetre TRONC_COMMUN.",
            details={"champ": "niveau"},
        )
    # date_fin_mandat, si fournie, doit etre FUTURE (422 sinon — testée)
    if payload.date_fin_mandat is not None and payload.date_fin_mandat <= date.today():
        raise ErreurAPI(
            status_code=422,
            code="VALIDATION_ERROR",
            message="La date_fin_mandat doit etre future (posterieure au jour courant).",
            details={"champ": "date_fin_mandat", "valeur": str(payload.date_fin_mandat)},
        )

    # CONTRÔLE DE QUOTA EN TRANSACTION (contrat 4.4) : AUCUNE écriture si dépassement
    actifs = await _compte_actifs_groupe(
        db, type_perimetre, payload.id_cible, payload.niveau
    )
    if actifs >= quota_max:
        raise _erreur_quota(libelle)

    perimetre = PerimetreModerateur(
        id_utilisateur=utilisateur.id,
        type_perimetre=type_perimetre,
        id_cible=payload.id_cible,
        niveau=payload.niveau,
        id_axe=payload.id_axe,
        actif=True,
        date_fin_mandat=payload.date_fin_mandat,
    )
    db.add(perimetre)
    if utilisateur.role in ROLES_NOMINABLES:
        # M4 (arbitrage 2026-12-24) : conserver le rôle d'origine pour la révocation
        utilisateur.role_avant_nomination = utilisateur.role.value
        utilisateur.role = RoleUtilisateur.MODERATEUR

    # Journalisation OBLIGATOIRE (contrat 5.8) + notification à l'intéressé
    db.add(
        JournalActivite(
            id_utilisateur=_admin.id,
            action="NOMINATION_MODERATEUR",
            details={
                "id_utilisateur": utilisateur.id,
                "type_perimetre": type_perimetre.value,
                "id_cible": payload.id_cible,
                "niveau": payload.niveau,
                "id_admin": _admin.id,
            },
        )
    )
    db.add(
        _notification(
            utilisateur.id,
            type="NOMINATION_MODERATEUR",
            titre="Vous êtes nommé modérateur",
            contenu=(
                f"Vous avez ete nomme moderateur pour {libelle}"
                + (f" (niveau {payload.niveau})" if payload.niveau is not None else "")
                + "."
            ),
        )
    )
    await db.commit()
    await db.refresh(perimetre)
    await db.refresh(utilisateur)

    return NominationResponse(
        id_utilisateur=utilisateur.id,
        role=utilisateur.role,
        perimetre=PerimetreCree(
            id=perimetre.id,
            type_perimetre=perimetre.type_perimetre.value,
            id_cible=perimetre.id_cible,
            libelle_cible=libelle,
            niveau=perimetre.niveau,
            date_fin_mandat=perimetre.date_fin_mandat,
        ),
        quota=OccupationQuota(actifs=actifs + 1, quota_max=quota_max),
    )


def _notification(
    id_destinataire: int, *, type: str, titre: str, contenu: str | None = None,
    id_document: int | None = None,
):
    from app.models.moderation import Notification

    return Notification(
        id_destinataire=id_destinataire,
        type=type,
        titre=titre[:200],
        contenu=contenu,
        id_document=id_document,
    )


# ------------------------------------------------------------------ D. PATCH /admin/moderateurs/{id}/perimetre
@router.patch(
    "/moderateurs/{id}/perimetre",
    response_model=PerimetrePatchResponse,
    summary="Modifie un périmètre / la date de fin de mandat (contrôle quota hors périmètre modifié)",
)
async def modifier_perimetre(
    id: int,
    payload: PerimetrePatchBody,
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> PerimetrePatchResponse:
    utilisateur = await db.get(Utilisateur, id)
    perimetre = await db.get(PerimetreModerateur, payload.id_perimetre)
    if utilisateur is None or perimetre is None or perimetre.id_utilisateur != id:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Ce perimetre n'existe pas ou n'appartient pas a cet utilisateur.",
            details={"id_utilisateur": id, "id_perimetre": payload.id_perimetre},
        )

    type_perimetre = TypePerimetre(payload.type_perimetre)
    libelle, quota_max, _source = await _exiger_entite_cible(
        db, type_perimetre, payload.id_cible
    )

    # contrôle QUOTA du NOUVEAU périmètre, compté HORS le périmètre modifié (si actif)
    # M3 : verrou d'intégrité sur l'entité cible AVANT le comptage
    if payload.actif:
        await _verrouiller_cible_quota(db, type_perimetre, payload.id_cible)
        actifs_hors = await _compte_actifs_groupe(
            db, type_perimetre, payload.id_cible, payload.niveau,
            hors_id_perimetre=perimetre.id,
        )
        if actifs_hors >= quota_max:
            raise _erreur_quota(libelle)

    avant = {
        "type_perimetre": perimetre.type_perimetre.value,
        "id_cible": perimetre.id_cible,
        "niveau": perimetre.niveau,
        "id_axe": perimetre.id_axe,
        "actif": perimetre.actif,
        "date_fin_mandat": str(perimetre.date_fin_mandat) if perimetre.date_fin_mandat else None,
    }
    etait_actif = perimetre.actif

    perimetre.type_perimetre = type_perimetre
    perimetre.id_cible = payload.id_cible
    perimetre.niveau = payload.niveau
    perimetre.id_axe = payload.id_axe
    perimetre.actif = payload.actif
    # Semantique PATCH stricte (revue propriétaire 2026-12-23) : date_fin_mandat OMIS
    # du corps = valeur actuelle INCHANGEE (aucun effacement silencieux — ex. on
    # désactive un périmètre sans vouloir toucher le mandat) ; `date_fin_mandat: null`
    # EXPLICITE = effacement volontaire du mandat. Les coordonnées du périmètre
    # (type_perimetre, id_cible, niveau, id_axe) restent en remplacement : le client
    # les renvoie comme à la nomination (le contrôle QUOTA les utilise tels quels).
    if "date_fin_mandat" in payload.model_fields_set:
        perimetre.date_fin_mandat = payload.date_fin_mandat
    # actif=false OU date_fin_mandat passee = fin de mandat EFFECTIVE : la lecture
    # (charger_perimetres_en_mandat, Jalon 3) sort déjà le mandat expiré de la file.

    apres = {
        "type_perimetre": perimetre.type_perimetre.value,
        "id_cible": perimetre.id_cible,
        "niveau": perimetre.niveau,
        "id_axe": perimetre.id_axe,
        "actif": perimetre.actif,
        "date_fin_mandat": str(perimetre.date_fin_mandat) if perimetre.date_fin_mandat else None,
    }
    db.add(
        JournalActivite(
            id_utilisateur=_admin.id,
            action="MODIFICATION_PERIMETRE",
            details={
                "id_utilisateur": id,
                "id_perimetre": perimetre.id,
                "avant": avant,
                "apres": apres,
                "id_admin": _admin.id,
            },
        )
    )
    if etait_actif and not payload.actif:
        db.add(
            _notification(
                id,
                type="MODIFICATION_PERIMETRE",
                titre="Fin de votre mandat de modérateur",
                contenu=(
                    f"Votre perimetre {libelle} a ete desactive par l'administration : "
                    "vous ne figurez plus dans la file de moderation pour cette cible."
                ),
            )
        )
    await db.commit()
    await db.refresh(perimetre)

    actifs = await _compte_actifs_groupe(
        db, type_perimetre, payload.id_cible, payload.niveau
    )
    return PerimetrePatchResponse(
        id_perimetre=perimetre.id,
        actif=perimetre.actif,
        date_fin_mandat=perimetre.date_fin_mandat,
        quota=OccupationQuota(actifs=actifs, quota_max=quota_max),
    )


# ------------------------------------------------------------------ E. DELETE /admin/moderateurs/{id}
@router.delete(
    "/moderateurs/{id}",
    response_model=RevocationResponse,
    summary="Révoque un modérateur : ferme ses mandats et restaure son rôle d'origine (M4, arbitrage 2026-12-24)",
)
async def revoquer_moderateur(
    id: int,
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> RevocationResponse:
    utilisateur = await db.get(Utilisateur, id)
    if utilisateur is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cet utilisateur n'existe pas.",
            details={"id_utilisateur": id},
        )
    if utilisateur.role != RoleUtilisateur.MODERATEUR:
        raise ErreurAPI(
            status_code=409,
            code="PAS_MODERATEUR",
            message="Cet utilisateur n'est pas moderateur : rien a revoquer.",
            details={"id_utilisateur": id, "role": utilisateur.role.value},
        )

    actifs = (
        await db.scalars(
            sa.select(PerimetreModerateur).where(
                PerimetreModerateur.id_utilisateur == id,
                PerimetreModerateur.actif.is_(True),
            )
        )
    ).all()
    for perimetre in actifs:
        perimetre.actif = False
        perimetre.date_fin_mandat = date.today()

    # M4 (revue 2026-12-24, ARBITRÉ par le propriétaire) : la règle littérale
    # « remet en ETUDIANT » (route E du contrat) est remplacée par la restauration du
    # rôle d'ORIGINE mémorisé à la nomination — un ENSEIGNANT révoqué redevient
    # ENSEIGNANT (il retrouve sa publication directe VALIDE), un ETUDIANT reste
    # ETUDIANT. Fallback ETUDIANT pour les comptes sans rôle mémorisé (créés avant
    # la migration 0006).
    role_restaure = RoleUtilisateur.ETUDIANT
    if utilisateur.role_avant_nomination in (r.value for r in RoleUtilisateur):
        role_restaure = RoleUtilisateur(utilisateur.role_avant_nomination)
    utilisateur.role = role_restaure
    utilisateur.role_avant_nomination = None

    db.add(
        JournalActivite(
            id_utilisateur=_admin.id,
            action="REVOCATION_MODERATEUR",
            details={
                "id_utilisateur": id,
                "perimetres_desactives": len(actifs),
                "role_restaure": role_restaure.value,
                "id_admin": _admin.id,
            },
        )
    )
    db.add(
        _notification(
            id,
            type="REVOCATION_MODERATEUR",
            titre="Votre mandat de modérateur est terminé",
            contenu="Votre mandat de moderateur a ete revoke par l'administration.",
        )
    )
    await db.commit()
    await db.refresh(utilisateur)

    return RevocationResponse(
        id_utilisateur=utilisateur.id,
        role=utilisateur.role.value,
        perimetres_desactives=len(actifs),
    )


# ------------------------------------------------------------------ F. GET /admin/journal
@router.get(
    "/journal",
    response_model=JournalResponse,
    summary="Lecture paginée de journal_activite (tri date_action DESC, filtres action/id_utilisateur/depuis/jusqua)",
)
async def lire_journal(
    action: str | None = Query(None, description="Préfixe d'action (ex. ARCHIVAGE)"),
    id_utilisateur: int | None = Query(None),
    depuis: date | None = Query(None, description="Date ISO — actions à partir de ce jour"),
    jusqua: date | None = Query(None, description="Date ISO — actions jusqu'à ce jour inclus"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> JournalResponse:
    conditions: list = []
    if action:
        conditions.append(JournalActivite.action.ilike(f"{action}%"))
    if id_utilisateur is not None:
        conditions.append(JournalActivite.id_utilisateur == id_utilisateur)
    if depuis is not None:
        conditions.append(JournalActivite.date_action >= datetime.combine(depuis, datetime.min.time()))
    if jusqua is not None:
        conditions.append(
            JournalActivite.date_action < datetime.combine(jusqua, datetime.min.time()) + timedelta(days=1)
        )
    filtre = sa.and_(*conditions) if conditions else sa.true()

    total = (
        await db.scalar(sa.select(sa.func.count(JournalActivite.id)).where(filtre))
    ) or 0
    entrees = (
        await db.scalars(
            sa.select(JournalActivite)
            .where(filtre)
            .order_by(JournalActivite.date_action.desc(), JournalActivite.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    utilisateurs: dict[int, Utilisateur] = {}
    ids = {e.id_utilisateur for e in entrees if e.id_utilisateur is not None}
    if ids:
        for u in (
            await db.scalars(sa.select(Utilisateur).where(Utilisateur.id.in_(ids)))
        ).all():
            utilisateurs[u.id] = u

    items = [
        JournalItem(
            id=entree.id,
            action=entree.action,
            details=entree.details or {},
            date_action=entree.date_action,
            utilisateur=(
                JournalUtilisateurRef.model_validate(utilisateurs[entree.id_utilisateur])
                if entree.id_utilisateur in utilisateurs
                else None
            ),
        )
        for entree in entrees
    ]
    return JournalResponse(items=items, total=total, page=page, page_size=page_size)


# ------------------------------------------------------------------ G. GET /admin/requetes
async def _resume_cible(db: AsyncSession, cible: CibleRequete, id_cible: int) -> str:
    """Titre du document ou nom/matricule/role du compte visé."""
    if cible == CibleRequete.DOCUMENT:
        document = await db.get(Document, id_cible)
        if document is None:
            return f"Document #{id_cible} (introuvable)"
        return document.titre
    compte = await db.get(Utilisateur, id_cible)
    if compte is None:
        return f"Compte #{id_cible} (introuvable)"
    return f"{compte.nom} {compte.prenom} ({compte.matricule}, {compte.role.value})"


@router.get(
    "/requetes",
    response_model=RequetesResponse,
    summary="File des requêtes des modérateurs (tri date_creation ASC : la plus ancienne d'abord)",
)
async def lister_requetes(
    statut: Literal["EN_ATTENTE", "ACCEPTEE", "REJETEE"] = Query("EN_ATTENTE"),
    cible: Literal["DOCUMENT", "COMPTE"] | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> RequetesResponse:
    conditions: list = [RequeteModerateur.statut == StatutRequete(statut)]
    if cible is not None:
        conditions.append(RequeteModerateur.cible == CibleRequete(cible))
    filtre = sa.and_(*conditions)

    total = (
        await db.scalar(sa.select(sa.func.count(RequeteModerateur.id)).where(filtre))
    ) or 0
    requetes = (
        await db.scalars(
            sa.select(RequeteModerateur)
            .where(filtre)
            .order_by(RequeteModerateur.date_creation.asc(), RequeteModerateur.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    requerants: dict[int, Utilisateur] = {}
    ids_requerants = {r.id_requerant for r in requetes}
    if ids_requerants:
        for u in (
            await db.scalars(sa.select(Utilisateur).where(Utilisateur.id.in_(ids_requerants)))
        ).all():
            requerants[u.id] = u

    items: list[RequeteItem] = []
    for requete in requetes:
        items.append(
            RequeteItem(
                id=requete.id,
                cible=requete.cible.value,
                id_cible=requete.id_cible,
                resume_cible=await _resume_cible(db, requete.cible, requete.id_cible),
                motif=requete.motif,
                statut=requete.statut.value,
                requerant=RequerantRef.model_validate(requerants[requete.id_requerant]),
                id_admin_traitant=requete.id_admin_traitant,
                commentaire_admin=requete.commentaire_admin,
                date_creation=requete.date_creation,
                date_traitement=requete.date_traitement,
            )
        )
    return RequetesResponse(items=items, total=total, page=page, page_size=page_size)


# ------------------------------------------------------------------ H. POST /admin/requetes/{id}/traiter
@router.post(
    "/requetes/{id}/traiter",
    response_model=TraitementResponse,
    summary="Traite une requête : ACCEPTEE (archive document / suspend compte) ou REJETEE — 409 DEJA_TRAITEE",
)
async def traiter_requete(
    id: int,
    payload: TraitementBody,
    _admin: Utilisateur = Depends(require_role(RoleUtilisateur.ADMINISTRATEUR)),
    db: AsyncSession = Depends(get_db),
) -> TraitementResponse:
    requete = await db.get(RequeteModerateur, id)
    if requete is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cette requete n'existe pas.",
            details={"id_requete": id},
        )
    if requete.statut != StatutRequete.EN_ATTENTE:
        raise ErreurAPI(
            status_code=409,
            code="DEJA_TRAITEE",
            message="Cette requete a deja ete traitee.",
            details={"id_requete": requete.id, "statut_actuel": requete.statut.value},
        )

    effet = "AUCUN"
    if payload.decision == "ACCEPTEE":
        if requete.cible == CibleRequete.DOCUMENT:
            # SUPPRESSION LOGIQUE : statut ARCHIVE, aucune version détruite,
            # aucun fichier supprimé (cohérent avec l'archivage du contrat)
            document = await db.get(Document, requete.id_cible)
            if document is None:
                raise ErreurAPI(
                    status_code=404,
                    code="INTROUVABLE",
                    message="Le document vise par cette requete n'existe plus.",
                    details={"id_document": requete.id_cible},
                )
            document.statut = StatutDocument.ARCHIVE
            db.add(
                _notification(
                    document.id_auteur,
                    type="SUPPRESSION_DOCUMENT",
                    titre=f"Document retiré : {document.titre}",
                    contenu=requete.motif,
                    id_document=document.id,
                )
            )
            db.add(
                JournalActivite(
                    id_utilisateur=_admin.id,
                    action="SUPPRESSION_DOCUMENT_REQUETE",
                    details={
                        "id_requete": requete.id,
                        "id_document": document.id,
                        "id_admin": _admin.id,
                    },
                )
            )
            effet = "DOCUMENT_ARCHIVE"
        else:
            compte = await db.get(Utilisateur, requete.id_cible)
            if compte is None:
                raise ErreurAPI(
                    status_code=404,
                    code="INTROUVABLE",
                    message="Le compte vise par cette requete n'existe plus.",
                    details={"id_utilisateur": requete.id_cible},
                )
            compte.statut_compte = StatutCompte.SUSPENDU
            db.add(
                _notification(
                    compte.id,
                    type="SUSPENSION",
                    titre="Votre compte est suspendu",
                    contenu=requete.motif,
                )
            )
            db.add(
                JournalActivite(
                    id_utilisateur=_admin.id,
                    action="SUSPENSION_COMPTE_REQUETE",
                    details={
                        "id_requete": requete.id,
                        "id_utilisateur": compte.id,
                        "id_admin": _admin.id,
                    },
                )
            )
            effet = "COMPTE_SUSPENDU"

        db.add(
            _notification(
                requete.id_requerant,
                type="REQUETE_TRAITEE",
                titre="Votre requête a été acceptée",
                contenu=payload.commentaire_admin,
            )
        )
    else:  # REJETEE : notification au requérant SEULEMENT, aucun autre effet
        db.add(
            _notification(
                requete.id_requerant,
                type="REQUETE_TRAITEE",
                titre="Votre requête a été rejetée",
                contenu=payload.commentaire_admin,
            )
        )

    requete.statut = StatutRequete(payload.decision)
    requete.id_admin_traitant = _admin.id
    requete.commentaire_admin = payload.commentaire_admin
    requete.date_traitement = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(requete)
    return TraitementResponse(id=requete.id, statut=requete.statut.value, effet=effet)
