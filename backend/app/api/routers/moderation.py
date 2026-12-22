"""Routes Modération du contrat (section 6, Jalon 3) :
GET /moderation/queue — file des documents EN_ATTENTE du périmètre du modérateur
(ADMINISTRATEUR : tout), tri date_depot ASC (le plus ancien d'abord).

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
from app.models.academic import Axe, Filiere, Module, Promotion
from app.models.document import Document, StatutDocument, VersionDocument
from app.models.moderation import PerimetreModerateur, TypePerimetre
from app.models.utilisateur import RoleUtilisateur, Utilisateur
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
