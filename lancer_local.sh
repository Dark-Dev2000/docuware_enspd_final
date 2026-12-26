#!/usr/bin/env bash
# GED ENSPD — lancement LOCAL complet SANS Docker (reforme 2026-12-26).
#
#   ./lancer_local.sh
#
# Démarre dans l'ordre : PostgreSQL (doit être installé localement) -> migrations
# Alembic -> API uvicorn :8000 -> worker OCR -> frontend Vite :5173.
# Les e-mails de vérification fonctionnent en local :
#   - par défaut (DEV_LOG_VERIFICATION_LINK=true) le lien est affiché dans stdout d'uvicorn ;
#   - ou envoi RÉEL via SMTP_* dans .env (Gmail : SMTP_SSL=true, port 465) — voir
#     docs/execution_locale.md.
set -u
cd "$(dirname "$0")"
RACINE="$(pwd)"
LOGS="$RACINE/logs"
mkdir -p "$LOGS"

log() { echo "[local] $*"; }

# 1) Python : venv du projet (.venv) sinon python3 système
if [ -x "$RACINE/.venv/bin/python" ]; then
  PY="$RACINE/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
else
  log "ECHEC : python3 introuvable — installez Python 3.11+ puis créez un venv :"
  log "  cd backend && python3 -m venv ../.venv && ../.venv/bin/pip install -e ."
  exit 1
fi

# 2) dépendances backend
if ! "$PY" -c "import fastapi, uvicorn, asyncpg, sqlalchemy, alembic, pydantic_settings, jwt, pwdlib" 2>/dev/null; then
  log "dépendances manquantes — installation (pip install -e backend/)..."
  "$PY" -m pip install -e "$RACINE/backend" >/dev/null || { log "ECHEC pip install -e backend"; exit 1; }
fi

# 3) .env racine
if [ ! -f "$RACINE/.env" ]; then
  log ".env absent — copie de .env.example (à adapter : JWT_SECRET, SMTP...)"
  cp "$RACINE/.env.example" "$RACINE/.env"
fi

# 4) PostgreSQL local :5432 (doit être installé et démarré sur la machine)
if ! (exec 3<>/dev/tcp/127.0.0.1/5432) 2>/dev/null; then
  log "ECHEC : PostgreSQL ne répond pas sur 127.0.0.1:5432."
  log "Installez/démarrez PostgreSQL 16 puis créez la base :"
  log "  sudo -u postgres psql -c \"CREATE USER ged_enspd WITH PASSWORD 'ged_enspd';\""
  log "  sudo -u postgres psql -c \"CREATE DATABASE ged_enspd OWNER ged_enspd;\""
  exit 1
fi
log "PostgreSQL :5432 joignable"

# 5) migrations (idempotent)
(cd "$RACINE/backend" && "$PY" -m alembic upgrade head) && log "alembic OK" \
  || { log "ECHEC alembic"; exit 1; }

# 6) API uvicorn :8000
if curl -s -o /dev/null http://127.0.0.1:8000/docs; then
  log "API déjà en écoute :8000"
else
  log "démarrage uvicorn :8000 (les liens de vérification s'affichent dans logs/uvicorn.log)"
  (cd "$RACINE/backend" && nohup "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
    >"$LOGS/uvicorn.log" 2>&1 < /dev/null &)
  for _ in $(seq 1 30); do
    curl -s -o /dev/null http://127.0.0.1:8000/docs && break
    sleep 1
  done
fi
curl -s -o /dev/null http://127.0.0.1:8000/docs && log "API :8000 OK" \
  || { log "ECHEC API"; tail -12 "$LOGS/uvicorn.log"; exit 1; }

# 7) worker OCR (un seul exemplaire)
if pgrep -f "app.tasks.ocr_worker" >/dev/null 2>&1; then
  log "worker OCR déjà lancé"
else
  log "démarrage worker OCR"
  (cd "$RACINE/backend" && nohup "$PY" -m app.tasks.ocr_worker \
    >"$LOGS/worker.log" 2>&1 < /dev/null &)
  sleep 1
fi

# 8) frontend Vite :5173
if command -v npm >/dev/null 2>&1; then
  if curl -s -o /dev/null http://localhost:5173; then
    log "Vite déjà en écoute :5173"
  else
    [ -d "$RACINE/frontend/node_modules" ] || { log "npm install (frontend)..."; (cd "$RACINE/frontend" && npm install >/dev/null); }
    log "démarrage Vite :5173"
    (cd "$RACINE/frontend" && nohup npm run dev >"$LOGS/vite.log" 2>&1 < /dev/null &)
    for _ in $(seq 1 30); do
      curl -s -o /dev/null http://localhost:5173 && break
      sleep 1
    done
  fi
  curl -s -o /dev/null http://localhost:5173 && log "Vite :5173 OK" \
    || { log "ECHEC Vite"; tail -12 "$LOGS/vite.log"; exit 1; }
else
  log "AVERTISSEMENT : npm introuvable — frontend non lancé (cd frontend && npm run dev)"
fi

log "PILE LOCALE COMPLÈTE — PG:5432 API:8000 worker Vite:5173"
log "Application : http://localhost:5173 — liens de vérification : logs/uvicorn.log"
