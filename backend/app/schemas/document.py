"""Schemas Pydantic v2 du domaine Documents / OCR / Referentiels (contrat section 6, Jalon 2).

Les corps de requete sont en snake_case strict (extra="forbid" pour le JSON) ; les
noms de champs des reponses correspondent EXACTEMENT a ceux du contrat.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.document import BadgeSource, OrigineDocument, StatutDocument, VisibiliteDocument
from app.models.utilisateur import RoleUtilisateur


# ------------------------------------------------------------------ requetes
class CreationDirecteRequest(BaseModel):
    """Corps JSON EXACT de POST /api/documents/create (creation Markdown/HTML -> PDF)."""

    model_config = ConfigDict(extra="forbid")

    titre: str = Field(min_length=1, max_length=255, examples=["Chapitre 1 — Introduction"])
    description: str | None = None
    contenu: str = Field(min_length=1, description="Contenu Markdown ou HTML du document")

    @field_validator("titre")
    @classmethod
    def _titre_non_vide(cls, valeur: str) -> str:
        """M9 (revue 2026-12-24) : le min_length s'applique au titre BRUT — «     »
        passait et créait un document au titre vide après strip côté route."""
        propre = (valeur or "").strip()
        if not propre:
            raise ValueError("Le titre ne peut pas etre vide ou compose d'espaces uniquement.")
        return propre
    id_type: int
    id_module: int
    id_promotion: int
    id_axe: int | None = None
    visibilite: VisibiliteDocument
    commentaire: str | None = None


# ------------------------------------------------------------------ references imbriquees
class TypeRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    libelle: str


class ModuleRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    nom: str


class PromotionRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    libelle: str
    niveau: int


class AxeRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    nom: str


class AuteurRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    prenom: str
    role: RoleUtilisateur


class VersionDepotRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero_version: int
    taille_octets: int
    hash_sha256: str
    nom_original: str | None
    commentaire: str | None


# ------------------------------------------------------------------ reponses document
class DocumentDepotResponse(BaseModel):
    """Reponse 201 de POST /documents et POST /documents/create."""

    id: int
    titre: str
    statut: StatutDocument
    visibilite: VisibiliteDocument
    origine: OrigineDocument
    badge_source: BadgeSource
    annee_academique: str
    type: TypeRef
    module: ModuleRef
    promotion: PromotionRef
    axe: AxeRef | None
    auteur: AuteurRef
    version: VersionDepotRef
    alerte_doublon: bool
    date_depot: datetime


class VersionFicheRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero_version: int
    statut: StatutDocument
    taille_octets: int
    hash_sha256: str
    nom_original: str | None
    commentaire: str | None
    date_depot: datetime


class DocumentFicheResponse(BaseModel):
    """Fiche complete de GET /documents/{id} : metadonnees + versions + auteur.

    Jalon 4 — EXTENSION DE CONTRAT VALIDEE PAR L'ARCHITECTE : `lien_whatsapp`
    (https://wa.me/?text=<titre encode URL>) construit cote serveur pour le bouton
    « Partager sur WhatsApp » du front."""

    id: int
    titre: str
    description: str | None
    statut: StatutDocument
    visibilite: VisibiliteDocument
    origine: OrigineDocument
    badge_source: BadgeSource
    annee_academique: str
    id_version_courante: int | None
    nombre_rejets: int
    date_creation: datetime
    type: TypeRef
    module: ModuleRef
    promotion: PromotionRef
    axe: AxeRef | None
    auteur: AuteurRef
    versions: list[VersionFicheRef]
    lien_whatsapp: str


class DocumentResume(BaseModel):
    """Fiche resumee d'un item de l'explorateur."""

    id: int
    titre: str
    statut: StatutDocument
    badge_source: BadgeSource
    visibilite: VisibiliteDocument
    origine: OrigineDocument
    type: TypeRef
    module: ModuleRef
    promotion: PromotionRef
    axe: AxeRef | None
    auteur: AuteurRef
    taille: int | None = None
    date_depot: datetime | None = None
    progression_ocr: int | None = None  # renseigne uniquement si TRAITEMENT_OCR


# ------------------------------------------------------------------ explorateur
class CompteurDepartement(BaseModel):
    id: int
    code: str
    nom: str
    nb: int


class CompteurFiliere(BaseModel):
    id: int
    code: str
    nom: str
    nb: int


class CompteurAxe(BaseModel):
    id: int
    code: str
    nom: str
    nb: int


class CompteurPromotion(BaseModel):
    id: int
    libelle: str
    niveau: int
    annee_academique: str
    nb: int


class CompteursExplorer(BaseModel):
    departements: list[CompteurDepartement]
    filieres: list[CompteurFiliere]
    axes: list[CompteurAxe]
    promotions: list[CompteurPromotion]


class PageDocuments(BaseModel):
    items: list[DocumentResume]
    total: int
    page: int
    page_size: int


class ExplorerResponse(BaseModel):
    compteurs: CompteursExplorer
    documents: PageDocuments


# ------------------------------------------------------------------ recherche (Jalon 3)
class DocumentResultat(DocumentResume):
    """Fiche resume identique a l'explorateur PLUS l'extrait plein texte :
    ts_headline('french', ...) avec StartSel='[' / StopSel=']' / MaxFragments=1 —
    du TEXTE BRUT surligne entre crochets, JAMAIS de balise HTML (risque XSS)."""

    extrait: str


class PageResultats(BaseModel):
    items: list[DocumentResultat]
    total: int
    page: int
    page_size: int


class RechercheResponse(BaseModel):
    """Reponse de GET /api/documents/search (contrat section 6, Jalon 3)."""

    resultats: PageResultats
    tri: str  # PERTINENCE | DATE


# ------------------------------------------------------------------ OCR
class OcrScanResponse(BaseModel):
    """Reponse 202 IMMEDIATE de POST /ocr/scan (PaddleOCR jamais synchrone)."""

    document_id: int
    job_id: int
    statut: str = "TRAITEMENT_OCR"
    progression: int = 0


class OcrStatutResponse(BaseModel):
    """Reponse de GET /ocr/status/{document_id} : statut DERIVE du job OCR."""

    document_id: int
    statut: str  # TRAITEMENT_OCR | PRET | ECHEC
    progression: int
    statut_document: str
    message_erreur: str | None


# ------------------------------------------------------------------ referentiels
class AxeReferentiel(BaseModel):
    id: int
    code: str
    nom: str
    niveau_debut_division: int


class FiliereReferentiel(BaseModel):
    id: int
    code: str
    nom: str
    niveau_debut_division: int | None
    axes: list[AxeReferentiel]


class DepartementReferentiel(BaseModel):
    id: int
    code: str
    nom: str
    filieres: list[FiliereReferentiel]


class FiliereTroncCommun(BaseModel):
    id: int
    code: str
    nom: str


class PromotionReferentiel(BaseModel):
    id: int
    code: str
    libelle: str
    niveau: int
    annee_academique: str


class ModuleReferentiel(BaseModel):
    id: int
    code: str
    nom: str
    id_filiere: int | None
    id_axe: int | None


class TypeDocumentReferentiel(BaseModel):
    id: int
    code: str
    libelle: str
    extensions: list[str]


class ExtensionReferentiel(BaseModel):
    id: int
    extension: str
    mime: str


class ReferentielResponse(BaseModel):
    """Arborescence complete en UNE reponse (GET /api/referentiels)."""

    departements: list[DepartementReferentiel]
    filieres_tronc_commun: list[FiliereTroncCommun]
    promotions: list[PromotionReferentiel]
    modules: list[ModuleReferentiel]
    types_documents: list[TypeDocumentReferentiel]
    extensions: list[ExtensionReferentiel]


# ------------------------------------------------------------------ B3 (revue 2026-12-24)
class DepartementInscription(BaseModel):
    """Département du formulaire d'inscription (route publique, lecture seule)."""

    id: int
    code: str
    nom: str


class PromotionInscription(BaseModel):
    """Promotion du formulaire d'inscription (route publique, lecture seule)."""

    id: int
    code: str
    libelle: str
    niveau: int


class ReferentielInscriptionResponse(BaseModel):
    """Reponse 200 de GET /api/referentiels/inscription (SANS jeton : le formulaire
    d'inscription n'est pas authentifie) — promotions + departements uniquement."""

    departements: list[DepartementInscription]
    promotions: list[PromotionInscription]
