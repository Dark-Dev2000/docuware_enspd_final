"""B2 + mineur #1 — robustesse OCR — revue 2026-12-24.

Reproduit les défauts de l'agent de test :
  - B2 [LOCAL] : paddleocr 3.x lève ValueError sur `show_log` (le repli n'attrape que
    TypeError) -> moteur PADDLE inutilisable même installé ; résultat 3.x = dict
    (`rec_texts`), pas [boîte, (texte, score)] ; et si le job échoue, le document
    reste TRAITEMENT_OCR sans relance ;
  - mineur : plusieurs workers peuvent traiter le MÊME job (le claim pose date_debut
    sans transition d'état — SKIP LOCKED ne couvre que l'instant du claim).

Les moteurs PaddleOCR réels (2.x/3.x) sont simulés par un module factice injecté
dans sys.modules : paddlepaddle + modèles ne sont pas installables dans le sandbox
de développement — le comportement D'INTERFACE est testé, pas la reconnaissance
réelle (prévue sur une image au texte connu hors sandbox, voir tableau final).
"""
import asyncio
import sys
import types

import pytest
import sqlalchemy as sa
from sqlalchemy import text

from app.core.db import SessionLocale
from app.models.document import Document, OcrJob, StatutDocument, StatutOcrJob, VersionDocument
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur
from app.services import ocr_service
from app.tasks import ocr_worker


# ------------------------------------------------------------------ fabrications
def _fake_module_3x(classe):
    module = types.ModuleType("paddleocr")
    module.PaddleOCR = classe
    return module


async def _creer_job_en_cours(matricule: str = "24G90601"):
    """Compte + document TRAITEMENT_OCR + version + job EN_COURS (insertion directe).
    Matricule unique par appel : ces tests n'utilisent pas la fixture `client`
    (donc aucune purge entre eux)."""
    async with SessionLocale() as session:
        utilisateur = Utilisateur(
            matricule=matricule,
            email=f"{matricule.lower()}@enspd-udo.cm",
            email_verifie=True,
            nom="OCR",
            prenom="Audit",
            mot_de_passe_hash="x",
            role=RoleUtilisateur.ETUDIANT,
            statut_compte=StatutCompte.ACTIF,
            id_promotion=1,
            id_departement=1,
        )
        session.add(utilisateur)
        await session.flush()
        document = Document(
            titre="Scan OCR audit B2",
            statut=StatutDocument.TRAITEMENT_OCR,
            visibilite="PUBLIC",
            origine="IMPORT",
            badge_source="ETUDIANT",
            annee_academique="2025-2026",
            id_type=1,
            id_promotion=1,
            id_module=1,
            id_auteur=utilisateur.id,
        )
        session.add(document)
        await session.flush()
        version = VersionDocument(
            id_document=document.id,
            numero_version=1,
            chemin_fichier="storage/scan.zip",
            hash_sha256="a" * 64,
            taille_octets=10,
            statut=StatutDocument.TRAITEMENT_OCR,
            id_auteur=utilisateur.id,
        )
        session.add(version)
        await session.flush()
        job = OcrJob(id_document=document.id, id_version=version.id)
        session.add(job)
        await session.commit()
        return job.id, document.id


# ------------------------------------------------------------------ B2 : moteur 3.x
def test_b2_moteur_paddle_3x_dict_sans_show_log(monkeypatch):
    """PaddleOCR 3.x : PAS de show_log (ValueError sinon), PAS de cls=, résultat dict."""

    appels_init: list[dict] = []

    class Paddle3x:
        def __init__(self, **kwargs):
            appels_init.append(kwargs)
            if "show_log" in kwargs:
                raise ValueError("Unknown argument: show_log")
            if "cls" in kwargs:
                raise ValueError("Unknown argument: cls")

        def ocr(self, chemin, **kwargs):
            assert "cls" not in kwargs, "3.x refuse cls="
            return {"rec_texts": ["Réseaux informatiques", "Protocole TCP/IP"]}

    monkeypatch.setattr(ocr_service, "_MOTEUR_CACHE", None)
    monkeypatch.setitem(sys.modules, "paddleocr", _fake_module_3x(Paddle3x))
    resultat = ocr_service._moteur_paddle([b"image-factice"])
    assert "Réseaux informatiques" in resultat.texte
    assert "Protocole TCP/IP" in resultat.texte
    assert appels_init and all("show_log" not in k for k in appels_init), (
        "B2: le moteur ne doit JAMAIS passer show_log (ValueError en 3.x)"
    )


def test_b2_moteur_paddle_2x_format_liste_toujours_supporte(monkeypatch):
    """Non-régression : le format 2.x [[boîte, (texte, score)]] reste parsé."""

    class Paddle2x:
        def __init__(self, **kwargs):
            pass  # 2.x accepte show_log/cls

        def ocr(self, chemin, cls=True):
            return [[[{"points": []}, ("Texte legacy deux-x", 0.98)]]]

    monkeypatch.setattr(ocr_service, "_MOTEUR_CACHE", None)
    monkeypatch.setitem(sys.modules, "paddleocr", _fake_module_3x(Paddle2x))
    resultat = ocr_service._moteur_paddle([b"image-factice"])
    assert "Texte legacy deux-x" in resultat.texte


def test_b2_moteur_paddle_absent_message_clair(monkeypatch):
    """Sans les extras, ErreurMoteurOcr explicite (jamais de traceback brut au client)."""

    class Bloqueur:
        def __getattr__(self, nom):
            raise ModuleNotFoundError("No module named 'paddleocr'")

    monkeypatch.setattr(ocr_service, "_MOTEUR_CACHE", None)
    monkeypatch.setitem(sys.modules, "paddleocr", None)  # import -> ImportError
    with pytest.raises(ocr_service.ErreurMoteurOcr) as excinfo:
        ocr_service._moteur_paddle([b"image-factice"])
    assert "extras" in str(excinfo.value) or "installez" in str(excinfo.value)


# ------------------------------------------------------------------ B2 : document non bloqué
async def test_b2_job_echec_document_en_attente_pas_bloque():
    """Un job OCR en échec ramène le document à EN_ATTENTE (reviewable) — il ne
    reste pas TRAITEMENT_OCR sans relance."""
    id_job, id_document = await _creer_job_en_cours("24G90602")

    async def _moteur_en_panne(images, *, callback_progression=None):
        raise ocr_service.ErreurMoteurOcr("moteur indisponible (test)")

    monkey = pytest.MonkeyPatch()
    monkey.setattr(ocr_service, "executer_ocr", _moteur_en_panne)
    try:
        await ocr_worker.traiter_job(id_job)
    finally:
        monkey.undo()

    async with SessionLocale() as session:
        statut_job = await session.scalar(
            sa.select(OcrJob.statut).where(OcrJob.id == id_job)
        )
        statut_document = await session.scalar(
            sa.select(Document.statut).where(Document.id == id_document)
        )
    assert statut_job == StatutOcrJob.ECHEC
    assert statut_document != StatutDocument.TRAITEMENT_OCR, (
        "B2: un document dont l'OCR a échoué ne doit pas rester TRAITEMENT_OCR sans relance"
    )


# ------------------------------------------------------------------ mineur : claim unique
async def test_mineur_claim_worker_double_traitement():
    """Deux tours de worker successifs ne doivent JAMAIS réclamer le même job EN_COURS
    (le claim pose date_debut : seul un job JAMAIS réclamé — ou périmé — est repris)."""
    id_job, _ = await _creer_job_en_cours("24G90603")

    async def _traitement_nul(id_job: int) -> None:
        return None  # le job reste EN_COURS (simule un traitement en cours)

    monkey = pytest.MonkeyPatch()
    monkey.setattr(ocr_worker, "traiter_job", _traitement_nul)
    try:
        premier = await ocr_worker.traiter_jobs_disponibles()
        second = await ocr_worker.traiter_jobs_disponibles()
    finally:
        monkey.undo()
    assert premier == 1
    assert second == 0, (
        "mineur: le deuxième worker ne doit pas réclamer un job déjà réclamé (double traitement)"
    )
