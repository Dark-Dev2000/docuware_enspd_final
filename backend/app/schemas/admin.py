"""Schemas Pydantic v2 du domaine Admin / Modération avancée / Annonces (Jalon 4).

Les corps de requete sont en snake_case strict (extra="forbid" pour le JSON) ; les
noms de champs des reponses correspondent EXACTEMENT a la specification Jalon 4.
JAMAIS de mot_de_passe_hash ni de champ sensible dans une reponse.
"""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.utilisateur import RoleUtilisateur, StatutCompte


# ------------------------------------------------------------------ corps de requetes
class NominationBody(BaseModel):
    """Corps JSON EXACT de POST /api/admin/moderateurs (route C).

    TRONC_COMMUN exige niveau (422 sinon — meme regle que le script Jalon 3) ;
    date_fin_mandat, si fournie, doit etre FUTURE (422 sinon) — controle applicatif
    dans la route (meme regle pour un niveau)."""

    model_config = ConfigDict(extra="forbid")

    id_utilisateur: int
    type_perimetre: Literal["TRONC_COMMUN", "DEPARTEMENT", "FILIERE", "AXE"]
    id_cible: int
    niveau: int | None = None
    id_axe: int | None = None
    date_fin_mandat: date | None = None


class PerimetrePatchBody(BaseModel):
    """Corps JSON EXACT de PATCH /api/admin/moderateurs/{id}/perimetre (route D).

    {id} du chemin = id UTILISATEUR. Le NOUVEAU perimetre est controle QUOTA en
    comptant HORS le perimetre modifie (409 QUOTA_EXCEEDED si plein).
    Semantique des champs optionnels : type_perimetre/id_cible/niveau/id_axe sont en
    REMPLACEMENT (le client les renvoie comme a la nomination) ; `date_fin_mandat`
    suit la semantique PATCH — OMIS = inchangé, `null` explicite = effacement
    volontaire du mandat (distingue via model_fields_set dans la route)."""

    model_config = ConfigDict(extra="forbid")

    id_perimetre: int
    type_perimetre: Literal["TRONC_COMMUN", "DEPARTEMENT", "FILIERE", "AXE"]
    id_cible: int
    niveau: int | None = None
    id_axe: int | None = None
    actif: bool
    date_fin_mandat: date | None = None


class RequeteBody(BaseModel):
    """Corps JSON EXACT de POST /api/moderation/requetes (route I)."""

    model_config = ConfigDict(extra="forbid")

    cible: Literal["DOCUMENT", "COMPTE"]
    id_cible: int
    motif: str = Field(min_length=1, max_length=1000)


class TraitementBody(BaseModel):
    """Corps JSON EXACT de POST /api/admin/requetes/{id}/traiter (route H)."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["ACCEPTEE", "REJETEE"]
    commentaire_admin: str | None = None


class AvertissementBody(BaseModel):
    """Corps JSON EXACT de POST /api/moderation/avertissements (route J)."""

    model_config = ConfigDict(extra="forbid")

    id_utilisateur_cible: int
    nature: Literal["AVERTISSEMENT", "SUSPENSION"]
    motif: str = Field(min_length=1, max_length=1000)
    id_document: int | None = None


class AnnonceBody(BaseModel):
    """Corps JSON EXACT de POST /api/annonces (route K).

    CLASSE : id_cible = id MODULE et id_promotion OBLIGATOIRE dans le body (422 si
    absent — une classe = un module enseigne a une promotion)."""

    model_config = ConfigDict(extra="forbid")

    titre: str = Field(min_length=1, max_length=200)
    contenu: str = Field(min_length=1, max_length=5000)
    cible: Literal["CLASSE", "PROMOTION", "AXE", "FILIERE", "DEPARTEMENT"]
    id_cible: int
    id_promotion: int | None = None


class ArchiveBody(BaseModel):
    """Corps JSON EXACT (facultatif) de POST /api/documents/{id}/archive (route L)."""

    model_config = ConfigDict(extra="forbid")

    motif: str | None = None


# ------------------------------------------------------------------ route A : moderateurs
class PerimetreItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type_perimetre: str
    id_cible: int
    libelle_cible: str
    id_axe: int | None = None
    niveau: int | None = None
    actif: bool
    date_designation: date
    date_fin_mandat: date | None = None


class ModerateurItem(BaseModel):
    id_utilisateur: int
    matricule: str
    nom: str
    prenom: str
    email: str
    role: RoleUtilisateur
    # M4 (revue 2026-12-24) : rôle qui sera RESTAURÉ à la révocation (ENSEIGNANT /
    # ETUDIANT) ; null si inconnu (compte legacy) -> la révocation remet ETUDIANT.
    role_avant_nomination: str | None = None
    statut_compte: StatutCompte
    date_creation_compte: datetime
    perimetres: list[PerimetreItem]
    nombre_avertissements_recus: int


class QuotaNiveau(BaseModel):
    """Taux d'occupation d'un groupe (type_perimetre, id_cible, niveau) de perimetres
    ACTIFS : quota_max lu sur departement / filiere / axe (colonnes 0001)."""

    type_perimetre: str
    libelle: str
    niveau: int | None = None
    actifs: int
    quota_max: int
    source_quota: str  # "departement" | "filiere" | "axe"


class ModerateursResponse(BaseModel):
    items: list[ModerateurItem]
    quota_par_niveau: list[QuotaNiveau]
    total: int


# ------------------------------------------------------------------ route B : users (v1.1)
class UtilisateurItem(BaseModel):
    """Champs contractuels de GET /api/admin/users — JAMAIS de mot_de_passe_hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    nom: str
    prenom: str
    email: str
    role: RoleUtilisateur
    statut_compte: StatutCompte
    id_promotion: int | None
    id_departement: int | None


class UtilisateursResponse(BaseModel):
    items: list[UtilisateurItem]
    total: int
    page: int
    page_size: int


# ------------------------------------------------------------------ routes C / D / E
class PerimetreCree(BaseModel):
    id: int
    type_perimetre: str
    id_cible: int
    libelle_cible: str
    niveau: int | None = None
    date_fin_mandat: date | None = None


class OccupationQuota(BaseModel):
    actifs: int
    quota_max: int


class NominationResponse(BaseModel):
    """Reponse 201 de POST /api/admin/moderateurs."""

    id_utilisateur: int
    role: RoleUtilisateur
    perimetre: PerimetreCree
    quota: OccupationQuota


class PerimetrePatchResponse(BaseModel):
    """Reponse 200 de PATCH /api/admin/moderateurs/{id}/perimetre."""

    id_perimetre: int
    actif: bool
    date_fin_mandat: date | None = None
    quota: OccupationQuota


class RevocationResponse(BaseModel):
    """Reponse 200 de DELETE /api/admin/moderateurs/{id} (regle LITTERALE du contrat :
    remet l'utilisateur en ETUDIANT sans supprimer le compte)."""

    id_utilisateur: int
    role: str
    perimetres_desactives: int


# ------------------------------------------------------------------ route F : journal
class JournalUtilisateurRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    prenom: str
    role: RoleUtilisateur


class JournalItem(BaseModel):
    id: int
    action: str
    details: dict
    date_action: datetime
    utilisateur: JournalUtilisateurRef | None = None


class JournalResponse(BaseModel):
    items: list[JournalItem]
    total: int
    page: int
    page_size: int


# ------------------------------------------------------------------ routes G / H : requetes
class RequerantRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nom: str
    prenom: str


class RequeteItem(BaseModel):
    id: int
    cible: str
    id_cible: int
    resume_cible: str
    motif: str
    statut: str
    requerant: RequerantRef
    id_admin_traitant: int | None = None
    commentaire_admin: str | None = None
    date_creation: datetime
    date_traitement: datetime | None = None


class RequetesResponse(BaseModel):
    items: list[RequeteItem]
    total: int
    page: int
    page_size: int


class TraitementResponse(BaseModel):
    """Reponse 200 de POST /api/admin/requetes/{id}/traiter."""

    id: int
    statut: str
    effet: str  # DOCUMENT_ARCHIVE | COMPTE_SUSPENDU | AUCUN


# ------------------------------------------------------------------ route I : suggestion
class RequeteCreeeResponse(BaseModel):
    """Reponse 201 de POST /api/moderation/requetes."""

    id: int
    cible: str
    id_cible: int
    statut: str
    date_creation: datetime


# ------------------------------------------------------------------ route J : avertissement
class AvertissementResponse(BaseModel):
    """Reponse 201 de POST /api/moderation/avertissements."""

    id: int
    nature: str
    id_cible: int
    statut_compte_cible: str
    date_creation: datetime


# ------------------------------------------------------------------ route K : annonce
class AnnonceResponse(BaseModel):
    """Reponse 201 de POST /api/annonces."""

    id: int
    cible: str
    id_cible: int
    nombre_destinataires: int
    date_creation: datetime


# ------------------------------------------------------------------ route L : archivage
class ArchiveResponse(BaseModel):
    """Reponse 200 de POST /api/documents/{id}/archive (archivage LOGIQUE :
    aucune version modifiee, aucun fichier supprime)."""

    id: int
    statut: str
    date_archive: datetime


# ------------------------------------------------------------------ B3 (revue 2026-12-24) : affectation
class AffectationBody(BaseModel):
    """Body de PATCH /api/admin/utilisateurs/{id}/affectation — au moins un champ."""

    id_promotion: int | None = None
    id_departement: int | None = None


class AffectationResponse(BaseModel):
    """Reponse 200 de PATCH /api/admin/utilisateurs/{id}/affectation."""

    id: int
    matricule: str
    role: str
    id_promotion: int | None
    id_departement: int | None
