"""Dependances FastAPI : get_db, get_current_user, require_role (contrat section 3)."""
from collections.abc import AsyncGenerator

import jwt
import sqlalchemy as sa
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.db import get_session
from app.core.errors import ErreurAPI
from app.models.moderation import PerimetreModerateur
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur

_http_bearer = HTTPBearer(auto_error=False, description="Jeton d'acces JWT (en-tete Authorization: Bearer).")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_session():
        yield session


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_http_bearer),
    db: AsyncSession = Depends(get_db),
) -> Utilisateur:
    if credentials is None or not credentials.credentials:
        raise ErreurAPI(
            status_code=401,
            code="NON_AUTHENTIFIE",
            message="Jeton d'acces manquant (en-tete Authorization: Bearer requis).",
        )
    try:
        payload = security.decoder_jwt(credentials.credentials, type_attendu=security.TYPE_ACCESS)
    except jwt.ExpiredSignatureError:
        raise ErreurAPI(
            status_code=401, code="TOKEN_EXPIRE", message="Le jeton d'acces a expire."
        ) from None
    except jwt.InvalidTokenError:
        raise ErreurAPI(status_code=401, code="TOKEN_INVALIDE", message="Jeton d'acces invalide.") from None

    utilisateur = await db.get(Utilisateur, int(payload["sub"]))
    if utilisateur is None:
        raise ErreurAPI(
            status_code=401, code="TOKEN_INVALIDE", message="Jeton d'acces invalide (compte inconnu)."
        )
    # M1 (revue 2026-12-24) : meme garde que login/refresh — un compte SUSPENDU ne
    # continue pas d'appeler l'API avec son jeton d'acces encore valide (30 min).
    if utilisateur.statut_compte == StatutCompte.SUSPENDU:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_SUSPENDU",
            message="Votre compte est suspendu. Contactez l'administration de la plateforme.",
        )
    # C4 (revue 2026-12-24) : un compte ENSEIGNANT vérifié mais pas encore validé par
    # l'administration ne consomme pas l'API (le login l'interdit déjà — garde en
    # profondeur si un jeton avait été émis avant l'introduction du statut).
    if utilisateur.statut_compte == StatutCompte.EN_ATTENTE_VALIDATION:
        raise ErreurAPI(
            status_code=403,
            code="COMPTE_EN_VALIDATION",
            message="Votre compte est vérifié mais en attente de validation par l'administration.",
        )
    return utilisateur


def require_role(*roles: RoleUtilisateur):
    """Fabrique de dependance RBAC : n'autorise que les roles passes en argument."""

    async def _verifier_role(utilisateur: Utilisateur = Depends(get_current_user)) -> Utilisateur:
        if utilisateur.role not in roles:
            raise ErreurAPI(
                status_code=403,
                code="ACCES_REFUSE",
                message="Role insuffisant pour cette action.",
                details={
                    "roles_requis": [r.value for r in roles],
                    "role_courant": utilisateur.role.value,
                },
            )
        return utilisateur

    return _verifier_role


async def charger_perimetres_actifs(db: AsyncSession, id_utilisateur: int) -> list[PerimetreModerateur]:
    resultat = await db.scalars(
        select(PerimetreModerateur).where(
            PerimetreModerateur.id_utilisateur == id_utilisateur,
            PerimetreModerateur.actif.is_(True),
        )
    )
    return list(resultat)


async def charger_perimetres_en_mandat(db: AsyncSession, id_utilisateur: int) -> list[PerimetreModerateur]:
    """Perimetres VRAIMENT actifs pour la moderation (regle Jalon 3, testee) :
    actif=true ET date_fin_mandat nulle ou FUTURE (un mandat expire ne compte plus).
    Utilisee par la file de moderation et par la decision (HORS_PERIMETRE)."""
    resultat = await db.scalars(
        select(PerimetreModerateur).where(
            PerimetreModerateur.id_utilisateur == id_utilisateur,
            PerimetreModerateur.actif.is_(True),
            sa.or_(
                PerimetreModerateur.date_fin_mandat.is_(None),
                PerimetreModerateur.date_fin_mandat >= sa.func.current_date(),
            ),
        )
    )
    return list(resultat)
