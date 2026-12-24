"""Fixtures pytest — GED ENSPD (Jalons 1 + 2).

Strategie :
- Base de test PostgreSQL dediee (TEST_DB_URL ou localhost:5432/ged_enspd_test) ;
- Recreee a chaque session puis migree avec `alembic upgrade head`
  (schema 0001 + seed ENSPD 0002 + documents/OCR 0003), comme en production ;
- Tables transactionnelles vides entre chaque test (le referentiel ENSPD reste intact) ;
- Client httpx AsyncClient branche sur l'application ASGI reelle ;
- Fabrique de comptes verifies (register -> verify-email -> login) pour les tests RBAC.
"""
import asyncio
import logging
import os
import re
import urllib.parse
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

REPERTOIRE_BACKEND = Path(__file__).resolve().parents[1]

MOT_DE_PASSE_TESTS = "MotDePasse#2026"

# Base de test : TEST_DB_URL si fournie, sinon PostgreSQL sur localhost:5432
# (compose : `docker compose exec backend pytest` — base ged_enspd_test creee par la fixture)
URL_TEST = os.environ.get(
    "TEST_DB_URL", "postgresql+asyncpg://ged_enspd:ged_enspd@localhost:5432/ged_enspd_test"
)

# Variables imposees AVANT tout import de app.* (aucun secret reel ici)
os.environ["DB_URL"] = URL_TEST
os.environ.setdefault("JWT_SECRET", "secret-pytest-ged-enspd-tres-long-32-octets-minimum")
os.environ.setdefault("DEV_LOG_VERIFICATION_LINK", "true")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")
os.environ.setdefault("STORAGE_PATH", str(REPERTOIRE_BACKEND / "storage"))
os.environ.setdefault("OCR_ENGINE", "MOCK")
os.environ.setdefault("OCR_LANG", "fr")
os.environ.setdefault("OCR_WORKER_CONCURRENCY", "2")

# Tables vides entre les tests : comptes + documents + moderation + notifications
# + admin/alertes/annonces (Jalon 4).
# Les referentiels seedes par Alembic (departements, filieres, axes, promotions, modules,
# types_document, extension, regle_type_extension) restent INTACTS.
TABLES_TRANSACTIONNELLES = (
    "document, version_document, ocr_job, utilisateur, perimetre_moderateur, "
    "journal_activite, validation, notification, requete_moderateur, "
    "avertissement, annonce"
)

_MOTIF_JETON_VERIFICATION = re.compile(
    r"token=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)"
)


def _nom_base(url: str) -> str:
    return urllib.parse.urlparse(url).path.lstrip("/").split("?")[0]


def _url_admin(url: str) -> str:
    """Meme serveur, base d'administration 'postgres' (CREATE / DROP DATABASE)."""
    morceaux = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((morceaux.scheme, morceaux.netloc, "/postgres", morceaux.query, ""))


@pytest.fixture(scope="session", autouse=True)
def base_test_alembic():
    """Recree la base de test puis applique les migrations Alembic (schema + seeds ENSPD)."""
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
            text(f"TRUNCATE {TABLES_TRANSACTIONNELLES} RESTART IDENTITY CASCADE")
        )

    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client_http:
        yield client_http


@pytest.fixture
def creer_compte(client, caplog):
    """Fabrique de comptes verifies : register -> verify-email -> login.

    Retourne {"jeton", "entetes", "utilisateur", "refresh_token"} ; les champs
    supplementaires (id_promotion, id_departement...) passent en kwargs.
    """
    async def _creer(matricule: str, email: str, **champs: object) -> dict:
        with caplog.at_level(logging.WARNING, logger="ged_enspd.email"):
            corps = {
                "matricule": matricule,
                "email": email,
                "nom": "NDJANGO",
                "prenom": "Ulrich",
                "mot_de_passe": MOT_DE_PASSE_TESTS,
            }
            # B3 (revue 2026-12-24) : l'inscription ETUDIANT exige promotion + département ;
            # defaults de test (promotion N1 = id 1, département GIT = id 1) sauf override
            # explicite (y compris id_promotion=None pour simuler un compte legacy).
            import re as _re

            if _re.match(r"^\d{2}G", matricule):
                corps.setdefault("id_promotion", 1)
                corps.setdefault("id_departement", 1)
            corps.update(champs)
            reponse = await client.post("/api/auth/register", json=corps)
            assert reponse.status_code == 201, reponse.text
            jetons = _MOTIF_JETON_VERIFICATION.findall(
                "\n".join(enregistrement.getMessage() for enregistrement in caplog.records)
            )
        assert jetons, "Aucun lien de verification n'a ete logue (DEV_LOG_VERIFICATION_LINK=true)."
        caplog.clear()

        reponse = await client.post("/api/auth/verify-email", json={"token": jetons[-1]})
        assert reponse.status_code == 200, reponse.text

        # C4 (revue 2026-12-24) : un compte ENSEIGNANT vérifié reste EN_ATTENTE_VALIDATION
        # jusqu'à l'activation admin (POST /admin/utilisateurs/{id}/activer-enseignant).
        # La fabrique SIMULE cette validation en base (les tests d'activation dédiée
        # sont dans test_c4_inscription_enseignant.py).
        if jetons and re.match(r"^[A-Z][0-9]{6}$", matricule) or re.match(r"^1[0-9]{6}$", matricule):
            from sqlalchemy import update as _update

            from app.core.db import SessionLocale
            from app.models.utilisateur import StatutCompte as _Statut, Utilisateur as _Utilisateur

            async with SessionLocale() as session:
                await session.execute(
                    _update(_Utilisateur)
                    .where(_Utilisateur.matricule == matricule)
                    .values(statut_compte=_Statut.ACTIF)
                )
                await session.commit()

        reponse = await client.post(
            "/api/auth/login", json={"matricule": matricule, "mot_de_passe": MOT_DE_PASSE_TESTS}
        )
        assert reponse.status_code == 200, reponse.text
        retour = reponse.json()
        return {
            "jeton": retour["access_token"],
            "entetes": {"Authorization": f"Bearer {retour['access_token']}"},
            "utilisateur": retour["utilisateur"],
            "refresh_token": retour["refresh_token"],
        }

    return _creer


@pytest.fixture
def creer_staff(client):
    """Compte MODERATEUR ou ADMINISTRATEUR cree DIRECTEMENT en base (l'inscription
    publique est limitee aux roles ETUDIANT/ENSEIGNANT), + perimetres de moderation
    optionnels. Connexion via l'API reelle pour obtenir un jeton valide.

    creer_staff(matricule, email, role="MODERATEUR", perimetres=[{"type": "AXE", "id_cible": 3, "niveau": 3}])
    """
    from app.core import security
    from app.core.db import SessionLocale
    from app.models.moderation import PerimetreModerateur, TypePerimetre
    from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur

    async def _creer(
        matricule: str,
        email: str,
        *,
        role: str = "MODERATEUR",
        perimetres: list[dict] | None = None,
        **champs: object,
    ) -> dict:
        async with SessionLocale() as session:
            utilisateur = Utilisateur(
                matricule=matricule,
                email=email,
                email_verifie=True,
                nom="NDJANGO",
                prenom="Ulrich",
                mot_de_passe_hash=security.hasher_mot_de_passe(MOT_DE_PASSE_TESTS),
                role=RoleUtilisateur(role),
                statut_compte=StatutCompte.ACTIF,
                **champs,
            )
            session.add(utilisateur)
            await session.flush()
            for spec in perimetres or []:
                session.add(
                    PerimetreModerateur(
                        id_utilisateur=utilisateur.id,
                        type_perimetre=TypePerimetre(spec["type"]),
                        id_cible=spec["id_cible"],
                        niveau=spec.get("niveau"),
                        id_axe=spec.get("id_axe"),
                        date_fin_mandat=spec.get("date_fin_mandat"),
                        actif=True,
                    )
                )
            await session.commit()
            await session.refresh(utilisateur)

        reponse = await client.post(
            "/api/auth/login", json={"matricule": matricule, "mot_de_passe": MOT_DE_PASSE_TESTS}
        )
        assert reponse.status_code == 200, reponse.text
        jetons = reponse.json()
        return {
            "jeton": jetons["access_token"],
            "entetes": {"Authorization": f"Bearer {jetons['access_token']}"},
            "utilisateur": jetons["utilisateur"],
            "refresh_token": jetons["refresh_token"],
        }

    return _creer
