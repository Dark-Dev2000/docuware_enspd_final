"""Point d'entree FastAPI de la GED ENSPD : app, CORS, erreurs JSON uniformes.

Format d'erreur uniforme (contrat section 6) : {"code", "message", "details"}
pour TOUTES les erreurs, y compris 404/405 framework et 422 de validation.
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as HTTPExceptionStarlette

from app.api.routers import (
    admin,
    annonces,
    auth,
    documents,
    moderation,
    notifications,
    ocr,
    referentiels,
    versions,
)
from app.core.config import get_settings

logger = logging.getLogger("ged_enspd")

reglages = get_settings()

app = FastAPI(
    title="GED ENSPD — API",
    description=(
        "API de la Gestion Électronique des Documents de l'ENSPD (Université de Douala). "
        "Contrat technique : ARCHITECTURE.md (source de vérité)."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=reglages.origines_cors,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(referentiels.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(ocr.router, prefix="/api")
app.include_router(versions.router, prefix="/api")
app.include_router(moderation.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(annonces.router, prefix="/api")

_CODES_PAR_STATUT = {
    400: "REQUETE_INVALIDE",
    401: "NON_AUTHENTIFIE",
    403: "ACCES_REFUSE",
    404: "INTROUVABLE",
    405: "METHODE_NON_PERMISE",
    409: "CONFLIT",
    413: "FICHIER_TROP_VOLUMINEUX",
    422: "VALIDATION_ERROR",
    500: "ERREUR_INTERNE",
}


def _reponse_erreur(
    status_code: int, code: str, message: str, details: dict | list | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": message, "details": details if details is not None else {}},
    )


@app.exception_handler(HTTPExceptionStarlette)
async def gerer_http_exception(request: Request, exc: HTTPExceptionStarlette) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        return _reponse_erreur(
            exc.status_code, str(detail["code"]), str(detail.get("message", "")), detail.get("details")
        )
    return _reponse_erreur(
        exc.status_code,
        _CODES_PAR_STATUT.get(exc.status_code, "ERREUR"),
        str(detail) if detail else "Erreur.",
    )


@app.exception_handler(RequestValidationError)
async def gerer_erreur_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for erreur in exc.errors():
        loc = [str(x) for x in erreur.get("loc", [])]
        champ = ".".join(loc[1:]) if len(loc) > 1 else ".".join(loc)
        details.append(
            {"champ": champ, "message": str(erreur.get("msg", "")), "type": str(erreur.get("type", ""))}
        )
    return _reponse_erreur(
        422,
        "VALIDATION_ERROR",
        "Corps de requête invalide : champ manquant, type incorrect ou champ non autorisé.",
        details,
    )


@app.exception_handler(Exception)
async def gerer_exception_inattendue(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Erreur interne non gérée : %s %s", request.method, request.url.path)
    return _reponse_erreur(500, "ERREUR_INTERNE", "Erreur interne du serveur.")
