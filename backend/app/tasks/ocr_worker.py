"""Worker OCR asynchrone (Jalon 2) — lancement : `python -m app.tasks.ocr_worker`
ou console script `ocr-worker` (pyproject [project.scripts]).

Boucle :
1. reclame les jobs OCR EN_COURS avec SELECT ... FOR UPDATE SKIP LOCKED
   (plusieurs workers peuvent tourner sans jamais traiter deux fois le meme job) ;
2. execute le moteur OCR (MOCK | PADDLE) dans un pool limite par OCR_WORKER_CONCURRENCY
   (PaddleOCR dans un thread — jamais dans la boucle evenementielle ni en requete HTTP) ;
3. met a jour la progression du job au fil du traitement ;
4. ecrit le PDF recherchable dans le stockage PARTAGE (meme volume que backend),
   remplace le fichier de la version (archive zip des pages -> PDF), stocke texte_ocr ;
5. met a jour search_vector = to_tsvector('french', titre || description || texte_ocr)
   (index GIN, recherche plein texte francaise) ;
6. conclut : document + version -> VALIDE (ENSEIGNANT / MODERATEUR / ADMINISTRATEUR)
   ou EN_ATTENTE (ETUDIANT) ; job -> TERMINE.
Erreur du moteur -> job ECHEC + message_erreur ; le RESTE de l'API n'est jamais impacte.
"""
import asyncio
import logging
import re
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sqlalchemy as sa

from app.core.config import get_settings
from app.core.db import SessionLocale
from app.models.document import Document, OcrJob, StatutDocument, StatutOcrJob, VersionDocument
from app.models.utilisateur import RoleUtilisateur, Utilisateur
from app.services import ocr_service, storage
from app.services.recherche import texte_index

logger = logging.getLogger("ged_enspd.ocr_worker")

INTERVALLE_SECONDES = 1.5  # frequence de sondage des nouveaux jobs

ROLES_PUBLICATION_DIRECTE = {
    RoleUtilisateur.ENSEIGNANT,
    RoleUtilisateur.MODERATEUR,
    RoleUtilisateur.ADMINISTRATEUR,
}

# statut du job OCR (EN_COURS) -> statut expose par GET /ocr/status/{document_id}
_STATUT_JOB_VERS_API = {
    StatutOcrJob.EN_COURS: "TRAITEMENT_OCR",
    StatutOcrJob.TERMINE: "PRET",
    StatutOcrJob.ECHEC: "ECHEC",
}


def statut_job_vers_api(statut_job: StatutOcrJob) -> str:
    return _STATUT_JOB_VERS_API[statut_job]


def nom_original_pdf(titre: str) -> str:
    """Nom original affichable pour un PDF genere (slug du titre)."""
    slug = re.sub(r"[^\w\- ]", "", titre or "", flags=re.UNICODE).strip().replace(" ", "_")
    return f"{slug or 'document'}.pdf"


async def _signaler_progression(id_job: int, pourcentage: int) -> None:
    async with SessionLocale() as session:
        await session.execute(
            sa.update(OcrJob).where(OcrJob.id == id_job).values(progression=pourcentage)
        )
        await session.commit()


def _lire_images(chemin_archive: Path) -> list[bytes]:
    """Extrait les pages images de l'archive zip deposee par POST /api/ocr/scan."""
    with zipfile.ZipFile(chemin_archive) as archive:
        return [archive.read(nom) for nom in archive.namelist() if not nom.endswith("/")]


async def traiter_job(id_job: int) -> None:
    """Traite UN job OCR : moteur -> PDF recherchable -> texte_ocr -> search_vector -> conclusion."""
    id_document: int | None = None
    id_version: int | None = None
    try:
        async with SessionLocale() as session:
            job = await session.get(OcrJob, id_job)
            if job is None or job.statut != StatutOcrJob.EN_COURS:
                return  # deja traite par un autre worker
            version = await session.get(VersionDocument, job.id_version)
            document = await session.get(Document, job.id_document)
            id_document = document.id
            id_version = version.id
            auteur = await session.get(Utilisateur, document.id_auteur)
            titre_document = document.titre
            description_document = document.description
            chemin_archive = storage.chemin_absolu(version.chemin_fichier)

        images = _lire_images(chemin_archive)

        async def progression(pourcentage: int) -> None:
            await _signaler_progression(id_job, pourcentage)

        resultat = await ocr_service.executer_ocr(images, callback_progression=progression)

        # Le PDF recherchable REMPLACE l'archive zip des pages comme fichier de la v1.
        depot_pdf = storage.ecrire_octets(resultat.pdf_bytes, "pdf")
        statut_final = (
            StatutDocument.VALIDE
            if auteur.role in ROLES_PUBLICATION_DIRECTE
            else StatutDocument.EN_ATTENTE
        )
        texte_recherche = " ".join(
            morceau for morceau in (titre_document, description_document, resultat.texte) if morceau
        )

        async with SessionLocale() as session:
            await session.execute(
                sa.update(VersionDocument)
                .where(VersionDocument.id == version.id)
                .values(
                    chemin_fichier=depot_pdf.chemin,
                    hash_sha256=depot_pdf.hash_sha256,
                    taille_octets=depot_pdf.taille_octets,
                    texte_ocr=resultat.texte,
                    nom_original=nom_original_pdf(titre_document),
                    statut=statut_final,
                )
            )
            await session.execute(
                sa.update(Document)
                .where(Document.id == document.id)
                .values(
                    statut=statut_final,
                    # recherche plein texte francaise (contrat section 5, index GIN)
                    search_vector=sa.func.to_tsvector("french", texte_recherche),
                )
            )
            await session.execute(
                sa.update(OcrJob)
                .where(OcrJob.id == id_job)
                .values(
                    statut=StatutOcrJob.TERMINE,
                    progression=100,
                    date_fin=sa.func.now(),
                    message_erreur=None,
                )
            )
            await session.commit()
        logger.info(
            "Job OCR %s TERMINE (document %s, %s octets, %s caracteres)", id_job, document.id,
            depot_pdf.taille_octets, len(resultat.texte),
        )
    except Exception as exc:  # noqa: BLE001 — aucun job ne doit faire tomber le worker
        logger.exception("Job OCR %s en ECHEC", id_job)
        message = (str(exc) or exc.__class__.__name__)[:1000]
        try:
            async with SessionLocale() as session:
                await session.execute(
                    sa.update(OcrJob)
                    .where(OcrJob.id == id_job)
                    .values(statut=StatutOcrJob.ECHEC, message_erreur=message, date_fin=sa.func.now())
                )
                # B2 (revue 2026-12-24) : le document ne reste JAMAIS bloqué en
                # TRAITEMENT_OCR sans relance — il repart EN_ATTENTE (modérable, et
                # l'auteur peut re-scanner). La version suit son document.
                if id_document is not None:
                    await session.execute(
                        sa.update(Document)
                        .where(
                            sa.and_(
                                Document.id == id_document,
                                Document.statut == StatutDocument.TRAITEMENT_OCR,
                            )
                        )
                        .values(statut=StatutDocument.EN_ATTENTE)
                    )
                if id_version is not None:
                    await session.execute(
                        sa.update(VersionDocument)
                        .where(
                            sa.and_(
                                VersionDocument.id == id_version,
                                VersionDocument.statut == StatutDocument.TRAITEMENT_OCR,
                            )
                        )
                        .values(statut=StatutDocument.EN_ATTENTE)
                    )
                await session.commit()
        except Exception:  # pragma: no cover
            logger.exception("Impossible d'enregistrer l'echec du job OCR %s", id_job)


async def traiter_jobs_disponibles() -> int:
    """Une iteration de worker : reclame puis traite les jobs EN_COURS.

    Le reclame utilise FOR UPDATE SKIP LOCKED : plusieurs processus workers peuvent
    tourner en parallele sans jamais prendre deux fois le meme job.
    Retourne le nombre de jobs traites (0 s'il n'y en avait aucun).
    """
    reglages = get_settings()
    concurrence = max(1, int(reglages.ocr_worker_concurrency))
    # Mineur (revue 2026-12-24) : le claim EXCLU les jobs deja réclamés (date_debut
    # posé) — SKIP LOCKED ne couvre que l'instant du claim, deux workers successifs
    # reprenaient autrement le MÊME job (double traitement, un seul livré).
    # Un job réclamé depuis > 10 min est considéré abandonné (worker mort) et repris.
    limite_reprise = datetime.now(timezone.utc) - timedelta(minutes=10)
    async with SessionLocale() as session:
        sous_requete = (
            sa.select(OcrJob.id)
            .where(
                OcrJob.statut == StatutOcrJob.EN_COURS,
                sa.or_(
                    OcrJob.date_debut.is_(None),
                    OcrJob.date_debut < limite_reprise,
                ),
            )
            .order_by(OcrJob.id)
            .limit(concurrence)
            .with_for_update(skip_locked=True)
        )
        reclames = (
            await session.execute(
                sa.update(OcrJob)
                .where(OcrJob.id.in_(sous_requete))
                .values(date_debut=sa.func.now())
                .returning(OcrJob.id)
            )
        ).scalars().all()
        await session.commit()
    if not reclames:
        return 0
    limiteur = asyncio.Semaphore(concurrence)

    async def _avec_limite(id_job: int) -> None:
        async with limiteur:
            await traiter_job(id_job)

    await asyncio.gather(*(_avec_limite(id_job) for id_job in reclames))
    return len(reclames)


async def boucle_worker() -> None:
    reglages = get_settings()
    logger.info(
        "Worker OCR demarre (moteur=%s, langue=%s, concurrence=%s)",
        reglages.ocr_engine,
        reglages.ocr_lang,
        reglages.ocr_worker_concurrency,
    )
    while True:
        try:
            traites = await traiter_jobs_disponibles()
            if traites:
                logger.info("%s job(s) OCR traites", traites)
        except Exception:  # noqa: BLE001 — la boucle ne meurt jamais
            logger.exception("Erreur ignoree par la boucle du worker OCR (tour suivant)")
        await asyncio.sleep(INTERVALLE_SECONDES)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"
    )
    asyncio.run(boucle_worker())


if __name__ == "__main__":
    main()
