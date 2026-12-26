"""Routes d'authentification du contrat (section 6) :
POST /auth/register, /auth/verify-email, /auth/login, /auth/refresh et GET /auth/me.

Revue 2026-12-24 (lot B, point M5) :
- POST /auth/renvoi-verif                     — renvoi du lien de vérification (M5b)
- POST /auth/mot-de-passe-oublie              — demande de réinitialisation (M5c)
- POST /auth/reinitialisation-mot-de-passe    — consommation du jeton 30 min (M5c)
- register    : un compte JAMAIS vérifié (EN_ATTENTE_EMAIL) ne squatte plus le
               matricule de son vrai propriétaire — la réinscription le remplace (M5a) ;
               reforme 2026-12-26 : même protection étendue à l'EMAIL (un compte jamais
               vérifié qui squatte l'adresse est remplacé, fin des 409 répétés)
               + restriction de domaine e-mail institutionnel SUPPRIMÉE (toute adresse
               normale est acceptée, validation admin des enseignants conservée)
- login       : anti-bruteforce — 10 échecs en 15 min sur un matricule -> 429 (M5d)
- refresh     : rotation par jti — un refresh déjà consommé -> 401 TOKEN_INVALIDE (M5e)
"""
import logging
import time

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
    creer_refresh_token_avec_jti,
    creer_token_reinitialisation_mdp,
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
    MotDePasseOublieRequest,
    PerimetrePublic,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    ReinitialisationMotDePasseRequest,
    RenvoiVerifRequest,
    TokenResponse,
    UtilisateurPublic,
    VerifyEmailRequest,
)
from app.services.email_service import envoyer_email_reinitialisation, envoyer_email_verification

logger = logging.getLogger("ged_enspd.auth")

router = APIRouter(prefix="/auth", tags=["Auth"])

FORMATS_MATRICULES = {
    "ETUDIANT": "^[0-9]{2}G[0-9]{5}$ (ex. 24G00333)",
    "ENSEIGNANT_SIGIPES_ANTILOPE": "^[A-Z][0-9]{6}$ (ex. G133656)",
    "ENSEIGNANT_AIGLES": "^1[0-9]{6}$ (ex. 1234567)",
}

# ------------------------------------------------------------------ M5d : anti-bruteforce
# Compteur en mémoire (un seul process uvicorn en prod compose ; le worker OCR ne
# sert pas /auth/login). 10 échecs de mot de passe en 15 minutes sur un même
# matricule -> 429 TROP_DE_TENTATIVES, même avec le bon mot de passe. Le compteur
# est réarmé par une connexion réussie.
_SEUIL_ECHECS = 10
_FENETRE_SECONDES = 15 * 60
_echecs_connexion: dict[str, list[float]] = {}


def _purger_et_compter(matricule: str) -> int:
    maintenant = time.monotonic()
    horodatages = [t for t in _echecs_connexion.get(matricule, []) if maintenant - t < _FENETRE_SECONDES]
    _echecs_connexion[matricule] = horodatages
    return len(horodatages)


def _enregistrer_echec(matricule: str) -> None:
    _echecs_connexion.setdefault(matricule, []).append(time.monotonic())


def _rearmement(matricule: str) -> None:
    _echecs_connexion.pop(matricule, None)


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

    # Reforme 2026-12-26 (demande du propriétaire) : la restriction de domaine e-mail
    # INSTITUTIONNEL est SUPPRIMÉE — toute adresse e-mail normale (Gmail, Yahoo, etc.)
    # est acceptée pour tous les profils. La barrière anti-usurpation d'un matricule
    # enseignant reste la vérification e-mail + la validation MANUELLE de l'administration
    # (EN_ATTENTE_VALIDATION -> POST /api/admin/utilisateurs/{id}/activer-enseignant).

    # M5a (revue 2026-12-24) : un compte EN_ATTENTE_EMAIL (jamais vérifié) qui occupe
    # le matricule est REMPLACÉ par la réinscription du vrai propriétaire — sinon un
    # imposteur (ou une fausse manip) bloque définitivement le matricule réel.
    # Un compte VÉRIFIÉ (ACTIF / SUSPENDU) reste intrusif : 409 MATRICULE_DEJA_UTILISE.
    matricule_existant = await db.scalar(select(Utilisateur).where(Utilisateur.matricule == payload.matricule))
    remplacable = (
        matricule_existant is not None
        and matricule_existant.statut_compte == StatutCompte.EN_ATTENTE_EMAIL
        and not matricule_existant.email_verifie
    )
    if matricule_existant is not None and not remplacable:
        raise ErreurAPI(
            status_code=409,
            code="MATRICULE_DEJA_UTILISE",
            message="Ce matricule est deja utilise par un compte existant et verifie. "
            "Connectez-vous directement ou utilisez « Mot de passe oublie ».",
            details={"champ": "matricule"},
        )

    # Reforme 2026-12-26 : la protection M5a est étendue à l'EMAIL — BUG SIGNALEMENT
    # (« matricule deja pris » alors que le matricule est neuf) : le premier e-mail de
    # verification n'arrive pas en local, l'inscription reussie reste EN_ATTENTE_EMAIL et
    # SQUATTE l'adresse ; toute nouvelle tentative (autre matricule + meme e-mail) tombait
    # en 409 EMAIL_DEJA_UTILISE, affiché par le front comme « matricule ou e-mail deja
    # utilise ». Desormais un compte jamais verifie qui squatte l'adresse est REMPLACE
    # (supprime) par la nouvelle inscription — un compte verifie reste protege (409).
    email_existant = await db.scalar(select(Utilisateur).where(Utilisateur.email == email))
    cible_id = matricule_existant.id if remplacable else None
    if email_existant is not None and email_existant.id != cible_id:
        email_remplacable = (
            email_existant.statut_compte == StatutCompte.EN_ATTENTE_EMAIL
            and not email_existant.email_verifie
        )
        if not email_remplacable:
            raise ErreurAPI(
                status_code=409,
                code="EMAIL_DEJA_UTILISE",
                message="Cette adresse e-mail est deja utilisee par un compte existant et verifie. "
                "Connectez-vous directement ou utilisez « Mot de passe oublie ».",
                details={"champ": "email"},
            )
        # L'adresse appartient à un compte JAMAIS vérifié : il est absorbé pour libérer
        # l'e-mail. Flush immédiat : exécute le DELETE avant l'INSERT suivant (sinon
        # l'unité de work de SQLAlchemy passe les DELETE après les INSERT et l'unicité
        # de utilisateur.email lève une IntegrityError). Ce compte ne possède rien
        # (jamais connecté : aucun document/annonce/notification ne peut le référencer).
        await db.delete(email_existant)
        await db.flush()

    # id_promotion / id_departement : verifies seulement s'ils sont fournis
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

    if remplacable:
        # M5a : mise à jour du compte en attente (le matricule est conservé)
        utilisateur = matricule_existant
        utilisateur.email = email
        utilisateur.nom = payload.nom.strip()
        utilisateur.prenom = payload.prenom.strip()
        utilisateur.mot_de_passe_hash = hasher_mot_de_passe(payload.mot_de_passe)
        utilisateur.id_promotion = payload.id_promotion
        utilisateur.id_departement = payload.id_departement
        utilisateur.refresh_jti_courant = None
    else:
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
    summary="Verification de l'adresse e-mail (active le compte : email_verifie + ACTIF)",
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
        # C4 (arbitre « les deux ») : un ENSEIGNANT reste EN_ATTENTE_VALIDATION après
        # la vérification de son e-mail — l'ADMINISTRATEUR doit l'activer manuellement
        # (POST /api/admin/utilisateurs/{id}/activer-enseignant). Les ETUDIANTS
        # passent directement ACTIF.
        if utilisateur.role == RoleUtilisateur.ENSEIGNANT:
            utilisateur.statut_compte = StatutCompte.EN_ATTENTE_VALIDATION
        else:
            utilisateur.statut_compte = StatutCompte.ACTIF
        await db.commit()

    if utilisateur.statut_compte == StatutCompte.EN_ATTENTE_VALIDATION:
        return MessageResponse(
            message="Adresse e-mail verifiee : votre compte enseignant est en attente "
            "de validation par l'administration de la plateforme."
        )
    return MessageResponse(message="Adresse e-mail verifiee : votre compte est desormais actif.")


@router.post(
    "/renvoi-verif",
    response_model=MessageResponse,
    summary="M5b : renvoi du lien de vérification d'un compte en attente (réponse générique)",
)
async def renvoyer_verification(
    payload: RenvoiVerifRequest, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    utilisateur = await db.scalar(select(Utilisateur).where(Utilisateur.matricule == payload.matricule))
    if utilisateur is not None and (
        utilisateur.statut_compte == StatutCompte.EN_ATTENTE_EMAIL and not utilisateur.email_verifie
    ):
        jeton = creer_token_verification_email(utilisateur.id)
        await envoyer_email_verification(utilisateur.email, jeton)
    # Réponse TOUJOURS générique : aucun indice sur l'existence / le statut du compte
    # (pas d'énumération de matricules).
    return MessageResponse(
        message="Si votre compte est en attente de verification, un nouveau lien vient de partir."
    )


@router.post(
    "/mot-de-passe-oublie",
    response_model=MessageResponse,
    summary="M5c : demande de réinitialisation du mot de passe par e-mail (réponse générique)",
)
async def mot_de_passe_oublie(
    payload: MotDePasseOublieRequest, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    email = payload.email.lower()
    utilisateur = await db.scalar(select(Utilisateur).where(Utilisateur.email == email))
    # M5c : un compte SUSPENDU ne peut pas réinitialiser son mot de passe (aucun jeton
    # émis, la réponse reste générique pour ne pas fuir le statut).
    if utilisateur is not None and utilisateur.statut_compte != StatutCompte.SUSPENDU:
        jeton = creer_token_reinitialisation_mdp(utilisateur.id)
        await envoyer_email_reinitialisation(utilisateur.email, jeton)
    return MessageResponse(
        message="Si cette adresse correspond a un compte actif, un lien de reinitialisation vient de partir."
    )


@router.post(
    "/reinitialisation-mot-de-passe",
    response_model=MessageResponse,
    summary="M5c : choisit un nouveau mot de passe avec le jeton reçu (valable 30 min)",
)
async def reinitialiser_mot_de_passe(
    payload: ReinitialisationMotDePasseRequest, db: AsyncSession = Depends(get_db)
) -> MessageResponse:
    try:
        contenu = decoder_jwt(payload.token, type_attendu=security.TYPE_REINITIALISATION_MDP)
    except jwt.ExpiredSignatureError:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_EXPIRE",
            message="Le lien de reinitialisation a expire. Refaites une demande.",
        ) from None
    except jwt.InvalidTokenError:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_INVALIDE",
            message="Jeton de reinitialisation invalide.",
        ) from None

    utilisateur = await db.get(Utilisateur, int(contenu["sub"]))
    if utilisateur is None or utilisateur.statut_compte == StatutCompte.SUSPENDU:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_INVALIDE",
            message="Jeton de reinitialisation invalide.",
        )

    utilisateur.mot_de_passe_hash = hasher_mot_de_passe(payload.nouveau_mot_de_passe)
    # Sécurité : toute session déjà émise (refresh) est invalidée par la réinitialisation
    utilisateur.refresh_jti_courant = None
    await db.commit()

    return MessageResponse(message="Votre mot de passe a ete reinitialise. Vous pouvez vous connecter.")


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Connexion avec {matricule, mot_de_passe} uniquement",
)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    matricule = payload.matricule

    # M5d : garde anti-bruteforce AVANT même la vérification du mot de passe
    if _purger_et_compter(matricule) >= _SEUIL_ECHECS:
        raise ErreurAPI(
            status_code=429,
            code="TROP_DE_TENTATIVES",
            message="Trop de tentatives de connexion. Reessayez dans 15 minutes.",
            details={"seuil": _SEUIL_ECHECS, "fenetre_secondes": _FENETRE_SECONDES},
        )

    utilisateur = await db.scalar(select(Utilisateur).where(Utilisateur.matricule == matricule))
    if utilisateur is None or not verifier_mot_de_passe(payload.mot_de_passe, utilisateur.mot_de_passe_hash):
        _enregistrer_echec(matricule)
        raise ErreurAPI(
            status_code=401,
            code="IDENTIFIANTS_INVALIDES",
            message="Matricule ou mot de passe incorrect.",
        )

    # Compte EN_ATTENTE_EMAIL (e-mail non verifie), EN_ATTENTE_VALIDATION (enseignant
    # vérifié en attente d'activation admin, C4) ou SUSPENDU -> 403, JAMAIS 200 ni 401
    if utilisateur.statut_compte == StatutCompte.EN_ATTENTE_EMAIL:
        raise ErreurAPI(
            status_code=403,
            code="EMAIL_NON_VERIFIE",
            message="Votre compte est en attente de la verification de votre adresse e-mail. "
            "Ouvrez le lien recu par e-mail avant de vous connecter.",
        )
    if utilisateur.statut_compte == StatutCompte.EN_ATTENTE_VALIDATION:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_EN_VALIDATION",
            message="Votre compte est vérifié mais en attente de validation par l'administration "
            "de la plateforme.",
        )
    if utilisateur.statut_compte == StatutCompte.SUSPENDU:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_SUSPENDU",
            message="Votre compte est suspendu. Contactez l'administration de la plateforme.",
        )

    # usage légitime : le compteur d'échecs est réarmé
    _rearmement(matricule)

    perimetres: list[PerimetrePublic] = []
    if utilisateur.role == RoleUtilisateur.MODERATEUR:
        actifs = await charger_perimetres_actifs(db, utilisateur.id)
        perimetres = [PerimetrePublic.model_validate(p) for p in actifs]

    # M5e : le jti du refresh émis devient LE refresh courant du compte
    jeton_refresh, jti_refresh = creer_refresh_token_avec_jti(utilisateur.id)
    utilisateur.refresh_jti_courant = jti_refresh
    await db.commit()

    return TokenResponse(
        access_token=creer_access_token(utilisateur.id),
        refresh_token=jeton_refresh,
        token_type="bearer",
        utilisateur=_utilisateur_public(utilisateur, perimetres),
    )


@router.post(
    "/refresh",
    response_model=RefreshResponse,
    summary="Rafraichissement du jeton d'acces (rotation du refresh token, M5e)",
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
    if utilisateur.statut_compte == StatutCompte.EN_ATTENTE_VALIDATION:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_EN_VALIDATION",
            message="Votre compte est vérifié mais en attente de validation par l'administration.",
        )

    # M5e (revue 2026-12-24) : rotation — un refresh déjà consommé (jti != courant)
    # ne peut pas être rejoué. Le premier usage d'un token antérieur à la migration
    # (colonne NULL) est toléré : la rotation s'installe dès cette consommation.
    if utilisateur.refresh_jti_courant is not None and contenu.get("jti") != utilisateur.refresh_jti_courant:
        raise ErreurAPI(
            status_code=401,
            code="TOKEN_INVALIDE",
            message="Refresh token deja consomme (rotation). Reconnectez-vous.",
        )

    jeton_refresh, jti_refresh = creer_refresh_token_avec_jti(utilisateur.id)
    utilisateur.refresh_jti_courant = jti_refresh
    await db.commit()

    return RefreshResponse(
        access_token=creer_access_token(utilisateur.id),
        refresh_token=jeton_refresh,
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
