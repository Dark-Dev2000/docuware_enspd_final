"""Routes Documents du contrat (section 6, Jalons 2-4) :
POST /documents (upload multipart streaming), POST /documents/create (Markdown/HTML -> PDF),
GET /documents/explorer (compteurs + listes filtree selon droits), GET /documents/{id} (fiche,
avec lien_whatsapp — extension de contrat validee), POST /documents/{id}/archive (Jalon 4 :
archivage LOGIQUE par le staff).

REGLE DE VISIBILITE JALON 2 (serveur, testee, appliquee aussi a la fiche et au telechargement) :
- ADMINISTRATEUR / ENSEIGNANT / MODERATEUR -> tout ;
- ETUDIANT -> PUBLIC + visibilite=PROMOTION avec sa promotion + visibilite=DEPARTEMENT avec
  son departement (si renseigne) + ses PROPRES documents (toute visibilite) ;
- FILIERE et RESTREINT : reserves au staff + a l'auteur au Jalon 2 ;
- les statuts TRAITEMENT_OCR et EN_ATTENTE d'AUTRES utilisateurs ne sont jamais visibles
  d'un etudiant. (Le filtrage fin par perimetre moderateur arrive au Jalon 3.)
REGLE JALON 4 (cohérence archivage, testee) : un document ARCHIVE reste accessible a l'AUTEUR
et au STAFF seulement — un autre etudiant recoit 404 INTROUVABLE (pas de fuite d'existence) ;
l'explorateur exclut ARCHIVE de TOUS les compteurs, la recherche l'exclut deja par defaut
(include_archived=false, Jalon 3).
"""
import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Literal, NamedTuple
from urllib.parse import quote

import sqlalchemy as sa
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import charger_perimetres_en_mandat, get_current_user, get_db, require_role
from app.api.routers.moderation import couvre_document
from app.core.errors import ErreurAPI
from app.services.recherche import requete_prefixe, texte_index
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
from app.schemas.admin import ArchiveBody, ArchiveResponse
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
    DocumentResultat,
    DocumentResume,
    ExplorerResponse,
    ModuleRef,
    PageDocuments,
    PageResultats,
    PromotionRef,
    RechercheResponse,
    TypeRef,
    VersionDepotRef,
    VersionFicheRef,
)
from app.models.moderation import Notification
from app.schemas.moderation import RollbackResponse
from app.services import pdf_service, storage

logger = logging.getLogger("ged_enspd.documents")

router = APIRouter(prefix="/documents", tags=["Documents"])

ROLES_PUBLICATION_DIRECTE = {
    RoleUtilisateur.ENSEIGNANT,
    RoleUtilisateur.MODERATEUR,
    RoleUtilisateur.ADMINISTRATEUR,
}
# statuts jamais visibles d'un etudiant quand le document appartient a un autre utilisateur :
# C1 (revue 2026-12-24) : seuls les documents VALIDE sont servis aux non-auteurs hors staff —
# REJETE, EN_ATTENTE et TRAITEMENT_OCR sont tous confinés.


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
    """404 INTROUVABLE si un identifiant de referentiel est inconnu.
    M9 (revue 2026-12-24) : COHÉRENCE RÉFÉRENTIELLE (422 COHERENCE_REFERENTIEL, partagé
    par le dépôt, la création directe et le scan OCR) :
    - le module doit être celui de l'axe déclaré (ex. module GL-BDA refusé avec l'axe
      Génie Civil) — si le module est rattaché à une filière, elle doit porter l'axe ;
    - la promotion doit être au moins au NIVEAU DE DIVISION de l'axe (un axe divisé
      dès la N3 ne peut pas porter une promotion N1)."""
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
        # M9 : cohérences module <-> axe <-> promotion (422, aucune écriture)
        if module.id_axe is not None and module.id_axe != axe.id:
            raise ErreurAPI(
                status_code=422,
                code="COHERENCE_REFERENTIEL",
                message="Le module choisi est rattaché à un autre axe que celui déclaré.",
                details={"champ": "id_axe", "id_module": module.id, "id_axe_declare": axe.id, "id_axe_module": module.id_axe},
            )
        if module.id_filiere is not None and module.id_filiere != axe.id_filiere:
            raise ErreurAPI(
                status_code=422,
                code="COHERENCE_REFERENTIEL",
                message="Le module choisi appartient à une autre filière que celle de l'axe déclaré.",
                details={"champ": "id_axe", "id_module": module.id, "id_axe_declare": axe.id, "id_filiere_module": module.id_filiere, "id_filiere_axe": axe.id_filiere},
            )
        if promotion.niveau < axe.niveau_debut_division:
            raise ErreurAPI(
                status_code=422,
                code="COHERENCE_REFERENTIEL",
                message=f"L'axe choisi se divise dès le niveau {axe.niveau_debut_division} : "
                "il ne peut pas porter une promotion de niveau inférieur.",
                details={"champ": "id_axe", "niveau_promotion": promotion.niveau, "niveau_debut_division": axe.niveau_debut_division},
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
    if document.statut != StatutDocument.VALIDE:
        # C1 (revue 2026-12-24) : un autre etudiant ne voit que du VALIDE — REJETE
        # (restait consultable/telechargeable), EN_ATTENTE, TRAITEMENT_OCR, ARCHIVE
        # (deja 404 par la regle Jalon 4) : jamais servis.
        return False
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


async def _publie_en_direct(db: AsyncSession, utilisateur: Utilisateur) -> bool:
    """M2 (revue 2026-12-24) : la publication directe (statut VALIDE sans re-modération)
    est réservée à l'ENSEIGNANT et à l'ADMINISTRATEUR ; un MODERATEUR ne publie en
    direct QUE s'il a au moins un périmètre EN MANDAT actif (mandat expiré = dépôt
    re-modéré comme un étudiant)."""
    if utilisateur.role in (RoleUtilisateur.ENSEIGNANT, RoleUtilisateur.ADMINISTRATEUR):
        return True
    if utilisateur.role != RoleUtilisateur.MODERATEUR:
        return False
    return bool(await charger_perimetres_en_mandat(db, utilisateur.id))


async def _verifier_acces(
    db: AsyncSession, document: Document, utilisateur: Utilisateur
) -> None:
    """403 ACCES_REFUSE si le document n'est pas visible par l'utilisateur courant.

    Jalon 4 (archivage) : un document ARCHIVE reste accessible a l'AUTEUR et au STAFF
    seulement — un autre etudiant recoit 404 INTROUVABLE (pas de fuite d'existence,
    teste). Verifie AVANT la regle de visibilite generale (403).

    Departement effectif du document (miroir Python de la derivation SQL de l'explorateur) :
    axe du document -> filiere, sinon axe du module -> filiere, sinon filiere du module.
    """
    if (
        document.statut == StatutDocument.ARCHIVE
        and utilisateur.role not in ROLES_PUBLICATION_DIRECTE
        and document.id_auteur != utilisateur.id
    ):
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Ce document n'existe pas.",
            details={"id_document": document.id},
        )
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


# ------------------------------------------------------------------ derivations partagees (Jalon 3)
class DerivationReferentiels(NamedTuple):
    """Derivation « filiere / axe / departement EFFECTIFS » d'un document, partagee par
    l'explorateur, la recherche et la file de moderation :
      axe effectif    = document.id_axe, sinon module.id_axe
      filiere         = axe effectif -> filiere, sinon module.id_filiere
      departement     = filiere -> departement (NULL pour les troncs communs TCO / SCO)
    """

    joins: object  # fonction qui applique les jointures a une requete
    filiere_effective: object
    axe_effectif: object
    departement_effectif: object


def _derivation_referentiels() -> DerivationReferentiels:
    axe_doc = sa.orm.aliased(Axe)        # axe cible par le document
    axe_mod = sa.orm.aliased(Axe)        # axe porte par le module (quand le document n'en cible pas)
    fil_axe = sa.orm.aliased(Filiere)    # filiere de l'axe du document
    fil_axe_mod = sa.orm.aliased(Filiere)  # filiere de l'axe du module
    fil_mod = sa.orm.aliased(Filiere)    # filiere du module (modules de tronc commun / niveau unifie)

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

    return DerivationReferentiels(
        joins=_joins,
        filiere_effective=sa.func.coalesce(axe_doc.id_filiere, axe_mod.id_filiere, Module.id_filiere),
        axe_effectif=sa.func.coalesce(Document.id_axe, Module.id_axe),
        departement_effectif=sa.func.coalesce(
            fil_axe.id_departement, fil_axe_mod.id_departement, fil_mod.id_departement
        ),
    )


def _condition_visibilite_sql(
    utilisateur: Utilisateur, derivation: DerivationReferentiels
) -> sa.ColumnElement | None:
    """Miroir SQL EXACT de _visible (regle Jalon 2) : None si l'utilisateur voit tout
    (staff), sinon la condition OR de visibilite appliquee en SQL (explorateur, recherche)."""
    if utilisateur.role in ROLES_PUBLICATION_DIRECTE:
        return None
    # C1 (revue 2026-12-24) : miroir SQL de _visible — seuls les VALIDE sont
    # publiables aux etudiants non-auteurs (REJETE fuyait dans recherche/explorateur).
    statut_publiable = Document.statut == StatutDocument.VALIDE
    branches = [
        Document.id_auteur == utilisateur.id,
        sa.and_(Document.visibilite == VisibiliteDocument.PUBLIC, statut_publiable),
    ]
    if utilisateur.id_promotion is not None:
        branches.append(
            sa.and_(
                Document.visibilite == VisibiliteDocument.PROMOTION,
                Document.id_promotion == utilisateur.id_promotion,
                statut_publiable,
            )
        )
    if utilisateur.id_departement is not None:
        branches.append(
            sa.and_(
                Document.visibilite == VisibiliteDocument.DEPARTEMENT,
                derivation.departement_effectif == utilisateur.id_departement,
                statut_publiable,
            )
        )
    return sa.or_(*branches)


async def _ecrire_search_vector(
    db: AsyncSession, document: Document, *, texte_ocr: str | None = None
) -> None:
    """Indexation plein texte AU DEPOT (extension de contrat validee par l'Architecte,
    Jalon 3) : les documents IMPORT/CREATION sans OCR doivent etre trouvables par
    GET /documents/search. Le worker OCR conserve son comportement : il ecrase ensuite
    avec titre || description || code module || texte_ocr quand l'OCR termine.
    M8 (revue 2026-12-24) : texte SANS accents (normalisation NFKD — l'extension
    unaccent n'existe pas dans l'installation portable) + CODE DU MODULE indexé
    (recherche « GL-BDA ») — cf. app/services/recherche.py."""
    code_module = await db.scalar(
        sa.select(Module.code).where(Module.id == document.id_module)
    )
    texte = texte_index(document.titre, document.description, code_module, texte_ocr)
    await db.execute(
        sa.update(Document)
        .where(Document.id == document.id)
        .values(search_vector=sa.func.to_tsvector("french", texte))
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
    # M9 (revue 2026-12-24) : le min_length=1 du Form s'applique au titre BRUT —
    # «     » passait et créait un document au titre vide après strip. Garde explicite.
    if not (titre or "").strip():
        raise ErreurAPI(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Le titre ne peut pas etre vide ou compose d'espaces uniquement.",
            details=[{"champ": "titre", "message": "1 a 255 caracteres non blancs."}],
        )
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
        if await _publie_en_direct(db, utilisateur_courant)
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
    # Jalon 3 : indexation au depot — les IMPORT sans OCR restent trouvables par la recherche
    await _ecrire_search_vector(db, document)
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
        if await _publie_en_direct(db, utilisateur_courant)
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
    # Jalon 3 : indexation au depot — les CREATION sans OCR restent trouvables par la recherche
    await _ecrire_search_vector(db, document)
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
    # Derivation filiere / axe / departement d'un document — PARTAGEE (Jalon 3) avec
    # la recherche et la file de moderation :
    #   axe effectif    = document.id_axe, sinon module.id_axe
    #   filiere         = axe effectif -> filiere, sinon module.id_filiere
    #   departement     = filiere -> departement (NULL pour les troncs communs TCO / SCO)
    derivation = _derivation_referentiels()
    filiere_effective = derivation.filiere_effective
    axe_effectif = derivation.axe_effectif
    departement_effectif = derivation.departement_effectif
    _joins = derivation.joins

    conditions: list = []
    visibilite = _condition_visibilite_sql(utilisateur_courant, derivation)
    if visibilite is not None:
        conditions.append(visibilite)
    # Jalon 4 (cohérence archivage) : l'explorateur exclut ARCHIVE de TOUS les compteurs
    # (la fiche reste accessible à l'auteur et au staff ; la recherche l'exclut par défaut).
    conditions.append(Document.statut != StatutDocument.ARCHIVE)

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


# ------------------------------------------------------------------ GET /documents/search
@router.get(
    "/search",
    response_model=RechercheResponse,
    summary="Recherche plein texte PostgreSQL : websearch_to_tsquery, ts_rank et extrait ts_headline (texte brut entre crochets)",
)
async def rechercher_documents(
    q: str = Query(..., min_length=1, max_length=200, description="Texte recherche (1 a 200 caracteres)"),
    id_filiere: int | None = Query(None),
    id_axe: int | None = Query(None),
    niveau: int | None = Query(None),
    id_type: int | None = Query(None),
    annee: str | None = Query(None, description="Annee academique exacte (ex. 2025-2026)"),
    include_archived: bool = Query(False, description="true : inclure aussi les documents ARCHIVE"),
    tri: Literal["PERTINENCE", "DATE"] = Query("PERTINENCE", description="PERTINENCE : ts_rank DESC ; DATE : date_creation DESC"),
    auteur: str | None = Query(None, max_length=100, description="M8 : filtre auteur — matricule, nom ou prenom (ILIKE)"),
    date_debut: date | None = Query(None, description="M8 : documents deposés à partir de ce jour (inclus)"),
    date_fin: date | None = Query(None, description="M8 : documents deposés jusqu'à ce jour (inclus)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RechercheResponse:
    # PIÈGE DE DECLARATION : cette route DOIT etre declaree AVANT GET /documents/{id_document},
    # sinon "search" est mange par le convertisseur int et renvoie 422.
    derivation = _derivation_referentiels()
    version_courante = sa.orm.aliased(VersionDocument)
    auteur_ref = sa.orm.aliased(Utilisateur)  # M8 : filtre auteur (matricule/nom/prenom)

    def _joins(requete):
        return (
            derivation.joins(requete)
            .outerjoin(
                version_courante, Document.id_version_courante == version_courante.id
            )
            .outerjoin(auteur_ref, Document.id_auteur == auteur_ref.id)
        )

    # M8 (revue 2026-12-24) : requête PAR PRÉFIXE sur tokens nettoyés (et sans accents,
    # même normalisation que l'écriture de l'index) — « resea » trouve « Réseaux ».
    # Saisie sans token exploitable (ex. « !!! ») : repli websearch_to_tsquery.
    corps_requete = requete_prefixe(q)
    requete_ts = (
        sa.func.to_tsquery("french", corps_requete)
        if corps_requete
        else sa.func.websearch_to_tsquery("french", q)
    )
    rang = sa.func.ts_rank(Document.search_vector, requete_ts).label("rang")
    # texte couvert par search_vector : titre || description || texte_ocr (version courante)
    texte_document = sa.func.concat(
        Document.titre, " ", Document.description, " ", version_courante.texte_ocr
    )
    # TEXTE BRUT surligne entre crochets — JAMAIS de balise HTML (risque XSS interdit au front)
    extrait = sa.func.ts_headline(
        "french", texte_document, requete_ts, "StartSel=[, StopSel=], MaxFragments=1"
    ).label("extrait")

    conditions: list = [Document.search_vector.op("@@")(requete_ts)]
    visibilite = _condition_visibilite_sql(utilisateur_courant, derivation)
    if visibilite is not None:
        conditions.append(visibilite)
    if not include_archived:
        conditions.append(Document.statut != StatutDocument.ARCHIVE)
    if id_filiere is not None:
        conditions.append(derivation.filiere_effective == id_filiere)
    if id_axe is not None:
        conditions.append(derivation.axe_effectif == id_axe)
    if niveau is not None:
        conditions.append(Promotion.niveau == niveau)
    if id_type is not None:
        conditions.append(Document.id_type == id_type)
    if annee:
        conditions.append(Document.annee_academique == annee)
    # M8 : filtres auteur + dates (arbitrage « API + UI »)
    if auteur:
        motif = f"%{auteur.lower()}%"
        conditions.append(
            sa.or_(
                sa.func.lower(auteur_ref.matricule).like(motif),
                sa.func.lower(auteur_ref.nom).like(motif),
                sa.func.lower(auteur_ref.prenom).like(motif),
            )
        )
    if date_debut is not None:
        conditions.append(Document.date_creation >= datetime.combine(date_debut, time.min))
    if date_fin is not None:
        conditions.append(
            Document.date_creation
            < datetime.combine(date_fin + timedelta(days=1), time.min)
        )

    condition_globale = sa.and_(*conditions)

    total = (
        await db.execute(_joins(sa.select(sa.func.count(Document.id))).where(condition_globale))
    ).scalar_one()
    ordonnancement = rang.desc() if tri == "PERTINENCE" else Document.date_creation.desc()
    lignes = (
        await db.execute(
            _joins(sa.select(Document, rang, extrait))
            .where(condition_globale)
            .options(
                sa.orm.selectinload(Document.type_doc),
                sa.orm.selectinload(Document.module_ref),
                sa.orm.selectinload(Document.promotion_ref),
                sa.orm.selectinload(Document.axe_ref),
                sa.orm.selectinload(Document.auteur),
                sa.orm.selectinload(Document.version_courante),
            )
            .order_by(ordonnancement, Document.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    items: list[DocumentResultat] = []
    for document, _rang, extrait_texte in lignes:
        version = document.version_courante
        items.append(
            DocumentResultat(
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
                taille=version.taille_octets if version is not None else None,
                date_depot=version.date_depot if version is not None else None,
                extrait=extrait_texte,
            )
        )

    return RechercheResponse(
        resultats=PageResultats(items=items, total=total, page=page, page_size=page_size),
        tri=tri,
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
    # Jalon 4 — extension de contrat validée par l'Architecte : lien de partage WhatsApp
    # construit cote serveur (le front l'utilise tel quel pour « Partager sur WhatsApp »).
    lien_whatsapp = f"https://wa.me/?text={quote(document.titre, safe='')}"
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
        lien_whatsapp=lien_whatsapp,
    )


# ------------------------------------------------------------------ POST /documents/{id}/archive (Jalon 4)
@router.post(
    "/{id_document}/archive",
    response_model=ArchiveResponse,
    summary="Archivage LOGIQUE par le staff : statut ARCHIVE, versions inchangees, aucun fichier supprime",
)
async def archiver_document(
    id_document: int,
    payload: ArchiveBody | None = None,
    utilisateur_courant: Utilisateur = Depends(
        require_role(RoleUtilisateur.MODERATEUR, RoleUtilisateur.ADMINISTRATEUR)
    ),
    db: AsyncSession = Depends(get_db),
) -> ArchiveResponse:
    document = await db.get(Document, id_document)
    if document is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Ce document n'existe pas.",
            details={"id_document": id_document},
        )

    # Perimetre : l'ADMINISTRATEUR n'est JAMAIS hors perimetre ; le MODERATEUR doit
    # couvrir le document (miroir couvre_document, regles Jalon 3 — perimetres EN MANDAT).
    if utilisateur_courant.role == RoleUtilisateur.MODERATEUR:
        perimetres = await charger_perimetres_en_mandat(db, utilisateur_courant.id)
        if not await couvre_document(db, perimetres, document):
            raise ErreurAPI(
                status_code=403,
                code="HORS_PERIMETRE",
                message="Ce document est hors de votre perimetre de moderation.",
                details={"id_document": document.id},
            )

    if document.statut == StatutDocument.ARCHIVE:
        raise ErreurAPI(
            status_code=409,
            code="DEJA_ARCHIVEE",
            message="Ce document est deja archive.",
            details={"id_document": document.id},
        )

    motif = payload.motif if payload is not None else None
    document.statut = StatutDocument.ARCHIVE  # versions INCHANGEES, aucun fichier supprime

    # Notification OBLIGATOIRE a l'auteur (titre contractuel « Document archivé : {titre} »)
    db.add(
        Notification(
            id_destinataire=document.id_auteur,
            type="ARCHIVAGE",
            titre=f"Document archivé : {document.titre}"[:200],
            contenu=motif,
            id_document=document.id,
        )
    )
    # Journalisation OBLIGATOIRE (contrat section 5.8)
    db.add(
        JournalActivite(
            id_utilisateur=utilisateur_courant.id,
            action="ARCHIVAGE_DOCUMENT",
            details={
                "id_document": document.id,
                "motif": motif,
                "id_moderateur": utilisateur_courant.id,
            },
        )
    )
    await db.commit()
    await db.refresh(document)
    return ArchiveResponse(
        id=document.id,
        statut=document.statut.value,
        date_archive=datetime.now(timezone.utc),
    )


# ------------------------------------------------------------------ POST /documents/{id}/versions
@router.post(
    "/{id_document}/versions",
    response_model=DocumentDepotResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ajout d'une nouvelle version du contenu (multipart) : metadonnees inchangees, re-moderation complete si etudiant",
)
async def ajouter_version(
    id_document: int,
    fichier: UploadFile = File(..., description="Fichier binaire de la nouvelle version (<= 20 Mo)"),
    commentaire: str | None = Form(None),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDepotResponse:
    # Contrat : « Auteur / Admin » — un MODERATEUR non-auteur -> 403 ACCES_REFUSE.
    document = await db.get(Document, id_document)
    if document is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Ce document n'existe pas.",
            details={"id_document": id_document},
        )
    if (
        utilisateur_courant.role != RoleUtilisateur.ADMINISTRATEUR
        and document.id_auteur != utilisateur_courant.id
    ):
        raise ErreurAPI(
            status_code=403,
            code="ACCES_REFUSE",
            message="Seul l'auteur du document (ou un administrateur) peut ajouter une version.",
        )
    # C3 (revue 2026-12-24) : l'archivage LOGIQUE est collant — l'ajout d'une version
    # ecrasait document.statut et desarchivait le document meme pour le staff.
    if document.statut == StatutDocument.ARCHIVE:
        raise ErreurAPI(
            status_code=409,
            code="DEJA_ARCHIVEE",
            message="Ce document est archivé : aucune nouvelle version ne peut être ajoutée.",
            details={"id_document": document.id},
        )

    # Les metadonnees (titre, type, module, promotion, visibilite...) ne changent PAS :
    # le couple type <-> extension du TYPE DU DOCUMENT est re-verifie, comme au depot.
    extension = await _extension_autorisee(db, document.id_type, fichier.filename)
    # streaming : 413 (taille) puis 415 (MIME reel) ; jamais le fichier entier en memoire
    depot = await storage.depot_streamant(fichier, extension)

    # Doublon SHA-256 du MEME document -> 409 DOUBLON_VERSION (re-deposer le meme
    # fichier comme « nouvelle version » n'a pas de sens) ; doublon d'un AUTRE
    # document -> 201 + alerte_doublon=true (coherence Jalon 2).
    doublon_meme_document = (
        await db.scalar(
            sa.select(sa.func.count(VersionDocument.id)).where(
                VersionDocument.id_document == document.id,
                VersionDocument.hash_sha256 == depot.hash_sha256,
            )
        )
    ) > 0
    if doublon_meme_document:
        raise ErreurAPI(
            status_code=409,
            code="DOUBLON_VERSION",
            message="Ce fichier est deja une version existante de ce document.",
            details={"hash_sha256": depot.hash_sha256},
        )
    alerte_doublon = await _doublon_existant(db, depot.hash_sha256)

    numero_max = (
        await db.scalar(
            sa.select(sa.func.max(VersionDocument.numero_version)).where(
                VersionDocument.id_document == document.id
            )
        )
    ) or 0

    statut = (
        StatutDocument.VALIDE
        if await _publie_en_direct(db, utilisateur_courant)
        else StatutDocument.EN_ATTENTE  # re-moderation COMPLETE : version ET document
    )
    version = VersionDocument(
        id_document=document.id,
        numero_version=numero_max + 1,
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
    document.id_version_courante = version.id  # nouvelle version courante
    document.statut = statut

    # Jalon 3 : search_vector reecrit (inclut le texte_ocr de la nouvelle version s'il existe)
    await _ecrire_search_vector(db, document, texte_ocr=version.texte_ocr)

    if statut == StatutDocument.VALIDE:
        db.add(
            JournalActivite(
                id_utilisateur=utilisateur_courant.id,
                action="AJOUT_VERSION",
                details={
                    "id_document": document.id,
                    "id_version": version.id,
                    "numero_version": version.numero_version,
                },
            )
        )
    await db.commit()
    await db.refresh(document)
    await db.refresh(version)

    # Reponse 201 : MEME FORME que POST /documents — les references viennent du document
    # (l'auteur du document, meme si c'est l'administrateur qui a depose la version).
    type_doc = await db.get(TypeDocument, document.id_type)
    module = await db.get(Module, document.id_module)
    promotion = await db.get(Promotion, document.id_promotion)
    axe = await db.get(Axe, document.id_axe) if document.id_axe is not None else None
    auteur = await db.get(Utilisateur, document.id_auteur)
    return _reponse_depot(
        document=document,
        version=version,
        type_doc=type_doc,
        module=module,
        promotion=promotion,
        axe=axe,
        auteur=auteur,
        alerte_doublon=alerte_doublon,
    )


# ------------------------------------------------------------------ POST /documents/{id}/rollback/{version_id}
@router.post(
    "/{id_document}/rollback/{version_id}",
    response_model=RollbackResponse,
    summary="Restaure une version anterieure comme version courante (aucun fichier supprime, aucune version modifiee)",
)
async def restaurer_version(
    id_document: int,
    version_id: int,
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RollbackResponse:
    document = await db.get(Document, id_document)
    if document is None:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Ce document n'existe pas.",
            details={"id_document": id_document},
        )
    version = await db.get(VersionDocument, version_id)
    if version is None or version.id_document != document.id:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cette version n'existe pas ou n'appartient pas a ce document.",
            details={"id_document": id_document, "id_version": version_id},
        )
    if (
        utilisateur_courant.role != RoleUtilisateur.ADMINISTRATEUR
        and document.id_auteur != utilisateur_courant.id
    ):
        raise ErreurAPI(
            status_code=403,
            code="ACCES_REFUSE",
            message="Seul l'auteur du document (ou un administrateur) peut restaurer une version.",
        )
    # C3 (revue 2026-12-24) : le rollback restaure document.statut = statut de la
    # version — il desarchivait un document ARCHIVE. L'archivage logique reste collant.
    if document.statut == StatutDocument.ARCHIVE:
        raise ErreurAPI(
            status_code=409,
            code="DEJA_ARCHIVEE",
            message="Ce document est archivé : il ne peut pas être restauré.",
            details={"id_document": document.id},
        )

    document.id_version_courante = version.id
    document.statut = version.statut  # coherence fiche : statut de la version restauree
    db.add(
        JournalActivite(
            id_utilisateur=utilisateur_courant.id,
            action="ROLLBACK_VERSION",
            details={
                "id_document": document.id,
                "id_version_courante": version.id,
                "numero_version": version.numero_version,
            },
        )
    )
    await db.commit()
    await db.refresh(document)
    return RollbackResponse(
        id_document=document.id,
        id_version_courante=document.id_version_courante,
        numero_version=version.numero_version,
        statut_document=document.statut.value,
    )
