"""Routes Documents du contrat (section 6, Jalon 2) :
POST /documents (upload multipart streaming), POST /documents/create (Markdown/HTML -> PDF),
GET /documents/explorer (compteurs + listes filtree selon droits), GET /documents/{id} (fiche).

REGLE DE VISIBILITE JALON 2 (serveur, testee, appliquee aussi a la fiche et au telechargement) :
- ADMINISTRATEUR / ENSEIGNANT / MODERATEUR -> tout ;
- ETUDIANT -> PUBLIC + visibilite=PROMOTION avec sa promotion + visibilite=DEPARTEMENT avec
  son departement (si renseigne) + ses PROPRES documents (toute visibilite) ;
- FILIERE et RESTREINT : reserves au staff + a l'auteur au Jalon 2 ;
- les statuts TRAITEMENT_OCR et EN_ATTENTE d'AUTRES utilisateurs ne sont jamais visibles
  d'un etudiant. (Le filtrage fin par perimetre moderateur arrive au Jalon 3.)
"""
import logging
import re
from pathlib import Path

import sqlalchemy as sa
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.errors import ErreurAPI
from app.models.academic import Axe, Departement, Filiere, Module, Promotion
from app.models.audit import JournalActivite
from app.models.document import (
    BadgeSource,
    Document,
    Extension,
    OcrJob,
    OrigineDocument,
    RegleTypeExtension,
    StatutDocument,
    TypeDocument,
    VersionDocument,
    VisibiliteDocument,
)
from app.models.utilisateur import RoleUtilisateur, Utilisateur
from app.schemas.document import (
    AuteurRef,
    AxeRef,
    CompteurAxe,
    CompteurDepartement,
    CompteurFiliere,
    CompteurPromotion,
    CompteursExplorer,
    CreationDirecteRequest,
    DocumentDepotResponse,
    DocumentFicheResponse,
    DocumentResume,
    ExplorerResponse,
    ModuleRef,
    PageDocuments,
    PromotionRef,
    TypeRef,
    VersionDepotRef,
    VersionFicheRef,
)
from app.services import pdf_service, storage

logger = logging.getLogger("ged_enspd.documents")

router = APIRouter(prefix="/documents", tags=["Documents"])

ROLES_PUBLICATION_DIRECTE = {
    RoleUtilisateur.ENSEIGNANT,
    RoleUtilisateur.MODERATEUR,
    RoleUtilisateur.ADMINISTRATEUR,
}
# statuts jamais visibles d'un etudiant quand le document appartient a un autre utilisateur
STATUTS_TRAITEMENT = (StatutDocument.TRAITEMENT_OCR, StatutDocument.EN_ATTENTE)


# ------------------------------------------------------------------ outils internes
def _badge_source(role: RoleUtilisateur) -> BadgeSource:
    correspondance = {
        RoleUtilisateur.ETUDIANT: BadgeSource.ETUDIANT,
        RoleUtilisateur.ENSEIGNANT: BadgeSource.ENSEIGNANT,
        RoleUtilisateur.MODERATEUR: BadgeSource.MODERATEUR,
        RoleUtilisateur.ADMINISTRATEUR: BadgeSource.ADMIN,
    }
    return correspondance[role]


async def _verifier_referentiels(
    db: AsyncSession, *, id_type: int, id_module: int, id_promotion: int, id_axe: int | None
) -> tuple[TypeDocument, Module, Promotion, Axe | None]:
    """404 INTROUVABLE si un identifiant de referentiel est inconnu."""
    type_doc = await db.get(TypeDocument, id_type)
    if type_doc is None:
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE", message="Le type de document indique n'existe pas.",
            details={"champ": "id_type", "valeur": id_type},
        )
    module = await db.get(Module, id_module)
    if module is None:
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE", message="Le module indique n'existe pas.",
            details={"champ": "id_module", "valeur": id_module},
        )
    promotion = await db.get(Promotion, id_promotion)
    if promotion is None:
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE", message="La promotion indiquee n'existe pas.",
            details={"champ": "id_promotion", "valeur": id_promotion},
        )
    axe = None
    if id_axe is not None:
        axe = await db.get(Axe, id_axe)
        if axe is None:
            raise ErreurAPI(
                status_code=404, code="INTROUVABLE", message="L'axe indique n'existe pas.",
                details={"champ": "id_axe", "valeur": id_axe},
            )
    return type_doc, module, promotion, axe


async def _extensions_autorisees(db: AsyncSession, id_type: int) -> list[str]:
    resultat = await db.scalars(
        sa.select(Extension.extension)
        .join(RegleTypeExtension, RegleTypeExtension.id_extension == Extension.id)
        .where(RegleTypeExtension.id_type == id_type)
    )
    return sorted(resultat.all())


async def _extension_autorisee(db: AsyncSession, id_type: int, nom_fichier: str | None) -> str:
    """Verifie l'extension declaree ET le couple type <-> extension (regle_type_extension)."""
    suffixe = Path(nom_fichier or "").suffix.lstrip(".").lower()
    autorisees = await _extensions_autorisees(db, id_type)
    if not suffixe:
        raise ErreurAPI(
            status_code=415,
            code="TYPE_NON_AUTORISE",
            message="Le fichier n'a pas d'extension exploitable.",
            details={"extensions_autorisees": autorisees},
        )
    extension = await db.scalar(sa.select(Extension).where(Extension.extension == suffixe))
    if extension is None:
        raise ErreurAPI(
            status_code=415,
            code="TYPE_NON_AUTORISE",
            message="Cette extension n'est pas prise en charge par la GED.",
            details={"extension": suffixe, "extensions_autorisees": autorisees},
        )
    regle = await db.scalar(
        sa.select(RegleTypeExtension).where(
            RegleTypeExtension.id_type == id_type,
            RegleTypeExtension.id_extension == extension.id,
        )
    )
    if regle is None:
        raise ErreurAPI(
            status_code=415,
            code="TYPE_NON_AUTORISE",
            message="Cette extension n'est pas autorisee pour ce type de document.",
            details={"extension": suffixe, "extensions_autorisees": autorisees},
        )
    return suffixe


async def _doublon_existant(db: AsyncSession, hash_sha256: str) -> bool:
    return (
        await db.scalar(
            sa.select(VersionDocument.id).where(VersionDocument.hash_sha256 == hash_sha256).limit(1)
        )
    ) is not None


def _ecrire_journal(
    db: AsyncSession,
    utilisateur: Utilisateur,
    *,
    id_document: int,
    id_version: int,
    statut: StatutDocument,
    visibilite: VisibiliteDocument,
) -> None:
    """Tracabilite OBLIGATOIRE de chaque depot direct au statut VALIDE (contrat 4.2)."""
    db.add(
        JournalActivite(
            id_utilisateur=utilisateur.id,
            action="DEPOT_DOCUMENT",
            details={
                "id_document": id_document,
                "id_version": id_version,
                "origine": OrigineDocument.IMPORT.value,
                "statut": statut.value,
                "visibilite": visibilite.value,
            },
        )
    )


def _reponse_depot(
    *,
    document: Document,
    version: VersionDocument,
    type_doc: TypeDocument,
    module: Module,
    promotion: Promotion,
    axe: Axe | None,
    auteur: Utilisateur,
    alerte_doublon: bool,
) -> DocumentDepotResponse:
    return DocumentDepotResponse(
        id=document.id,
        titre=document.titre,
        statut=document.statut,
        visibilite=document.visibilite,
        origine=document.origine,
        badge_source=document.badge_source,
        annee_academique=document.annee_academique,
        type=TypeRef.model_validate(type_doc),
        module=ModuleRef.model_validate(module),
        promotion=PromotionRef.model_validate(promotion),
        axe=AxeRef.model_validate(axe) if axe is not None else None,
        auteur=AuteurRef.model_validate(auteur),
        version=VersionDepotRef.model_validate(version),
        alerte_doublon=alerte_doublon,
        date_depot=version.date_depot,
    )


def _nom_pdf(titre: str) -> str:
    """Nom original affichable pour un PDF genere cote serveur (slug du titre)."""
    slug = re.sub(r"[^\w\- ]", "", titre or "", flags=re.UNICODE).strip().replace(" ", "_")
    return f"{slug or 'document'}.pdf"


def _visible(
    document: Document,
    *,
    module: Module,
    filiere_axe: Filiere | None,
    filiere_module: Filiere | None,
    utilisateur: Utilisateur,
) -> bool:
    """Regle de visibilite Jalon 2 (miroir Python de la condition SQL de l'explorateur)."""
    if utilisateur.role in ROLES_PUBLICATION_DIRECTE:
        return True
    if document.id_auteur == utilisateur.id:
        return True  # ses propres documents, quelle que soient visibilite et statut
    if document.statut in STATUTS_TRAITEMENT:
        return False  # documents EN COURS d'un autre utilisateur : jamais visibles
    if document.visibilite == VisibiliteDocument.PUBLIC:
        return True
    if document.visibilite == VisibiliteDocument.PROMOTION:
        return (
            utilisateur.id_promotion is not None
            and document.id_promotion == utilisateur.id_promotion
        )
    if document.visibilite == VisibiliteDocument.DEPARTEMENT:
        departement = (
            filiere_axe.id_departement
            if filiere_axe is not None
            else (filiere_module.id_departement if filiere_module is not None else None)
        )
        return utilisateur.id_departement is not None and departement == utilisateur.id_departement
    return False  # FILIERE / RESTREINT : staff + auteur uniquement au Jalon 2


async def _charger_pour_acces(db: AsyncSession, id_document: int) -> Document:
    """Charge un document avec ses relations + derive les filieres pour la visibilite."""
    document = await db.scalar(
        sa.select(Document).where(Document.id == id_document).options(
            sa.orm.selectinload(Document.type_doc),
            sa.orm.selectinload(Document.module_ref),
            sa.orm.selectinload(Document.promotion_ref),
            sa.orm.selectinload(Document.axe_ref),
            sa.orm.selectinload(Document.auteur),
            sa.orm.selectinload(Document.versions),
            sa.orm.selectinload(Document.version_courante),
        )
    )
    if document is None:
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE", message="Ce document n'existe pas.",
            details={"id_document": id_document},
        )
    return document


async def _verifier_acces(
    db: AsyncSession, document: Document, utilisateur: Utilisateur
) -> None:
    """403 ACCES_REFUSE si le document n'est pas visible par l'utilisateur courant.

    Departement effectif du document (miroir Python de la derivation SQL de l'explorateur) :
    axe du document -> filiere, sinon axe du module -> filiere, sinon filiere du module.
    """
    filiere_axe = None
    filiere_module = None
    module = document.module_ref
    if document.axe_ref is not None:
        filiere_axe = await db.get(Filiere, document.axe_ref.id_filiere)
    elif module is not None:
        if module.id_axe is not None:
            axe_module = await db.get(Axe, module.id_axe)
            if axe_module is not None:
                filiere_axe = await db.get(Filiere, axe_module.id_filiere)
        elif module.id_filiere is not None:
            filiere_module = await db.get(Filiere, module.id_filiere)
    if _visible(document, module=module, filiere_axe=filiere_axe, filiere_module=filiere_module, utilisateur=utilisateur):
        return
    raise ErreurAPI(
        status_code=403,
        code="ACCES_REFUSE",
        message="Vous n'avez pas acces a ce document.",
        details={"visibilite": document.visibilite.value, "statut": document.statut.value},
    )


# ------------------------------------------------------------------ POST /documents
@router.post(
    "",
    response_model=DocumentDepotResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Depot d'un fichier (multipart, streaming <= 20 Mo, MIME reel, SHA-256)",
)
async def deposer_document(
    fichier: UploadFile = File(..., description="Fichier binaire (<= 20 Mo)"),
    titre: str = Form(..., min_length=1, max_length=255),
    description: str | None = Form(None),
    id_type: int = Form(...),
    id_module: int = Form(...),
    id_promotion: int = Form(...),
    id_axe: int | None = Form(None),
    visibilite: VisibiliteDocument = Form(...),
    commentaire: str | None = Form(None),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDepotResponse:
    type_doc, module, promotion, axe = await _verifier_referentiels(
        db,
        id_type=id_type,
        id_module=id_module,
        id_promotion=id_promotion,
        id_axe=id_axe,
    )
    extension = await _extension_autorisee(db, id_type, fichier.filename)
    # streaming : 413 (taille) puis 415 (MIME reel) ; jamais le fichier entier en memoire
    depot = await storage.depot_streamant(fichier, extension)

    statut = (
        StatutDocument.VALIDE
        if utilisateur_courant.role in ROLES_PUBLICATION_DIRECTE
        else StatutDocument.EN_ATTENTE
    )
    alerte_doublon = await _doublon_existant(db, depot.hash_sha256)

    document = Document(
        titre=titre.strip(),
        description=(description or None),
        statut=statut,
        visibilite=visibilite,
        origine=OrigineDocument.IMPORT,
        badge_source=_badge_source(utilisateur_courant.role),
        annee_academique=promotion.annee_academique,
        id_type=type_doc.id,
        id_promotion=promotion.id,
        id_axe=axe.id if axe is not None else None,
        id_module=module.id,
        id_auteur=utilisateur_courant.id,
    )
    db.add(document)
    await db.flush()  # document.id pour la FK de la version

    version = VersionDocument(
        id_document=document.id,
        numero_version=1,
        chemin_fichier=depot.chemin,
        hash_sha256=depot.hash_sha256,
        taille_octets=depot.taille_octets,
        commentaire=(commentaire or None),
        statut=statut,
        id_auteur=utilisateur_courant.id,
        nom_original=Path(fichier.filename or "").name or None,
    )
    db.add(version)
    await db.flush()  # version.id
    document.id_version_courante = version.id  # FK circulaire (post_update=True)

    if statut == StatutDocument.VALIDE:
        _ecrire_journal(
            db,
            utilisateur_courant,
            id_document=document.id,
            id_version=version.id,
            statut=statut,
            visibilite=visibilite,
        )
    await db.commit()
    await db.refresh(document)
    await db.refresh(version)
    return _reponse_depot(
        document=document,
        version=version,
        type_doc=type_doc,
        module=module,
        promotion=promotion,
        axe=axe,
        auteur=utilisateur_courant,
        alerte_doublon=alerte_doublon,
    )


# ------------------------------------------------------------------ POST /documents/create
@router.post(
    "/create",
    response_model=DocumentDepotResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Creation directe : contenu Markdown/HTML converti en PDF A4 cote serveur",
)
async def creer_document(
    payload: CreationDirecteRequest,
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDepotResponse:
    type_doc, module, promotion, axe = await _verifier_referentiels(
        db,
        id_type=payload.id_type,
        id_module=payload.id_module,
        id_promotion=payload.id_promotion,
        id_axe=payload.id_axe,
    )
    pdf_octets = pdf_service.generer_pdf(payload.contenu)
    depot = storage.ecrire_octets(pdf_octets, "pdf")

    statut = (
        StatutDocument.VALIDE
        if utilisateur_courant.role in ROLES_PUBLICATION_DIRECTE
        else StatutDocument.EN_ATTENTE
    )
    alerte_doublon = await _doublon_existant(db, depot.hash_sha256)

    document = Document(
        titre=payload.titre.strip(),
        description=(payload.description or None),
        statut=statut,
        visibilite=payload.visibilite,
        origine=OrigineDocument.CREATION,
        badge_source=_badge_source(utilisateur_courant.role),
        annee_academique=promotion.annee_academique,
        id_type=type_doc.id,
        id_promotion=promotion.id,
        id_axe=axe.id if axe is not None else None,
        id_module=module.id,
        id_auteur=utilisateur_courant.id,
    )
    db.add(document)
    await db.flush()

    version = VersionDocument(
        id_document=document.id,
        numero_version=1,
        chemin_fichier=depot.chemin,
        hash_sha256=depot.hash_sha256,
        taille_octets=depot.taille_octets,
        commentaire=(payload.commentaire or None),
        statut=statut,
        id_auteur=utilisateur_courant.id,
        nom_original=_nom_pdf(payload.titre),  # extension contrat : nom affichable
    )
    db.add(version)
    await db.flush()
    document.id_version_courante = version.id

    if statut == StatutDocument.VALIDE:
        _ecrire_journal(
            db,
            utilisateur_courant,
            id_document=document.id,
            id_version=version.id,
            statut=statut,
            visibilite=payload.visibilite,
        )
    await db.commit()
    await db.refresh(document)
    await db.refresh(version)
    return _reponse_depot(
        document=document,
        version=version,
        type_doc=type_doc,
        module=module,
        promotion=promotion,
        axe=axe,
        auteur=utilisateur_courant,
        alerte_doublon=alerte_doublon,
    )


# ------------------------------------------------------------------ GET /documents/explorer
@router.get(
    "/explorer",
    response_model=ExplorerResponse,
    summary="Compteurs et listes de documents filtres selon les droits (explorateur)",
)
async def explorer_documents(
    id_departement: int | None = Query(None),
    id_filiere: int | None = Query(None),
    id_axe: int | None = Query(None),
    niveau: int | None = Query(None),
    id_promotion: int | None = Query(None),
    id_module: int | None = Query(None),
    id_type: int | None = Query(None),
    annee_academique: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExplorerResponse:
    # Derivation filiere / axe / departement d'un document :
    #   axe effectif    = document.id_axe, sinon module.id_axe
    #   filiere         = axe effectif -> filiere, sinon module.id_filiere
    #   departement     = filiere -> departement (NULL pour les troncs communs TCO / SCO)
    axe_doc = sa.orm.aliased(Axe)        # axe cible par le document
    axe_mod = sa.orm.aliased(Axe)        # axe porte par le module (quand le document n'en cible pas)
    fil_axe = sa.orm.aliased(Filiere)    # filiere de l'axe du document
    fil_axe_mod = sa.orm.aliased(Filiere)  # filiere de l'axe du module
    fil_mod = sa.orm.aliased(Filiere)    # filiere du module (modules de tronc commun / niveau unifie)
    filiere_effective = sa.func.coalesce(axe_doc.id_filiere, axe_mod.id_filiere, Module.id_filiere)
    axe_effectif = sa.func.coalesce(Document.id_axe, Module.id_axe)
    departement_effectif = sa.func.coalesce(
        fil_axe.id_departement, fil_axe_mod.id_departement, fil_mod.id_departement
    )

    def _joins(requete):
        return (
            requete
            .join(Module, Document.id_module == Module.id)
            .join(Promotion, Document.id_promotion == Promotion.id)
            .outerjoin(axe_doc, Document.id_axe == axe_doc.id)
            .outerjoin(axe_mod, Module.id_axe == axe_mod.id)
            .outerjoin(fil_axe, axe_doc.id_filiere == fil_axe.id)
            .outerjoin(fil_axe_mod, axe_mod.id_filiere == fil_axe_mod.id)
            .outerjoin(fil_mod, Module.id_filiere == fil_mod.id)
        )

    conditions: list = []
    if utilisateur_courant.role not in ROLES_PUBLICATION_DIRECTE:
        statut_publiable = Document.statut.not_in(STATUTS_TRAITEMENT)
        branches = [
            Document.id_auteur == utilisateur_courant.id,
            sa.and_(Document.visibilite == VisibiliteDocument.PUBLIC, statut_publiable),
        ]
        if utilisateur_courant.id_promotion is not None:
            branches.append(
                sa.and_(
                    Document.visibilite == VisibiliteDocument.PROMOTION,
                    Document.id_promotion == utilisateur_courant.id_promotion,
                    statut_publiable,
                )
            )
        if utilisateur_courant.id_departement is not None:
            branches.append(
                sa.and_(
                    Document.visibilite == VisibiliteDocument.DEPARTEMENT,
                    departement_effectif == utilisateur_courant.id_departement,
                    statut_publiable,
                )
            )
        conditions.append(sa.or_(*branches))

    if id_departement is not None:
        conditions.append(departement_effectif == id_departement)
    if id_filiere is not None:
        conditions.append(filiere_effective == id_filiere)
    if id_axe is not None:
        conditions.append(axe_effectif == id_axe)
    if id_promotion is not None:
        conditions.append(Document.id_promotion == id_promotion)
    if id_module is not None:
        conditions.append(Document.id_module == id_module)
    if id_type is not None:
        conditions.append(Document.id_type == id_type)
    if annee_academique:
        conditions.append(Document.annee_academique == annee_academique)
    if niveau is not None:
        conditions.append(Promotion.niveau == niveau)

    condition_globale = sa.and_(*conditions) if conditions else sa.true()

    # --- compteurs (meme ensemble visible que la liste) ---
    lignes_departements = (
        await db.execute(
            _joins(
                sa.select(
                    Departement.id.label("id"),
                    Departement.code,
                    Departement.nom,
                    sa.func.count(Document.id).label("nb"),
                )
            )
            .join(Departement, Departement.id == departement_effectif)
            .where(condition_globale)
            .group_by(Departement.id, Departement.code, Departement.nom)
            .order_by(Departement.nom)
        )
    ).all()
    lignes_filieres = (
        await db.execute(
            _joins(
                sa.select(
                    Filiere.id.label("id"),
                    Filiere.code,
                    Filiere.nom,
                    sa.func.count(Document.id).label("nb"),
                )
            )
            .join(Filiere, Filiere.id == filiere_effective)
            .where(condition_globale)
            .group_by(Filiere.id, Filiere.code, Filiere.nom)
            .order_by(Filiere.code)
        )
    ).all()
    lignes_axes = (
        await db.execute(
            _joins(
                sa.select(
                    Axe.id.label("id"),
                    Axe.code,
                    Axe.nom,
                    sa.func.count(Document.id).label("nb"),
                )
            )
            .join(Axe, Axe.id == axe_effectif)
            .where(condition_globale)
            .group_by(Axe.id, Axe.code, Axe.nom)
            .order_by(Axe.code)
        )
    ).all()
    lignes_promotions = (
        await db.execute(
            _joins(
                sa.select(
                    Promotion.id.label("id"),
                    Promotion.libelle,
                    Promotion.niveau,
                    Promotion.annee_academique,
                    sa.func.count(Document.id).label("nb"),
                )
            )
            .where(condition_globale)
            .group_by(Promotion.id, Promotion.libelle, Promotion.niveau, Promotion.annee_academique)
            .order_by(Promotion.niveau)
        )
    ).all()

    # --- page de documents ---
    total = (
        await db.execute(_joins(sa.select(sa.func.count(Document.id))).where(condition_globale))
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
                sa.orm.selectinload(Document.version_courante),
            )
            .order_by(Document.date_creation.desc(), Document.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    # progression OCR des documents encore en traitement (dernier job par document,
    # quel que soit son etat : un job ECHEC laisse le document en TRAITEMENT_OCR)
    progressions: dict[int, int] = {}
    ids_en_traitement = [d.id for d in documents if d.statut == StatutDocument.TRAITEMENT_OCR]
    if ids_en_traitement:
        jobs = (
            await db.scalars(
                sa.select(OcrJob)
                .where(OcrJob.id_document.in_(ids_en_traitement))
                .order_by(OcrJob.id.desc())
            )
        ).all()
        for job in jobs:
            progressions.setdefault(job.id_document, job.progression)

    items = []
    for document in documents:
        version = document.version_courante
        items.append(
            DocumentResume(
                id=document.id,
                titre=document.titre,
                statut=document.statut,
                badge_source=document.badge_source,
                visibilite=document.visibilite,
                origine=document.origine,
                type=TypeRef.model_validate(document.type_doc),
                module=ModuleRef.model_validate(document.module_ref),
                promotion=PromotionRef.model_validate(document.promotion_ref),
                axe=AxeRef.model_validate(document.axe_ref) if document.axe_ref is not None else None,
                auteur=AuteurRef.model_validate(document.auteur),
                taille=version.taille_octets if version is not None else None,
                date_depot=version.date_depot if version is not None else None,
                progression_ocr=progressions.get(document.id)
                if document.statut == StatutDocument.TRAITEMENT_OCR
                else None,
            )
        )

    return ExplorerResponse(
        compteurs=CompteursExplorer(
            departements=[CompteurDepartement.model_validate(l, from_attributes=True) for l in lignes_departements],
            filieres=[CompteurFiliere.model_validate(l, from_attributes=True) for l in lignes_filieres],
            axes=[CompteurAxe.model_validate(l, from_attributes=True) for l in lignes_axes],
            promotions=[CompteurPromotion.model_validate(l, from_attributes=True) for l in lignes_promotions],
        ),
        documents=PageDocuments(items=items, total=total, page=page, page_size=page_size),
    )


# ------------------------------------------------------------------ GET /documents/{id}
@router.get(
    "/{id_document}",
    response_model=DocumentFicheResponse,
    summary="Fiche complete : metadonnees + liste des versions + auteur",
)
async def lire_document(
    id_document: int,
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentFicheResponse:
    document = await _charger_pour_acces(db, id_document)
    await _verifier_acces(db, document, utilisateur_courant)

    versions = sorted(document.versions, key=lambda v: v.numero_version)
    return DocumentFicheResponse(
        id=document.id,
        titre=document.titre,
        description=document.description,
        statut=document.statut,
        visibilite=document.visibilite,
        origine=document.origine,
        badge_source=document.badge_source,
        annee_academique=document.annee_academique,
        id_version_courante=document.id_version_courante,
        nombre_rejets=document.nombre_rejets,
        date_creation=document.date_creation,
        type=TypeRef.model_validate(document.type_doc),
        module=ModuleRef.model_validate(document.module_ref),
        promotion=PromotionRef.model_validate(document.promotion_ref),
        axe=AxeRef.model_validate(document.axe_ref) if document.axe_ref is not None else None,
        auteur=AuteurRef.model_validate(document.auteur),
        versions=[VersionFicheRef.model_validate(v) for v in versions],
    )
