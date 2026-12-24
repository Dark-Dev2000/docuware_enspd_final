"""Configuration centrale du backend (Pydantic Settings — contrat section 3)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# .env a la racine du depot (config.py -> core -> app -> backend -> racine)
_FICHIER_ENV_RACINE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_FICHIER_ENV_RACINE) if _FICHIER_ENV_RACINE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- Base de donnees (PostgreSQL 16+) ----
    db_url: str = "postgresql+asyncpg://ged_enspd:ged_enspd@db:5432/ged_enspd"

    # ---- Securite / JWT ----
    # Requis : fourni via .env / variables d'environnement (aucun secret en dur dans le code).
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # ---- SMTP (verification e-mail institutionnel) ----
    smtp_host: str = "localhost"  # dev : Mailpit du docker-compose
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    smtp_from: str = "no-reply@enspd-udo.cm"
    email_verify_base_url: str = "http://localhost:5173/verification"
    # M5c (revue 2026-12-24) : page front du mot de passe oublié (jeton en query ?token=)
    email_reset_base_url: str = "http://localhost:5173/reinitialisation"

    # ---- C4 (revue 2026-12-24, arbitre « les deux ») ----
    # Domaines e-mail INSTITUTIONNELS autorisés pour l'inscription du profil ENSEIGNANT
    # (séparés par virgules ; vide = contrôle désactivé). Les ETUDIANTS ne sont pas
    # filtrés (adresses perso tolérées au Jalon 1, contrôlées par la vérification e-mail).
    domaines_institutionnels: str = "enspd-udo.cm,udo.cm"

    # ---- Comportement dev ----
    # true  : le backend N'appelle PAS le SMTP et logue le lien de verification complet dans stdout
    # false : envoi reel via SMTP_*
    dev_log_verification_link: bool = True

    # ---- Stockage des fichiers ----
    storage_path: str = "backend/storage"
    max_upload_octets: int = 20 * 1024 * 1024  # 20 Mo (contrat section 4.3)

    # ---- OCR (worker asynchrone, Jalon 2) ----
    # MOCK : moteur de simulation (dev/tests, ~2 s, texte + PDF factices) ;
    # PADDLE : moteur reel, extras OPTIONNELS -> pip install -e ".[ocr]" (jamais en base deps).
    ocr_engine: str = "MOCK"
    ocr_lang: str = "fr"
    ocr_worker_concurrency: int = 2

    # ---- CORS ----
    cors_origins: str = "http://localhost:5173"  # origines separees par des virgules

    @property
    def origines_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def liste_domaines_institutionnels(self) -> list[str]:
        """C4 : domaines e-mail institutionnels autorisés pour l'inscription ENSEIGNANT."""
        return [d.strip().lower() for d in self.domaines_institutionnels.split(",") if d.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
