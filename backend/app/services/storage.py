"""Depot streaming des fichiers (contrat sections 3 et 4.3) — Jalon 2.

NON NEGOCIABLE :
- Lecture PAR CHUNKS : jamais de fichier entier en memoire ; refus des que la taille
  depasse settings.max_upload_octets (20 Mo) -> HTTP 413 FICHIER_TROP_VOLUMINEUX.
- MIME REEL via python-magic (libmagic), compare a l'extension declaree ; incoherence
  (ex. JPEG renomme en .pdf) -> HTTP 415 TYPE_NON_AUTORISE. Le controle MIME est effectue
  APRES la limite de taille pour que le 413 prime sur un fichier trop volumineux.
- Empreinte SHA-256 calculee au fil de la lecture (alerte doublon cote metier).
- Fichier ecrit sous STORAGE_PATH/documents/{uuid}.{extension} : JAMAIS le nom original
  dans le chemin (le nom original est conserve en base sur version_document.nom_original).
"""
import hashlib
import uuid as module_uuid
from pathlib import Path
from typing import NamedTuple

import magic

from app.core.config import get_settings
from app.core.errors import ErreurAPI

TAILLE_CHUNK = 1024 * 1024  # 1 Mo

# MIME reels acceptes par extension declaree (tolerance libmagic : les OOXML sont parfois
# vus comme application/zip selon la version de libmagic).
MIMES_PAR_EXTENSION: dict[str, tuple[str, ...]] = {
    "pdf": ("application/pdf",),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    ),
    "pptx": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
    ),
    "jpg": ("image/jpeg",),
    "jpeg": ("image/jpeg",),
    "png": ("image/png",),
    "txt": ("text/plain",),
    "md": ("text/plain", "text/markdown", "text/x-markdown"),
    # usages internes (archive des pages d'un scan, PDF genere par le serveur)
    "zip": ("application/zip",),
}


class DepotFichier(NamedTuple):
    chemin: str  # chemin RELATIF a STORAGE_PATH (ex. documents/{uuid}.pdf)
    hash_sha256: str
    taille_octets: int
    mime: str


def chemin_absolu(chemin_relatif: str) -> Path:
    """Resout un chemin relatif a STORAGE_PATH (ex. documents/{uuid}.pdf)."""
    return Path(get_settings().storage_path) / chemin_relatif


def _repertoires_documents() -> Path:
    repertoire = chemin_absolu("documents")
    repertoire.mkdir(parents=True, exist_ok=True)
    return repertoire


def _erreur_trop_volumineux(taille_octets: int) -> ErreurAPI:
    reglages = get_settings()
    return ErreurAPI(
        status_code=413,
        code="FICHIER_TROP_VOLUMINEUX",
        message="Le fichier depasse la taille maximale autorisee (20 Mo).",
        details={"taille_max_octets": reglages.max_upload_octets, "taille_recue_octets": taille_octets},
    )


def _erreur_type_non_autorise(message: str, details: dict) -> ErreurAPI:
    return ErreurAPI(status_code=415, code="TYPE_NON_AUTORISE", message=message, details=details)


# En-têtes d'EXECUTABLES jamais legitimes pour les formats de la GED (revue 2026-12-24) :
# PE/Windows (MZ), ELF/Linux, Mach-O (4 variantes), Java class.
ENTETES_EXECUTABLES: tuple[bytes, ...] = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
)

# Formats OOXML qui DOIVENT etre une archive ZIP structurée ([Content_Types].xml)
EXTENSIONS_OOXML = frozenset({"docx", "pptx", "xlsx"})


def _verifier_contenu_fichier(chemin: Path, extension: str) -> None:
    """Revue 2026-12-24 (mineur « ZIP contenant un .exe, renommé .docx ») : contrôle du
    CONTENU au-delà du MIME déclaré — certains libmagic (image Docker slim) voient le
    ZIP déguisé comme application/zip, toléré pour les OOXML :
    - tout en-tête d'exécutable (PE/ELF/Mach-O) est refusé 415, quel que soit le format ;
    - docx/pptx/xlsx doivent contenir [Content_Types].xml (structure OOXML valide)."""
    with chemin.open("rb") as fichier:
        entete = fichier.read(8)
    for marqueur in ENTETES_EXECUTABLES:
        if entete.startswith(marqueur):
            raise _erreur_type_non_autorise(
                "Le contenu du fichier ressemble a un executable : depot refuse.",
                {"extension_declaree": extension},
            )
    if extension in EXTENSIONS_OOXML:
        import zipfile

        try:
            with zipfile.ZipFile(chemin) as archive:
                if "[Content_Types].xml" not in archive.namelist():
                    raise _erreur_type_non_autorise(
                        "Le fichier n'est pas un document Office valide (structure OOXML "
                        "absente) : depot refuse.",
                        {"extension_declaree": extension},
                    )
        except zipfile.BadZipFile as erreur:
            raise _erreur_type_non_autorise(
                "Le fichier declare comme document Office n'est pas une archive valide.",
                {"extension_declaree": extension},
            ) from erreur


async def depot_streamant(fichier, extension: str) -> DepotFichier:
    """Ecrit un fichier envoye par le client en le lisant par chunks.

    - HTTP 413 des que la taille cumulee depasse max_upload_octets (refus immediat,
      le fichier partiel est supprime du disque) ;
    - HTTP 415 si le MIME reel (python-magic, lu sur le premier chunk) ne correspond
      pas a l'extension declaree ;
    - retourne (chemin relatif, hash sha256, taille octets, mime detecte).
    """
    reglages = get_settings()
    destination = _repertoires_documents() / f"{module_uuid.uuid4().hex}.{extension}"
    hasheur = hashlib.sha256()
    taille = 0
    mime: str | None = None
    try:
        with destination.open("wb") as sortie:
            while True:
                bloc = await fichier.read(TAILLE_CHUNK)
                if not bloc:
                    break
                if mime is None:
                    mime = magic.from_buffer(bloc[: 64 * 1024], mime=True)
                taille += len(bloc)
                if taille > reglages.max_upload_octets:
                    raise _erreur_trop_volumineux(taille)
                hasheur.update(bloc)
                sortie.write(bloc)
        mimes_acceptes = MIMES_PAR_EXTENSION.get(extension, ())
        if mime is None or mime not in mimes_acceptes:
            raise _erreur_type_non_autorise(
                "Le type reel du fichier ne correspond pas a son extension declaree.",
                {"extension_declaree": extension, "mime_detecte": mime, "mimes_attendus": list(mimes_acceptes)},
            )
        # revue 2026-12-24 : contrôle du CONTENU (exécutables déguisés, OOXML valide)
        _verifier_contenu_fichier(destination, extension)
    except BaseException:
        destination.unlink(missing_ok=True)  # jamais de fichier partiel orphelin
        raise
    return DepotFichier(
        chemin=f"documents/{destination.name}",
        hash_sha256=hasheur.hexdigest(),
        taille_octets=taille,
        mime=mime or "",
    )


def ecrire_octets(contenu: bytes, extension: str) -> DepotFichier:
    """Ecrit un artefact GENERE PAR LE SERVEUR (archive ZIP des pages d'un scan, PDF genere).

    Pas de validation MIME ici : le contenu est produit par le backend lui-meme (de confiance),
    et libmagic ne reconnait pas fiablement les petites archives ZIP. La validation stricte
    du MIME reel reste appliquee aux depots CLIENT (depot_streamant, lire_image_stream).
    """
    reglages = get_settings()
    if len(contenu) > reglages.max_upload_octets:
        raise _erreur_trop_volumineux(len(contenu))
    mime = magic.from_buffer(contenu[: 64 * 1024], mime=True)
    destination = _repertoires_documents() / f"{module_uuid.uuid4().hex}.{extension}"
    destination.write_bytes(contenu)
    return DepotFichier(
        chemin=f"documents/{destination.name}",
        hash_sha256=hashlib.sha256(contenu).hexdigest(),
        taille_octets=len(contenu),
        mime=mime,
    )


async def lire_image_stream(fichier) -> bytes:
    """Lit une image d'un scan par chunks : 413 si > max, 415 si MIME non image."""
    reglages = get_settings()
    hasheur = hashlib.sha256()
    taille = 0
    mime: str | None = None
    morceaux: list[bytes] = []
    while True:
        bloc = await fichier.read(TAILLE_CHUNK)
        if not bloc:
            break
        if mime is None:
            mime = magic.from_buffer(bloc[: 64 * 1024], mime=True)
        taille += len(bloc)
        if taille > reglages.max_upload_octets:
            raise _erreur_trop_volumineux(taille)
        hasheur.update(bloc)
        morceaux.append(bloc)
    if mime is None or not mime.startswith("image/"):
        raise _erreur_type_non_autorise(
            "Les fichiers envoyes pour un scan doivent etre des images.",
            {"mime_detecte": mime},
        )
    return b"".join(morceaux)
