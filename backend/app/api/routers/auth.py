"""Routes d'authentification du contrat (section 6) :
POST /auth/register, /auth/verify-email, /auth/login, /auth/refresh et GET /auth/me.
"""
import logging

import jwt
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import charger_perimetres_actifs, get_current_user, get_db
from app.core import security
from app.core.errors import ErreurAPI
from app.core.security import (
    creer_access_token,
    creer_refresh_token,
    creer_token_verification_email,
    decoder_jwt,
    detecter_role_matricule,
    hasher_mot_de_passe,
    verifier_mot_de_passe,
)
from app.models.academic import Departement, Promotion
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    PerimetrePublic,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    TokenResponse,
    UtilisateurPublic,
    VerifyEmailRequest,
)
from app.services.email_service import envoyer_email_verification

logger = logging.getLogger("ged_enspd.auth")

router = APIRouter(prefix="/auth", tags=["Auth"])

FORMATS_MATRICULES = {
    "ETUDIANT": "^[0-9]{2}G[0-9]{5}$ (ex. 24G00333)",
    "ENSEIGNANT_SIGIPES_ANTILOPE": "^[A-Z][0-9]{6}$ (ex. G133656)",
    "ENSEIGNANT_AIGLES": "^1[0-9]{6}$ (ex. 1234567)",
}


def _utilisateur_public(
    utilisateur: Utilisateur, perimetres: list[PerimetrePublic] | None = None
) -> UtilisateurPublic:
    schema = UtilisateurPublic.model_validate(utilisateur)
    if perimetres is not None:
        schema = schema.model_copy(update={"perimetres_actifs": perimetres})
    return schema


@router.post(
    "/register",
    response_model=UtilisateurPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Inscription publique (profil detecte par regex du matricule : ETUDIANT / ENSEIGNANT)",
)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> UtilisateurPublic:
    role = detecter_role_matricule(payload.matricule)
    if role is None:
        raise ErreurAPI(
            status_code=422,
            code="MATRICULE_INVALIDE",
            message="Le format du matricule ne correspond a aucun profil ENSPD reconnu (ETUDIANT ou ENSEIGNANT).",
            details={"formats_attendus": FORMATS_MATRICULES},
        )

    # B3 (revue 2026-12-24) : l'inscription ETUDIANT EXIGE le rattachement promotion +
    # département — sans eux, une annonce ciblée PROMOTION/DEPARTEMENT n'a aucun
    # destinataire. L'ENSEIGNANT reste sans promotion (son département est optionnel).
    if role == RoleUtilisateur.ETUDIANT.value and (
        payload.id_promotion is None or payload.id_departement is None
    ):
        raise ErreurAPI(
            status_code=422,
            code="CHAMP_REQUIS",
            message="L'inscription étudiant exige la promotion et le département.",
            details={"champ": "id_promotion" if payload.id_promotion is None else "id_departement"},
        )

    email = payload.email.lower()

    matricule_existant = await db.scalar(select(Utilisateur).where(Utilisateur.matricule == payload.matricule))
    if matricule_existant is not None:
        raise ErreurAPI(
            status_code=409,
            code="MATRICULE_DEJA_UTILISE",
            message="Ce matricule est deja utilise par un autre compte.",
            details={"champ": "matricule"},
        )

    email_existant = await db.scalar(select(Utilisateur).where(Utilisateur.email == email))
    if email_existant is not None:
        raise ErreurAPI(
            status_code=409,
            code="EMAIL_DEJA_UTILISE",
            message="Cette adresse e-mail est deja utilisee par un autre compte.",
            details={"champ": "email"},
        )

    # id_promotion / id_departement : OPTIONNELS au Jalon 1 — verifies seulement s'ils sont fournis
    if payload.id_promotion is not None and await db.get(Promotion, payload.id_promotion) is None:
        raise ErreurAPI(
            status_code=404,
            code="PROMOTION_INTROUVABLE",
            message="La promotion indiquee n'existe pas.",
            details={"champ": "id_promotion", "valeur": payload.id_promotion},
        )
    if payload.id_departement is not None and await db.get(Departement, payload.id_departement) is None:
        raise ErreurAPI(
            status_code=404,
            code="DEPARTEMENT_INTROUVABLE",
            message="Le departement indique n'existe pas.",
            details={"champ": "id_departement", "valeur": payload.id_departement},
        )

    utilisateur = Utilisateur(
        matricule=payload.matricule,
        email=email,
        nom=payload.nom.strip(),
        prenom=payload.prenom.strip(),
        mot_de_passe_hash=hasher_mot_de_passe(payload.mot_de_passe),
        role=RoleUtilisateur(role),
        statut_compte=StatutCompte.EN_ATTENTE_EMAIL,
        email_verifie=False,
        id_promotion=payload.id_promotion,
        id_departement=payload.id_departement,
    )
    db.add(utilisateur)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ErreurAPI(
            status_code=409,
            code="CONFLIT_DOUBLON",
            message="Matricule ou e-mail deja utilise (inscription concurrente).",
        ) from None
    await db.refresh(utilisateur)

    # E-mail de verification institutionnel (ou log du lien si DEV_LOG_VERIFICATION_LINK=true)
    jeton_verification = creer_token_verification_email(utilisateur.id)
    await envoyer_email_verification(utilisateur.email, jeton_verification)

    return _utilisateur_public(utilisateur)


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    summary="Verification de l'e-mail institutionnel (active le compte : email_verifie + ACTIF)",
)
async def verify_email(payload: VerifyEmailRequest, db: AsyncSession = Depends(get_db)) -> MessageResponse:
    try:
        contenu = decoder_jwt(payload.token, type_attendu=security.TYPE_VERIFICATION_EMAIL)
    except jwt.ExpiredSignatureError:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_EXPIRE",
            message="Le lien de verification a expire. Veuillez redemander un nouveau lien.",
        ) from None
    except jwt.InvalidTokenError:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_INVALIDE",
            message="Jeton de verification invalide.",
        ) from None

    utilisateur = await db.get(Utilisateur, int(contenu["sub"]))
    if utilisateur is None:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_INVALIDE",
            message="Jeton de verification invalide (compte inconnu).",
        )

    if not utilisateur.email_verifie:
        utilisateur.email_verifie = True
        utilisateur.statut_compte = StatutCompte.ACTIF
        await db.commit()

    return MessageResponse(message="Adresse e-mail verifiee : votre compte est desormais actif.")


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Connexion avec {matricule, mot_de_passe} uniquement",
)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    utilisateur = await db.scalar(select(Utilisateur).where(Utilisateur.matricule == payload.matricule))
    if utilisateur is None or not verifier_mot_de_passe(payload.mot_de_passe, utilisateur.mot_de_passe_hash):
        raise ErreurAPI(
            status_code=401,
            code="IDENTIFIANTS_INVALIDES",
            message="Matricule ou mot de passe incorrect.",
        )

    # Compte EN_ATTENTE_EMAIL (e-mail non verifie) ou SUSPENDU -> 403, JAMAIS 200 ni 401
    if utilisateur.statut_compte == StatutCompte.EN_ATTENTE_EMAIL:
        raise ErreurAPI(
            status_code=403,
            code="EMAIL_NON_VERIFIE",
            message="Votre compte est en attente de la verification de votre e-mail institutionnel. "
            "Ouvrez le lien recu par e-mail avant de vous connecter.",
        )
    if utilisateur.statut_compte == StatutCompte.SUSPENDU:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_SUSPENDU",
            message="Votre compte est suspendu. Contactez l'administration de la plateforme.",
        )

    perimetres: list[PerimetrePublic] = []
    if utilisateur.role == RoleUtilisateur.MODERATEUR:
        actifs = await charger_perimetres_actifs(db, utilisateur.id)
        perimetres = [PerimetrePublic.model_validate(p) for p in actifs]

    return TokenResponse(
        access_token=creer_access_token(utilisateur.id),
        refresh_token=creer_refresh_token(utilisateur.id),
        token_type="bearer",
        utilisateur=_utilisateur_public(utilisateur, perimetres),
    )


@router.post(
    "/refresh",
    response_model=RefreshResponse,
    summary="Rafraichissement du jeton d'acces (rotation du refresh token)",
)
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> RefreshResponse:
    try:
        contenu = decoder_jwt(payload.refresh_token, type_attendu=security.TYPE_REFRESH)
    except jwt.ExpiredSignatureError:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_EXPIRE",
            message="Le refresh token a expire. Veuillez vous reconnecter.",
        ) from None
    except jwt.InvalidTokenError:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_INVALIDE",
            message="Refresh token invalide.",
        ) from None

    utilisateur = await db.get(Utilisateur, int(contenu["sub"]))
    if utilisateur is None:
        raise ErreurAPI(status_code=401, code="TOKEN_INVALIDE", message="Refresh token invalide (compte inconnu).")
    if utilisateur.statut_compte == StatutCompte.SUSPENDU:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_SUSPENDU",
            message="Votre compte est suspendu. Contactez l'administration de la plateforme.",
        )

    return RefreshResponse(
        access_token=creer_access_token(utilisateur.id),
        refresh_token=creer_refresh_token(utilisateur.id),
        token_type="bearer",
    )


@router.get(
    "/me",
    response_model=UtilisateurPublic,
    summary="Profil courant (role + perimetres actifs si MODERATEUR)",
)
async def me(
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UtilisateurPublic:
    perimetres: list[PerimetrePublic] = []
    if utilisateur_courant.role == RoleUtilisateur.MODERATEUR:
        actifs = await charger_perimetres_actifs(db, utilisateur_courant.id)
        perimetres = [PerimetrePublic.model_validate(p) for p in actifs]
    return _utilisateur_public(utilisateur_courant, perimetres)
