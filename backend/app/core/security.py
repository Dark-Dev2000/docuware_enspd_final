"""Securite : hachage Argon2 via pwdlib, JWT access/refresh, detection de matricule ENSPD.

NON NEGOCIABLE (contrat section 1 + consignes Jalon 1) :
- Hachage = pwdlib[argon2] (PasswordHash.recommended()) — passlib INTERDIT.
- pwdlib PasswordHash.verify(mot_de_passe_clair, hash) : le mot de passe EN CLAIR
  vient en PREMIER, le hash ENSUITE.
"""
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_hasheur = PasswordHash.recommended()  # Argon2id

# --- Regex officielles de matricules ENSPD (contrat section 4.1) ---
REGEX_ETUDIANT = re.compile(r"^[0-9]{2}G[0-9]{5}$")  # ex. 24G00333, 22G20075
REGEX_ENSEIGNANT_SIGIPES_ANTILOPE = re.compile(r"^[A-Z][0-9]{6}$")  # ex. G133656, P133657
REGEX_ENSEIGNANT_AIGLES = re.compile(r"^1[0-9]{6}$")  # ex. 1234567 (reforme MINFOPRA 2025)

# --- Types de jetons JWT ---
TYPE_ACCESS = "access"
TYPE_REFRESH = "refresh"
TYPE_VERIFICATION_EMAIL = "verification_email"
TYPE_REINITIALISATION_MDP = "reinitialisation_mdp"  # M5c (revue 2026-12-24)

# Lien de verification valable 48 h (la duree d'expiration des access/refresh vient du .env)
DUREE_VERIFICATION_EMAIL = timedelta(hours=48)
# M5c : jeton de réinitialisation de mot de passe court (30 minutes)
DUREE_REINITIALISATION_MDP = timedelta(minutes=30)


# ------------------------------------------------------------------ mots de passe
def hasher_mot_de_passe(mot_de_passe_clair: str) -> str:
    return _hasheur.hash(mot_de_passe_clair)


def verifier_mot_de_passe(mot_de_passe_clair: str, hash_stocke: str) -> bool:
    try:
        return _hasheur.verify(mot_de_passe_clair, hash_stocke)
    except Exception:
        # hash malforme ou algorithme inconnu : refuse sans lever d'exception interne
        return False


# ------------------------------------------------------------------ matricules
def detecter_role_matricule(matricule: str) -> str | None:
    """Pre-qualification du profil par regex du matricule : ETUDIANT, ENSEIGNANT ou None."""
    if REGEX_ETUDIANT.match(matricule):
        return "ETUDIANT"
    if REGEX_ENSEIGNANT_SIGIPES_ANTILOPE.match(matricule) or REGEX_ENSEIGNANT_AIGLES.match(matricule):
        return "ENSEIGNANT"
    return None


# ------------------------------------------------------------------ JWT
def _creer_jwt(*, sub: str, type_token: str, duree: timedelta, extra: dict | None = None) -> str:
    reglages = get_settings()
    maintenant = datetime.now(timezone.utc)
    payload: dict = {
        "sub": sub,
        "type": type_token,
        "iat": maintenant,
        "exp": maintenant + duree,
        "jti": uuid4().hex,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, reglages.jwt_secret, algorithm=reglages.jwt_algorithm)


def creer_access_token(id_utilisateur: int) -> str:
    return _creer_jwt(
        sub=str(id_utilisateur),
        type_token=TYPE_ACCESS,
        duree=timedelta(minutes=get_settings().access_token_expire_minutes),
    )


def creer_refresh_token(id_utilisateur: int) -> str:
    return _creer_jwt(
        sub=str(id_utilisateur),
        type_token=TYPE_REFRESH,
        duree=timedelta(days=get_settings().refresh_token_expire_days),
    )


def creer_refresh_token_avec_jti(id_utilisateur: int) -> tuple[str, str]:
    """M5e (revue 2026-12-24) : refresh token + son jti — le jti est mémorisé en base
    (utilisateur.refresh_jti_courant) pour la rotation : un refresh déjà consommé
    (jti != courant) est refusé 401 TOKEN_INVALIDE."""
    jeton = _creer_jwt(
        sub=str(id_utilisateur),
        type_token=TYPE_REFRESH,
        duree=timedelta(days=get_settings().refresh_token_expire_days),
    )
    return jeton, decoder_payload_sans_valider(jeton)["jti"]


def decoder_payload_sans_valider(token: str) -> dict:
    """Décode SANS vérifier la signature (usage interne : lire le jti du token
    qu'on vient de créer soi-même)."""
    reglages = get_settings()
    return jwt.decode(token, reglages.jwt_secret, algorithms=[reglages.jwt_algorithm])


def creer_token_reinitialisation_mdp(id_utilisateur: int) -> str:
    """M5c : jeton de réinitialisation de mot de passe (30 minutes)."""
    return _creer_jwt(
        sub=str(id_utilisateur),
        type_token=TYPE_REINITIALISATION_MDP,
        duree=DUREE_REINITIALISATION_MDP,
    )


def creer_token_verification_email(id_utilisateur: int) -> str:
    return _creer_jwt(sub=str(id_utilisateur), type_token=TYPE_VERIFICATION_EMAIL, duree=DUREE_VERIFICATION_EMAIL)


def decoder_jwt(token: str, *, type_attendu: str) -> dict:
    """Decode et valide un JWT ; leve jwt.ExpiredSignatureError / jwt.InvalidTokenError."""
    reglages = get_settings()
    payload = jwt.decode(token, reglages.jwt_secret, algorithms=[reglages.jwt_algorithm])
    if payload.get("type") != type_attendu:
        raise jwt.InvalidTokenError("Type de jeton inattendu.")
    return payload
