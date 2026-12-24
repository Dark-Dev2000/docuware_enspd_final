"""Schemas Pydantic v2 pour l'authentification (contrat section 6 — corps JSON EXACTS).

`extra="forbid"` : tout champ supplementaire dans le corps est refuse (422).
Aucun alias camelCase : les noms sont exactement ceux du contrat, en snake_case.
"""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.moderation import TypePerimetre
from app.models.utilisateur import RoleUtilisateur, StatutCompte


# ------------------------------------------------------------------ requetes
class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matricule: str = Field(min_length=1, max_length=20, examples=["24G00333"])
    email: EmailStr
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    mot_de_passe: str = Field(min_length=8, max_length=128)
    # Optionnels au Jalon 1 : acceptes si presents, JAMAIS requis (pas de 422 pour leur absence)
    id_promotion: int | None = Field(default=None)
    id_departement: int | None = Field(default=None)


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1)


class RenvoiVerifRequest(BaseModel):
    """M5b (revue 2026-12-24) : renvoi du lien de vérification."""

    model_config = ConfigDict(extra="forbid")

    matricule: str = Field(min_length=1, max_length=20, examples=["24G00333"])


class MotDePasseOublieRequest(BaseModel):
    """M5c (revue 2026-12-24) : demande de réinitialisation par e-mail."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr


class ReinitialisationMotDePasseRequest(BaseModel):
    """M5c : consommateur du jeton de réinitialisation (30 minutes)."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1)
    nouveau_mot_de_passe: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matricule: str = Field(min_length=1, max_length=20, examples=["24G00333"])
    mot_de_passe: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1)


# ------------------------------------------------------------------ reponses
class PerimetrePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type_perimetre: TypePerimetre
    id_cible: int
    id_axe: int | None
    niveau: int | None
    date_designation: date
    date_fin_mandat: date | None
    actif: bool


class UtilisateurPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    matricule: str
    email: str
    nom: str
    prenom: str
    role: RoleUtilisateur
    statut_compte: StatutCompte
    email_verifie: bool
    id_promotion: int | None
    id_departement: int | None
    date_creation: datetime
    # Popule uniquement pour les MODERATEUR (liste vide sinon)
    perimetres_actifs: list[PerimetrePublic] = []


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    utilisateur: UtilisateurPublic


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str  # rotation : un nouveau refresh token est emis
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str
