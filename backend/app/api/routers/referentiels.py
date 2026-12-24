"""Route GET /referentiels du contrat (section 6, Jalon 2) :
arborescence complete en UNE reponse : departements -> filieres -> axes, filieres tronc
commun, promotions, modules, types de documents (avec extensions autorisees) et extensions.
"""
import sqlalchemy as sa
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.academic import Axe, Departement, Filiere, Module, Promotion
from app.models.document import Extension, RegleTypeExtension, TypeDocument
from app.schemas.document import (
    ReferentielInscriptionResponse,
    AxeReferentiel,
    DepartementReferentiel,
    ExtensionReferentiel,
    FiliereReferentiel,
    FiliereTroncCommun,
    ModuleReferentiel,
    PromotionReferentiel,
    ReferentielResponse,
    TypeDocumentReferentiel,
)
from app.models.utilisateur import Utilisateur

router = APIRouter(prefix="/referentiels", tags=["Référentiels"])


@router.get(
    "",
    response_model=ReferentielResponse,
    summary="Arborescence complete : departements/filieres/axes, promotions, modules, types et extensions",
)
async def lire_referentiels(
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReferentielResponse:
    departements = (await db.scalars(sa.select(Departement).order_by(Departement.nom))).all()
    filieres = (await db.scalars(sa.select(Filiere).order_by(Filiere.code))).all()
    axes = (await db.scalars(sa.select(Axe).order_by(Axe.code))).all()
    promotions = (await db.scalars(sa.select(Promotion).order_by(Promotion.niveau))).all()
    modules = (await db.scalars(sa.select(Module).order_by(Module.code, Module.nom))).all()
    types_documents = (await db.scalars(sa.select(TypeDocument).order_by(TypeDocument.id))).all()
    extensions = (await db.scalars(sa.select(Extension).order_by(Extension.id))).all()

    # extensions autorisees par type de document (regle_type_extension)
    regles = (
        await db.execute(
            sa.select(RegleTypeExtension.id_type, Extension.extension)
            .join(Extension, RegleTypeExtension.id_extension == Extension.id)
        )
    ).all()
    extensions_par_type: dict[int, list[str]] = {}
    for id_type, extension in regles:
        extensions_par_type.setdefault(id_type, []).append(extension)

    # axes ranges par filiere, filieres rangees par departement
    axes_par_filiere: dict[int, list[AxeReferentiel]] = {}
    for axe in axes:
        axes_par_filiere.setdefault(axe.id_filiere, []).append(
            AxeReferentiel(
                id=axe.id, code=axe.code, nom=axe.nom,
                niveau_debut_division=axe.niveau_debut_division,
            )
        )
    filieres_par_departement: dict[int, list[FiliereReferentiel]] = {}
    filieres_tronc_commun: list[FiliereTroncCommun] = []
    for filiere in filieres:
        if filiere.id_departement is None:
            filieres_tronc_commun.append(
                FiliereTroncCommun(id=filiere.id, code=filiere.code, nom=filiere.nom)
            )
            continue
        filieres_par_departement.setdefault(filiere.id_departement, []).append(
            FiliereReferentiel(
                id=filiere.id,
                code=filiere.code,
                nom=filiere.nom,
                niveau_debut_division=filiere.niveau_debut_division,
                axes=axes_par_filiere.get(filiere.id, []),
            )
        )

    return ReferentielResponse(
        departements=[
            DepartementReferentiel(
                id=d.id,
                code=d.code,
                nom=d.nom,
                filieres=filieres_par_departement.get(d.id, []),
            )
            for d in departements
        ],
        filieres_tronc_commun=filieres_tronc_commun,
        promotions=[
            PromotionReferentiel(
                id=p.id, code=p.code, libelle=p.libelle,
                niveau=p.niveau, annee_academique=p.annee_academique,
            )
            for p in promotions
        ],
        modules=[
            ModuleReferentiel(
                id=m.id, code=m.code, nom=m.nom,
                id_filiere=m.id_filiere, id_axe=m.id_axe,
            )
            for m in modules
        ],
        types_documents=[
            TypeDocumentReferentiel(
                id=t.id, code=t.code, libelle=t.libelle,
                extensions=extensions_par_type.get(t.id, []),
            )
            for t in types_documents
        ],
        extensions=[
            ExtensionReferentiel(id=e.id, extension=e.extension, mime=e.mime) for e in extensions
        ],
    )

# ------------------------------------------------------------------ B3 (revue 2026-12-24)
@router.get(
    "/inscription",
    response_model=ReferentielInscriptionResponse,
    summary="Promotions et départements pour le formulaire d'inscription (PUBLIC, lecture seule)",
)
async def referentiels_inscription(db: AsyncSession = Depends(get_db)) -> ReferentielInscriptionResponse:
    """Route PUBLIC (sans jeton) : le formulaire d'inscription n'est pas authentifié,
    la route /referentiels du contrat reste authentifiée (contrat Jalon 2)."""
    departements = (
        await db.scalars(sa.select(Departement).order_by(Departement.nom))
    ).all()
    promotions = (
        await db.scalars(
            sa.select(Promotion).order_by(Promotion.niveau, Promotion.code)
        )
    ).all()
    return ReferentielInscriptionResponse(
        departements=[
            {"id": d.id, "code": d.code, "nom": d.nom} for d in departements
        ],
        promotions=[
            {"id": p.id, "code": p.code, "libelle": p.libelle, "niveau": p.niveau}
            for p in promotions
        ],
    )
