"""Route GET /versions/{id}/download du contrat (section 6, Jalon 2) :
verifie la visibilite (403 ACCES_REFUSE sinon) puis renvoie le fichier en streaming.
Nom servi = titre du document + extension reelle ; ?inline=true -> Content-Disposition
inline pour l'apercu PDF dans le navigateur, sinon attachment.
"""
import logging
import mimetypes
import unicodedata
from urllib.parse import quote

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.api.routers.documents import _charger_pour_acces, _verifier_acces
from app.core.errors import ErreurAPI
from app.models.document import VersionDocument
from app.models.utilisateur import Utilisateur
from app.services import storage

logger = logging.getLogger("ged_enspd.versions")

router = APIRouter(prefix="/versions", tags=["Versions"])


@router.get(
    "/{id_version}/download",
    summary="Telecharge le fichier d'une version (apres verification de la visibilite)",
    response_class=FileResponse,
)
async def telecharger_version(
    id_version: int,
    inline: bool = Query(False, description="true : apercu inline (PDF navigateur), sinon attachment"),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    version = await db.get(VersionDocument, id_version)
    if version is None:
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE", message="Cette version de document n'existe pas.",
            details={"id_version": id_version},
        )
    document = await _charger_pour_acces(db, version.id_document)
    await _verifier_acces(db, document, utilisateur_courant)

    chemin = storage.chemin_absolu(version.chemin_fichier)
    if not chemin.is_file():
        logger.error("Fichier de stockage introuvable pour la version %s : %s", version.id, chemin)
        raise ErreurAPI(
            status_code=404, code="INTROUVABLE",
            message="Le fichier associe a cette version est introuvable sur le stockage.",
        )

    extension = chemin.suffix.lstrip(".").lower() or "bin"
    mime = mimetypes.guess_type(chemin.name)[0] or "application/octet-stream"
    nom_complet = f"{document.titre}.{extension}"

    # fallback ASCII + nom UTF-8 (RFC 5987) pour les titres accentues
    sans_accents = unicodedata.normalize("NFKD", nom_complet)
    sans_accents = "".join(c for c in sans_accents if not unicodedata.combining(c))
    fallback = "".join(
        c if c.isascii() and (c.isalnum() or c in " ._-") else "_" for c in sans_accents
    ).strip() or "document"
    disposition = (
        f"{'inline' if inline else 'attachment'}; "
        f"filename=\"{fallback}\"; filename*=UTF-8''{quote(nom_complet)}"
    )
    return FileResponse(chemin, media_type=mime, headers={"Content-Disposition": disposition})
