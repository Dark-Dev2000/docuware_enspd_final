"""Fixtures pytest Jalon 1 — GED ENSPD.

Strategie :
- Base de test PostgreSQL dediee (TEST_DB_URL ou localhost:5432/ged_enspd_test) ;
- Recreee a chaque session puis migree avec `alembic upgrade head` (schema 0001 + seed ENSPD 0002),
  comme en production ;
- Tables transactionnelles vides entre chaque test (le referentiel ENSPD reste intact) ;
- Client httpx AsyncClient branche sur l'application ASGI reelle.
"""
import asyncio
import os
import urllib.parse
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

REPERTOIRE_BACKEND = Path(__file__).resolve().parents[1]

# Base de test : TEST_DB_URL si fournie, sinon PostgreSQL sur localhost:5432
# (compose : `docker compose exec backend pytest` — base ged_enspd_test creee par la fixture)
URL_TEST = os.environ.get(
    "TEST_DB_URL", "postgresql+asyncpg://ged_enspd:ged_enspd@localhost:5432/ged_enspd_test"
)

# Variables imposees AVANT tout import de app.* (aucun secret reel ici)
os.environ["DB_URL"] = URL_TEST
os.environ.setdefault("JWT_SECRET", "secret-pytest-jalon1-ged-enspd-tres-long-32-octets-minimum")
os.environ.setdefault("DEV_LOG_VERIFICATION_LINK", "true")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")


def _nom_base(url: str) -> str:
    return urllib.parse.urlparse(url).path.lstrip("/").split("?")[0]


def _url_admin(url: str) -> str:
    """Meme serveur, base d'administration 'postgres' (CREATE / DROP DATABASE)."""
    morceaux = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((morceaux.scheme, morceaux.netloc, "/postgres", morceaux.query, ""))


@pytest.fixture(scope="session", autouse=True)
def base_test_alembic():
    """Recree la base de test puis applique les migrations Alembic (schema + seed ENSPD)."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    nom = _nom_base(URL_TEST)

    async def recreer() -> None:
        moteur = create_async_engine(_url_admin(URL_TEST), isolation_level="AUTOCOMMIT")
        async with moteur.connect() as connexion:
            existe = (
                await connexion.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = :nom"), {"nom": nom}
                )
            ).scalar()
            if existe:
                await connexion.execute(text(f'DROP DATABASE "{nom}" WITH (FORCE)'))
            await connexion.execute(text(f'CREATE DATABASE "{nom}"'))
        await moteur.dispose()

    asyncio.run(recreer())

    configuration = Config(str(REPERTOIRE_BACKEND / "alembic.ini"))
    configuration.set_main_option("script_location", str(REPERTOIRE_BACKEND / "alembic"))
    command.upgrade(configuration, "head")
    yield


@pytest.fixture
async def client():
    """Client httpx AsyncClient sur l'application ASGI reelle, base videe entre les tests."""
    from sqlalchemy import text

    from app.core.db import engine

    async with engine.begin() as connexion:
        await connexion.execute(
            text("TRUNCATE utilisateur, perimetre_moderateur, journal_activite RESTART IDENTITY CASCADE")
        )

    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client_http:
        yield client_http
