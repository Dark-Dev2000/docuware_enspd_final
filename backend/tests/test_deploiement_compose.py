"""Contrat de déploiement Docker compose — revue technique 2026-12-24 (B1, M7, M6).

Reproduit au niveau configuration les défauts constatés par l'agent de test sous
Docker réel (le sandbox de développement n'a pas Docker) :
  - B1 : base vide après `docker compose up` — AUCUN service ne lance
    `alembic upgrade head` avant l'API / le worker -> inscription en HTTP 500 ;
  - M7 : `docker compose exec backend pytest` cherche la base sur localhost
    (défaut du conftest) -> il faut TEST_DB_URL=@db:5432 dans l'environnement du
    service backend ; et avec .env.example le lien de vérification vise :5173
    (dev Vite) au lieu de :8080 (nginx compose) et DEV_LOG=true laisse Mailpit vide ;
  - M6 : STORAGE_PATH=backend/storage résout en /app/backend/backend/storage dans
    le conteneur (WORKDIR /app/backend) -> volume Docker vide, hors .gitignore.

Ces assertions lisent docker-compose.yml / .env.example à la racine du dépôt :
HORS du dépôt (ex. `docker compose exec backend pytest`) le fichier est absent et
le module saute proprement (pytest.skip) — le contrat reste exécutable localement.
"""
import os
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
COMPOSE = REPO / "docker-compose.yml"
ENV_EXEMPLE = REPO / ".env.example"

pytestmark = pytest.mark.skipif(
    not COMPOSE.exists() or not ENV_EXEMPLE.exists(),
    reason="docker-compose.yml/.env.example absents (exécution hors dépôt, ex. conteneur)",
)


def bloc_service(texte: str, nom: str) -> str:
    """Extrait le bloc d'un service (depuis '  <nom>:' jusqu'au prochain '  <nom>:' 2-espaces)."""
    match = re.search(rf"(?ms)^  {re.escape(nom)}:\n(.*?)(?=^  \w+:\n|^volumes:\n|^$)", texte)
    assert match, f"service '{nom}' introuvable dans docker-compose.yml"
    return match.group(1)


@pytest.fixture(scope="module")
def compose() -> str:
    return COMPOSE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def env_exemple() -> str:
    return ENV_EXEMPLE.read_text(encoding="utf-8")


# ----------------------------------------------------------------- B1 migrations
def test_b1_backend_lance_alembic_avant_uvicorn(compose: str) -> None:
    backend = bloc_service(compose, "backend")
    commande = re.search(r"command:\s*(.+)", backend)
    assert commande, "B1: le service backend n'a pas de command explicite (CMD Dockerfile = uvicorn seul, base jamais migree)"
    cmd = commande.group(1)
    assert "alembic upgrade head" in cmd, "B1: backend doit migrer la base avant de demarrer l'API"
    assert cmd.index("alembic upgrade head") < cmd.index("uvicorn"), "B1: alembic doit preceder uvicorn"


def test_b1_worker_attend_backend_sain_pas_de_course_migration(compose: str) -> None:
    worker = bloc_service(compose, "worker")
    assert re.search(r"backend:\s*\n\s*condition:\s*service_healthy", worker), (
        "B1: le worker doit dependre de backend healthy (migrations terminees) —"
        " deux `alembic upgrade head` concurrents font une course sur alembic_version"
    )


# ------------------------------------------------------- M7 pytest dans compose
def test_m7_test_db_url_pointe_vers_service_db(compose: str) -> None:
    backend = bloc_service(compose, "backend")
    match = re.search(r"TEST_DB_URL:\s*postgresql\+asyncpg://\S*?@db:5432/ged_enspd_test", backend)
    assert match, (
        "M7: le service backend doit exporter TEST_DB_URL=@db:5432/ged_enspd_test —"
        " sinon `docker compose exec backend pytest` tente localhost et echoue (47 erreurs)"
    )


# ------------------------------------------- M7b .env.example aligne sur compose
def test_m7b_env_example_dev_log_desactive_mailpit_recoit() -> None:
    texte = ENV_EXEMPLE.read_text(encoding="utf-8")
    valeur = re.search(r"^DEV_LOG_VERIFICATION_LINK=(\S+)", texte, re.M)
    assert valeur, "DEV_LOG_VERIFICATION_LINK manquant dans .env.example"
    assert valeur.group(1) == "false", (
        "M7b: avec compose, DEV_LOG doit etre false — true = le backend n'appelle jamais"
        " le SMTP et Mailpit ne recoit rien (etape 2 du parcours jury)"
    )


def test_m7b_lien_verification_vise_port_frontend_compose(compose: str, env_exemple: str) -> None:
    frontend = bloc_service(compose, "frontend")
    ports = re.findall(r'-\s*"(\d+):\d+"', frontend)
    assert ports, "port publié du frontend introuvable"
    port_public = ports[0]
    match = re.search(r"^EMAIL_VERIFY_BASE_URL=(\S+)", env_exemple, re.M)
    assert match, "EMAIL_VERIFY_BASE_URL manquant dans .env.example"
    assert f":{port_public}" in match.group(1), (
        f"M7b: le lien de vérification doit viser le port compose du frontend"
        f" (:{port_public}) — pas le :5173 du dev Vite"
    )


# --------------------------------------------------------------- M6 stockage
def test_m6_storage_path_sans_double_backend(env_exemple: str) -> None:
    match = re.search(r"^STORAGE_PATH=(\S+)", env_exemple, re.M)
    assert match, "STORAGE_PATH manquant dans .env.example"
    valeur = match.group(1)
    assert not re.match(r"^backend/", valeur), (
        f"M6: STORAGE_PATH={valeur} résout en /app/backend/backend/... dans le conteneur"
        f" (WORKDIR /app/backend) — volume Docker vide"
    )
    gitignore = (REPO / ".gitignore").read_text(encoding="utf-8")
    assert "backend/storage" in gitignore, "M6: le dossier de stockage doit être ignoré par git"


def test_m6_storage_partage_backend_worker(compose: str) -> None:
    backend, worker = bloc_service(compose, "backend"), bloc_service(compose, "worker")
    montage = re.compile(r"backend_storage:/app/backend/storage")
    assert montage.search(backend) and montage.search(worker), (
        "M6: le même volume nommé doit être monté au même chemin pour backend et worker"
    )
