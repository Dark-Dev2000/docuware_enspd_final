"""Routes Modération du contrat (section 6, Jalons 3-4) :
GET  /moderation/queue — file des documents EN_ATTENTE du périmètre du modérateur
     (ADMINISTRATEUR : tout), tri date_depot ASC (le plus ancien d'abord).
POST /moderation/requetes — (Jalon 4, route I) suggestion de suppression de DOCUMENT
     ou de suspension de COMPTE à l'administration (MODERATEUR exclusivement).
POST /moderation/avertissements — (Jalon 4, route J) avertir ou suspendre un
     utilisateur en cas de récidive (MODERATEUR / ADMINISTRATEUR).

RÈGLE DE PÉRIMÈTRE (serveur, testée) — un périmètre compte s'il est actif
(actif=true ET date_fin_mandat nulle ou future, cf. charger_perimetres_en_mandat).
Dérivation « filière effective » identique à l'explorateur :
  filiere_effective = coalesce(axe_du_document.id_filiere, axe_du_module.id_filiere, module.id_filiere)
  axe_effectif      = coalesce(document.id_axe, module.id_axe)
  * TRONC_COMMUN (id_cible = id filière tronc commun, niveau) : filiere_effective == id_cible
    ET promotion.niveau == niveau ;
  * FILIERE (id_cible, niveau optionnel) : filiere_effective == id_cible
    (ET promotion.niveau == niveau si renseigné) ;
  * AXE (id_cible, niveau optionnel) : axe_effectif == id_cible
    (ET promotion.niveau == niveau si renseigné) ;
  * DEPARTEMENT (id_cible) : Filiere.id_departement == id_cible via filiere_effective.
Plusieurs périmètres actifs = UNION des files. Un document hors périmètre n'apparaît
jamais dans la queue. MODERATEUR sans périmètre actif -> 200 liste vide (pas une erreur).
"""
import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import charger_perimetres_en_mandat, get_db, require_role
from app.api.routers.admin import _resume_cible
from app.core.errors import ErreurAPI
from app.models.academic import Axe, Filiere, Module, Promotion
from app.models.audit import JournalActivite
from app.models.document import Document, StatutDocument, VersionDocument
from app.models.moderation import (
    Avertissement,
    CibleRequete,
    NatureAvertissement,
    Notification,
    PerimetreModerateur,
    RequeteModerateur,
    StatutRequete,
    TypePerimetre,
)
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur
from app.schemas.admin import (
    AvertissementBody,
    AvertissementResponse,
    RequeteBody,
    RequeteCreeeResponse,
)
from app.schemas.document import (
    AuteurRef,
    AxeRef,
    ModuleRef,
    PromotionRef,
    TypeRef,
)
from app.schemas.moderation import DocumentQueueItem, QueueResponse

router = APIRouter(prefix="/moderation", tags=["Modération"])


# ------------------------------------------------------------------ dérivation partagée
def _derivation_perimetre() -> tuple:
    """Aliases et expressions de la derivation filiere/axe effectifs d'un document
    (mêmes expressions que l'explorateur) : retourne (filiere_effective, axe_effectif,
    axe_doc, axe_mod, fil_eff) — fil_eff est la filiere effective (pour DEPARTEMENT),
    a JOINDRE explicitement dans la requete (filiere_effective == fil_eff.id)."""
    axe_doc = sa.orm.aliased(Axe)  # axe cible par le document
    axe_mod = sa.orm.aliased(Axe)  # axe porte par le module
    fil_eff = sa.orm.aliased(Filiere)  # filiere effective (pour DEPARTEMENT)
    filiere_effective = sa.func.coalesce(axe_doc.id_filiere, axe_mod.id_filiere, Module.id_filiere)
    axe_effectif = sa.func.coalesce(Document.id_axe, Module.id_axe)
    return filiere_effective, axe_effectif, axe_doc, axe_mod, fil_eff


async def couvre_document(
    db: AsyncSession, perimetres: list[PerimetreModerateur], document: Document
) -> bool:
    """Miroir Python de la regle de perimetre SQL : True si UN des perimetres actifs
    du moderateur couvre le document (UNION des perimetres)."""
    module = await db.get(Module, document.id_module)
    promotion = await db.get(Promotion, document.id_promotion)
    axe_doc = await db.get(Axe, document.id_axe) if document.id_axe is not None else None
    axe_mod = (
        await db.get(Axe, module.id_axe)
        if module is not None and module.id_axe is not None
        else None
    )
    id_filiere_effective = (
        axe_doc.id_filiere
        if axe_doc is not None
        else (axe_mod.id_filiere if axe_mod is not None else (module.id_filiere if module else None))
    )
    id_axe_effectif = document.id_axe or (module.id_axe if module is not None else None)

    for perimetre in perimetres:
        niveau = perimetre.niveau
        if perimetre.type_perimetre == TypePerimetre.TRONC_COMMUN:
            # contrat : id_cible = id filiere tronc commun ET promotion.niveau == niveau
            if id_filiere_effective == perimetre.id_cible and promotion.niveau == niveau:
                return True
        elif perimetre.type_perimetre == TypePerimetre.FILIERE:
            if id_filiere_effective == perimetre.id_cible and (
                niveau is None or promotion.niveau == niveau
            ):
                return True
        elif perimetre.type_perimetre == TypePerimetre.AXE:
            if id_axe_effectif == perimetre.id_cible and (
                niveau is None or promotion.niveau == niveau
            ):
                return True
        elif perimetre.type_perimetre == TypePerimetre.DEPARTEMENT:
            filiere = (
                await db.get(Filiere, id_filiere_effective) if id_filiere_effective else None
            )
            if filiere is not None and filiere.id_departement == perimetre.id_cible:
                return True
    return False


def _branches_perimetres(
    perimetres: list[PerimetreModerateur], filiere_effective, axe_effectif, fil_eff
) -> list:
    """Conditions SQL de l'UNION des perimetres (meme regle que couvre_document).
    ATTENTION : fil_eff doit etre le MEME alias que celui jointe dans la requete
    (filiere_effective == fil_eff.id) — sinon produit cartésien."""
    branches: list = []
    for perimetre in perimetres:
        niveau = perimetre.niveau
        if perimetre.type_perimetre == TypePerimetre.TRONC_COMMUN:
            branches.append(
                sa.and_(
                    filiere_effective == perimetre.id_cible,
                    Promotion.niveau == niveau,
                )
            )
        elif perimetre.type_perimetre == TypePerimetre.FILIERE:
            condition = filiere_effective == perimetre.id_cible
            if niveau is not None:
                condition = sa.and_(condition, Promotion.niveau == niveau)
            branches.append(condition)
        elif perimetre.type_perimetre == TypePerimetre.AXE:
            condition = axe_effectif == perimetre.id_cible
            if niveau is not None:
                condition = sa.and_(condition, Promotion.niveau == niveau)
            branches.append(condition)
        elif perimetre.type_perimetre == TypePerimetre.DEPARTEMENT:
            branches.append(fil_eff.id_departement == perimetre.id_cible)
    return branches


# ------------------------------------------------------------------ GET /moderation/queue
@router.get(
    "/queue",
    response_model=QueueResponse,
    summary="File des documents EN_ATTENTE du perimetre du moderateur (le plus ancien d'abord)",
)
async def file_moderation(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    utilisateur_courant: Utilisateur = Depends(
        require_role(RoleUtilisateur.MODERATEUR, RoleUtilisateur.ADMINISTRATEUR)
    ),
    db: AsyncSession = Depends(get_db),
) -> QueueResponse:
    filiere_effective, axe_effectif, axe_doc, axe_mod, fil_eff = _derivation_perimetre()
    version_attente = sa.orm.aliased(VersionDocument)  # la version EN_ATTENTE ciblee

    def _joins(requete):
        return (
            requete
            .join(Module, Document.id_module == Module.id)
            .join(Promotion, Document.id_promotion == Promotion.id)
            .outerjoin(axe_doc, Document.id_axe == axe_doc.id)
            .outerjoin(axe_mod, Module.id_axe == axe_mod.id)
            .outerjoin(fil_eff, filiere_effective == fil_eff.id)
            # la version ciblee par la decision = version COURANTE EN_ATTENTE
            # (jointure 1:1 via id_version_courante : jamais de multiplication de lignes)
            .join(
                version_attente,
                sa.and_(
                    version_attente.id == Document.id_version_courante,
                    version_attente.statut == StatutDocument.EN_ATTENTE,
                ),
            )
        )

    conditions: list = [Document.statut == StatutDocument.EN_ATTENTE]

    if utilisateur_courant.role != RoleUtilisateur.ADMINISTRATEUR:
        perimetres = await charger_perimetres_en_mandat(db, utilisateur_courant.id)
        branches = _branches_perimetres(
            perimetres, filiere_effective, axe_effectif, fil_eff
        )
        # MODERATEUR sans perimetre actif -> 200 liste vide (pas une erreur)
        if not branches:
            return QueueResponse(items=[], total=0, page=page, page_size=page_size)
        conditions.append(sa.or_(*branches))

    condition_globale = sa.and_(*conditions)

    total = (
        await db.execute(
            _joins(sa.select(sa.func.count(Document.id))).where(condition_globale)
        )
    ).scalar_one()
    documents = (
        await db.scalars(
            _joins(sa.select(Document))
            .where(condition_globale)
            .options(
                sa.orm.selectinload(Document.type_doc),
                sa.orm.selectinload(Document.module_ref),
                sa.orm.selectinload(Document.promotion_ref),
                sa.orm.selectinload(Document.axe_ref),
                sa.orm.selectinload(Document.auteur),
            )
            # le plus ancien d'abord (date_depot de la version EN_ATTENTE ciblee)
            .order_by(version_attente.date_depot.asc(), Document.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    # recharger la version ciblee de chaque document (version courante EN_ATTENTE)
    versions_attente = {
        v.id: v
        for v in (
            await db.scalars(
                sa.select(VersionDocument).where(
                    VersionDocument.id.in_(
                        [d.id_version_courante for d in documents if d.id_version_courante]
                    )
                )
            )
        ).all()
    }

    items: list[DocumentQueueItem] = []
    for document in documents:
        version = versions_attente[document.id_version_courante]
        items.append(
            DocumentQueueItem(
                id=document.id,
                titre=document.titre,
                statut=document.statut,
                badge_source=document.badge_source,
                visibilite=document.visibilite,
                origine=document.origine,
                type=TypeRef.model_validate(document.type_doc),
                module=ModuleRef.model_validate(document.module_ref),
                promotion=PromotionRef.model_validate(document.promotion_ref),
                axe=AxeRef.model_validate(document.axe_ref)
                if document.axe_ref is not None
                else None,
                auteur=AuteurRef.model_validate(document.auteur),
                taille=version.taille_octets,
                date_depot=version.date_depot,
                # la file ne liste que des EN_ATTENTE : jamais de progression OCR ici
                progression_ocr=None,
                id_version=version.id,
                commentaire=version.commentaire,
            )
        )

    return QueueResponse(items=items, total=total, page=page, page_size=page_size)


# ------------------------------------------------------------------ I. POST /moderation/requetes (Jalon 4)
@router.post(
    "/requetes",
    response_model=RequeteCreeeResponse,
    status_code=201,
    summary="Suggestion à l'administration : suppression de DOCUMENT ou suspension de COMPTE (MODERATEUR exclusivement)",
)
async def suggerer_requete(
    payload: RequeteBody,
    utilisateur_courant: Utilisateur = Depends(require_role(RoleUtilisateur.MODERATEUR)),
    db: AsyncSession = Depends(get_db),
) -> RequeteCreeeResponse:
    cible = CibleRequete(payload.cible)
    if cible == CibleRequete.DOCUMENT:
        vise = await db.get(Document, payload.id_cible)
        if vise is None:
            raise ErreurAPI(
                status_code=404,
                code="INTROUVABLE",
                message="Le document vise n'existe pas.",
                details={"id_document": payload.id_cible},
            )
    else:
        vise = await db.get(Utilisateur, payload.id_cible)
        if vise is None:
            raise ErreurAPI(
                status_code=404,
                code="INTROUVABLE",
                message="Le compte vise n'existe pas.",
                details={"id_utilisateur": payload.id_cible},
            )

    # une seule requete EN_ATTENTE par modérateur sur la MÊME cible (409 sinon)
    doublon = (
        await db.scalar(
            sa.select(sa.func.count(RequeteModerateur.id)).where(
                RequeteModerateur.id_requerant == utilisateur_courant.id,
                RequeteModerateur.cible == cible,
                RequeteModerateur.id_cible == payload.id_cible,
                RequeteModerateur.statut == StatutRequete.EN_ATTENTE,
            )
        )
    ) or 0
    if doublon > 0:
        raise ErreurAPI(
            status_code=409,
            code="REQUETE_EXISTANTE",
            message=(
                "Vous avez deja une requete EN_ATTENTE sur cette cible : "
                "attendez son traitement avant d'en suggerer une autre."
            ),
            details={"cible": cible.value, "id_cible": payload.id_cible},
        )

    requete = RequeteModerateur(
        id_requerant=utilisateur_courant.id,
        cible=cible,
        id_cible=payload.id_cible,
        motif=payload.motif,
        statut=StatutRequete.EN_ATTENTE,
    )
    db.add(requete)
    await db.flush()  # requete.id

    resume = await _resume_cible(db, cible, payload.id_cible)
    # notification à CHAQUE ADMINISTRATEUR
    administrateurs = (
        await db.scalars(
            sa.select(Utilisateur).where(Utilisateur.role == RoleUtilisateur.ADMINISTRATEUR)
        )
    ).all()
    for administrateur in administrateurs:
        db.add(
            Notification(
                id_destinataire=administrateur.id,
                type="NOUVELLE_REQUETE",
                titre=f"Requête de {cible.value} : {resume}"[:200],
                contenu=payload.motif,
                id_document=payload.id_cible if cible == CibleRequete.DOCUMENT else None,
            )
        )
    db.add(
        JournalActivite(
            id_utilisateur=utilisateur_courant.id,
            action="SUGGESTION_REQUETE",
            details={
                "id_requete": requete.id,
                "cible": cible.value,
                "id_cible": payload.id_cible,
                "id_moderateur": utilisateur_courant.id,
            },
        )
    )
    await db.commit()
    await db.refresh(requete)
    return RequeteCreeeResponse(
        id=requete.id,
        cible=requete.cible.value,
        id_cible=requete.id_cible,
        statut=requete.statut.value,
        date_creation=requete.date_creation,
    )


# ------------------------------------------------------------------ J. POST /moderation/avertissements (Jalon 4)
# C5 (revue 2026-12-24, cahier des charges) : un MODERATEUR ne cible QUE des comptes
# ETUDIANT — l'avertissement/suspension d'un ENSEIGNANT ou d'un autre membre du staff
# relève de l'ADMINISTRATEUR.
ROLES_CIBLABLES_PAR_MODERATEUR = (RoleUtilisateur.ETUDIANT,)


async def _cible_dans_perimetres(
    db: AsyncSession, perimetres: list[PerimetreModerateur], cible: Utilisateur
) -> bool:
    """C5 (revue 2026-12-24) : l'étudiant ciblé sans contexte documentaire doit être
    dérivable d'un périmètre EN MANDAT — Département du compte :
      DEPARTEMENT -> égalité directe ; FILIERE / AXE -> département porteur de la filière ;
      TRONC_COMMUN -> non dérivable (exige un id_document du périmètre)."""
    for perimetre in perimetres:
        if perimetre.type_perimetre == TypePerimetre.DEPARTEMENT:
            if cible.id_departement == perimetre.id_cible:
                return True
        elif perimetre.type_perimetre == TypePerimetre.FILIERE:
            filiere = await db.get(Filiere, perimetre.id_cible)
            if filiere is not None and cible.id_departement == filiere.id_departement:
                return True
        elif perimetre.type_perimetre == TypePerimetre.AXE:
            axe = await db.get(Axe, perimetre.id_cible)
            if axe is not None:
                filiere = await db.get(Filiere, axe.id_filiere)
                if filiere is not None and cible.id_departement == filiere.id_departement:
                    return True
        # TRONC_COMMUN : aucun rattachement structuel d'un compte -> exige id_document
    return False


@router.post(
    "/avertissements",
    response_model=AvertissementResponse,
    status_code=201,
    summary="Avertit ou suspend un utilisateur (récidive) ; SUSPENSION => statut_compte=SUSPENDU (403 COMPTE_SUSPENDU au login/refresh)",
)
async def emettre_avertissement(
    payload: AvertissementBody,
    utilisateur_courant: Utilisateur = Depends(
        require_role(RoleUtilisateur.MODERATEUR, RoleUtilisateur.ADMINISTRATEUR)
    ),
    db: AsyncSession = Depends(get_db),
) -> AvertissementResponse:
    cible = await db.get(Utilisateur, payload.id_utilisateur_cible)
    if cible is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="L'utilisateur vise n'existe pas.",
            details={"id_utilisateur_cible": payload.id_utilisateur_cible},
        )
    if payload.id_document is not None:
        document = await db.get(Document, payload.id_document)
        if document is None:
            raise ErreurAPI(
                status_code=404,
                code="INTROUVABLE",
                message="Le document de contexte indique n'existe pas.",
                details={"id_document": payload.id_document},
            )

    # pas d'auto-ciblage (quel que soit le role) — 403 ACCES_REFUSE
    if cible.id == utilisateur_courant.id:
        raise ErreurAPI(
            status_code=403,
            code="ACCES_REFUSE",
            message="Vous ne pouvez pas vous cibler vous-meme.",
        )
    # un MODERATEUR ne peut cibler QUE un compte ETUDIANT ; l'ADMINISTRATEUR
    # peut cibler tout role SAUF lui-meme (garde ci-dessus)
    if (
        utilisateur_courant.role == RoleUtilisateur.MODERATEUR
        and cible.role not in ROLES_CIBLABLES_PAR_MODERATEUR
    ):
        raise ErreurAPI(
            status_code=403,
            code="ACCES_REFUSE",
            message=(
                "Un moderateur ne peut cibler que des comptes ETUDIANT — "
                "un avertissement au staff relève de l'administration."
            ),
            details={"role_cible": cible.role.value},
        )
    # C5/M2 (revue 2026-12-24) : le MODERATEUR ne cible que DANS son périmètre EN
    # MANDAT (mandat expiré = aucun périmètre) : soit le document de contexte est
    # couvert, soit l'étudiant se dérive structurellement du périmètre.
    if utilisateur_courant.role == RoleUtilisateur.MODERATEUR:
        perimetres = await charger_perimetres_en_mandat(db, utilisateur_courant.id)
        if payload.id_document is not None:
            couvert = await couvre_document(db, perimetres, document)
        else:
            couvert = await _cible_dans_perimetres(db, perimetres, cible)
        if not couvert:
            raise ErreurAPI(
                status_code=403,
                code="HORS_PERIMETRE",
                message="Cette cible est hors de votre périmètre de modération.",
                details={"id_utilisateur_cible": cible.id},
            )

    nature = NatureAvertissement(payload.nature)
    avertissement = Avertissement(
        id_cible=cible.id,
        id_emetteur=utilisateur_courant.id,
        nature=nature,
        motif=payload.motif,
        id_document=payload.id_document,
    )
    db.add(avertissement)
    await db.flush()  # avertissement.id

    if nature == NatureAvertissement.AVERTISSEMENT:
        db.add(
            Notification(
                id_destinataire=cible.id,
                type="AVERTISSEMENT",
                titre="Avertissement de la modération",
                contenu=payload.motif,
                id_document=payload.id_document,
            )
        )
        db.add(
            JournalActivite(
                id_utilisateur=utilisateur_courant.id,
                action="AVERTISSEMENT_EMIS",
                details={
                    "id_avertissement": avertissement.id,
                    "id_utilisateur_cible": cible.id,
                    "nature": nature.value,
                    "id_document": payload.id_document,
                    "id_emetteur": utilisateur_courant.id,
                },
            )
        )
    else:  # SUSPENSION : compte bloque (login / refresh -> 403 COMPTE_SUSPENDU, garde Jalon 1)
        cible.statut_compte = StatutCompte.SUSPENDU
        db.add(
            Notification(
                id_destinataire=cible.id,
                type="SUSPENSION",
                titre="Votre compte est suspendu",
                contenu=payload.motif,
                id_document=payload.id_document,
            )
        )
        db.add(
            JournalActivite(
                id_utilisateur=utilisateur_courant.id,
                action="SUSPENSION_COMPTE",
                details={
                    "id_avertissement": avertissement.id,
                    "id_utilisateur_cible": cible.id,
                    "nature": nature.value,
                    "id_document": payload.id_document,
                    "id_emetteur": utilisateur_courant.id,
                },
            )
        )

    await db.commit()
    await db.refresh(avertissement)
    await db.refresh(cible)
    return AvertissementResponse(
        id=avertissement.id,
        nature=avertissement.nature.value,
        id_cible=cible.id,
        statut_compte_cible=cible.statut_compte.value,
        date_creation=avertissement.date_creation,
    )
