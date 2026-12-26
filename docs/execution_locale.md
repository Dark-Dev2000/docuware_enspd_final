# Exécution locale SANS Docker (reforme 2026-12-26)

Ce guide remplace Docker comme chemin principal de développement. `docker-compose.yml`
reste disponible (démo téléphone HTTPS / nginx), mais tout fonctionne désormais en local :
**PostgreSQL + uvicorn + worker OCR + Vite**, et les **e-mails de vérification partent
réellement depuis votre machine** (ou s'affichent en console).

## 1. Prérequis

| Outil | Version | Vérification |
|---|---|---|
| Python | 3.11+ | `python3 --version` |
| PostgreSQL | 16+ | `pg_isready` ou connexion :5432 |
| Node.js + npm | 18+ | `node --version` |
| Git | — | `git --version` |

## 2. Base de données locale (une seule fois)

```bash
sudo -u postgres psql -c "CREATE USER ged_enspd WITH PASSWORD 'ged_enspd';"
sudo -u postgres psql -c "CREATE DATABASE ged_enspd OWNER ged_enspd;"
```

## 3. Configuration `.env`

```bash
cp .env.example .env    # puis adaptez JWT_SECRET (+ SMTP si envoi réel voulu)
```

Par défaut `.env.example` est **local-first** : `DB_URL` vise `localhost:5432`,
`DEV_LOG_VERIFICATION_LINK=true`, liens e-mail vers Vite `:5173`.

## 4. Lancement

```bash
./lancer_local.sh
```

Le script (idempotent) : vérifie Python/dépendances, vérifie PostgreSQL, applique les
migrations Alembic, démarre uvicorn `:8000`, le worker OCR, puis Vite `:5173`.
Journaux dans `logs/` (gitignoré). Application : **http://localhost:5173**.

Arrêt : `Ctrl-C` pour Vite si lancé au premier plan, sinon
`pkill -f "uvicorn app.main:app" ; pkill -f app.tasks.ocr_worker ; pkill -f "vite"`.

## 5. E-mails de vérification en local — 3 modes

### Mode 1 — console (défaut, zéro serveur de messagerie)
`DEV_LOG_VERIFICATION_LINK=true` : le backend n'appelle pas le SMTP et **affiche le lien
complet** (ex. `http://localhost:5173/verification?token=...`) dans la sortie d'uvicorn
(`logs/uvicorn.log`). Inscription → vérification → compte actif, 100 % local.

### Mode 2 — envoi RÉEL (Gmail, Outlook, SMTP institutionnel)
Dans `.env` : `DEV_LOG_VERIFICATION_LINK=false` puis :

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_SSL=true                      # TLS direct (Gmail/Outlook) ; STARTTLS pour :587
SMTP_USER=vous@gmail.com
SMTP_PASSWORD=motdepasseapplication16caracteres
SMTP_FROM=vous@gmail.com
```

Gmail exige un « mot de passe d'application » (validation en 2 étapes activée) :
myaccount.google.com/apppasswords. Les e-mails de vérification ET de réinitialisation
partent alors réellement vers la boîte du destinataire.

### Mode 3 — Mailpit local (inspecter les e-mails)
Lancez Mailpit hors Docker (binaire Go) puis : `SMTP_HOST=localhost`, `SMTP_PORT=1025`,
`DEV_LOG_VERIFICATION_LINK=false`. Interface web : http://localhost:8025.

**Filet de sécurité** : si l'envoi SMTP échoue (réseau, refus d'authentification...),
le lien complet est **de toute façon logué en secours** dans stdout — l'inscription n'est
jamais bloquée et la vérification reste possible localement.

## 6. Tests

```bash
cd backend && ../.venv/bin/python -m pytest          # ou pytest (venv activé) ; base ged_enspd_test
cd frontend && npm test                              # vitest
cd frontend && npm run build                         # build de production
```

Les tests utilisent `TEST_DB_URL` (défaut `localhost:5432/ged_enspd_test`, base créée et
re-migrée automatiquement à chaque session pytest).

## 7. Ce qui reste spécifique à docker-compose

- Démo depuis un **téléphone** en HTTPS (`nginx/certs` mkcert, ports 8080/8443).
- OCR **réel** PADDLE épinglé dans l'image worker (`INSTALL_OCR=true`).
- Mailpit déjà fourni (service `mailpit`).

En compose, le backend écrase explicitement `SMTP_SSL=false` / `SMTP_STARTTLS=false`
pour qu'un `.env` orienté Gmail ne casse pas l'envoi vers Mailpit.
