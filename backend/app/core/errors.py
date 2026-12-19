"""Format d'erreur JSON uniforme {"code", "message", "details"} (contrat section 6).

Toute erreur HTTP (401, 403, 404, 409, 413, 422...) est rendue par le gestionnaire
d'erreurs de app.main.py sous cette forme exacte, avec les trois cles.
"""
from fastapi import HTTPException


class ErreurAPI(HTTPException):
    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: dict | list | None = None,
    ) -> None:
        super().__init__(
            status_code=status_code,
            detail={
                "code": code,
                "message": message,
                "details": details if details is not None else {},
            },
        )
