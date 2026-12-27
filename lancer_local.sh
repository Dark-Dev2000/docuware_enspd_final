#!/usr/bin/env bash
# GED ENSPD — lancement LOCAL complet SANS Docker (reforme 2026-12-26, Windows 2026-12-28).
#
#   ./lancer_local.sh        (Linux / macOS)
#   bash lancer_local.sh     (Windows : Git Bash — inclus dans Git for Windows)
#
# Sous Windows SANS Git Bash : double-cliquez lancer_local.bat (même démarrage,
# fenêtres dédiées + navigateur). Détails : docs/execution_locale.md.
#
# Démarre dans l'ordre : PostgreSQL (doit être installé localement) -> migrations
# Alembic -> API uvicorn :8000 -> worker OCR -> frontend Vite :5173.
# Les e-mails de vérification fonctionnent en local :
#   - par défaut (DEV_LOG_VERIFICATION_LINK=true) le lien est affiché dans stdout d'uvicorn ;
#   - ou envoi RÉEL via SMTP_* dans .env (Gmail : SMTP_SSL=true, port 465) — voir
#     docs/execution_locale.md.
set -u
cd "$(dirname "$0")" || exit 1
RACINE="$(pwd)"
LOGS="$RACINE/logs"
mkdir -p "$LOGS"

log() { echo "[local] $*"; }

# 0) plateforme : Linux/macOS ou Windows (Git Bash / MSYS / Cygwin)
case "${OSTYPE:-}" in
  msys*|cygwin*) IS_WINDOWS=1 ;;
  *) case "$(uname -s)" in
       MINGW*|MSYS*|CYGWIN*) IS_WINDOWS=1 ;;
       *) IS_WINDOWS=0 ;;
     esac ;;
esac

# détachement complet des services en arrière-plan : setsid quand disponible
# (Linux/macOS), sinon nohup seul (Git Bash Windows — pas de setsid sous MSYS).
# Sans setsid, un appelant en pipe (ex. `bash lancer_local.sh | tee`) attendrait
# la fin des services lancés — sous Windows les fenêtres/ajob gèrent ce cas.
SETSID=""
command -v setsid >/dev/null 2>&1 && SETSID="setsid"

# 1) Python : venv du projet (.venv) sinon python système
PY=""
if [ "$IS_WINDOWS" = 1 ]; then
  # venv Windows : Scripts/python(.exe) — jamais bin/
  for candidat in "$RACINE/.venv/Scripts/python.exe" "$RACINE/.venv/Scripts/python"; do
    [ -x "$candidat" ] && { PY="$candidat"; break; }
  done
  if [ -z "$PY" ]; then
    if command -v python3 >/dev/null 2>&1; then PY="$(command -v python3)"
    elif command -v python >/dev/null 2>&1; then PY="$(command -v python)"
    fi
  fi
  if [ -z "$PY" ]; then
    log "ECHEC : Python introuvable — installez Python 3.11+ depuis python.org"
    log "  en cochant « Add python.exe to PATH », puis créez le venv :"
    log "  python -m venv .venv   (à la racine du projet)   et relancez."
    log "  Sans Git Bash : double-cliquez lancer_local.bat qui fait tout cela."
    exit 1
  fi
else
  if [ -x "$RACINE/.venv/bin/python" ]; then
    PY="$RACINE/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PY="$(command -v python3)"
  else
    log "ECHEC : python3 introuvable — installez Python 3.11+ puis créez un venv :"
    log "  cd backend && python3 -m venv ../.venv && ../.venv/bin/pip install -e ."
    exit 1
  fi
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
pg_ok=0
if (exec 3<>/dev/tcp/127.0.0.1/5432) 2>/dev/null; then
  pg_ok=1
elif [ "$IS_WINDOWS" = 1 ] && command -v powershell.exe >/dev/null 2>&1; then
  # secours Git Bash : /dev/tcp parfois absent — test TCP via PowerShell
  if powershell.exe -NoProfile -Command "try{(New-Object Net.Sockets.TcpClient('127.0.0.1',5432)).Close();exit 0}catch{exit 1}" >/dev/null 2>&1; then
    pg_ok=1
  fi
fi
if [ "$pg_ok" != 1 ]; then
  log "ECHEC : PostgreSQL ne répond pas sur 127.0.0.1:5432."
  if [ "$IS_WINDOWS" = 1 ]; then
    log "Windows — démarrez le service PostgreSQL : touche Windows > « Services » >"
    log "  « postgresql-x64-15/16/17 » (nom selon votre version), ou en invite"
    log "  ADMINISTRATEUR :  net start postgresql-x64-16"
    log "Première installation — créez le compte et la base (adaptez le chemin) :"
    log "  \"C:\Program Files\PostgreSQL\16\bin\psql.exe\" -U postgres -c \"CREATE USER ged_enspd WITH PASSWORD 'ged_enspd';\""
    log "  \"C:\Program Files\PostgreSQL\16\bin\psql.exe\" -U postgres -c \"CREATE DATABASE ged_enspd OWNER ged_enspd;\""
  else
    log "Installez/démarrez PostgreSQL 16 puis créez la base :"
    log "  sudo -u postgres psql -c \"CREATE USER ged_enspd WITH PASSWORD 'ged_enspd';\""
    log "  sudo -u postgres psql -c \"CREATE DATABASE ged_enspd OWNER ged_enspd;\""
  fi
  log "Détails : docs/execution_locale.md"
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
  ( cd "$RACINE/backend" && exec $SETSID nohup "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
    >"$LOGS/uvicorn.log" 2>&1 < /dev/null ) &
  for _ in $(seq 1 30); do
    curl -s -o /dev/null http://127.0.0.1:8000/docs && break
    sleep 1
  done
fi
curl -s -o /dev/null http://127.0.0.1:8000/docs && log "API :8000 OK" \
  || { log "ECHEC API"; tail -12 "$LOGS/uvicorn.log"; exit 1; }

# 7) worker OCR (un seul exemplaire)
#    pgrep absent sous Windows : repli sur le PID écrit dans logs/worker.pid
worker_deja=0
if command -v pgrep >/dev/null 2>&1 && pgrep -f "app.tasks.ocr_worker" >/dev/null 2>&1; then
  worker_deja=1
elif [ -f "$LOGS/worker.pid" ] && kill -0 "$(cat "$LOGS/worker.pid")" 2>/dev/null; then
  worker_deja=1
fi
if [ "$worker_deja" = 1 ]; then
  log "worker OCR déjà lancé"
else
  log "démarrage worker OCR"
  ( cd "$RACINE/backend" && exec $SETSID nohup "$PY" -m app.tasks.ocr_worker \
      >"$LOGS/worker.log" 2>&1 < /dev/null ) &
  echo $! >"$LOGS/worker.pid"
  sleep 1
fi

# 8) frontend Vite :5173
if command -v npm >/dev/null 2>&1; then
  if curl -s -o /dev/null http://localhost:5173; then
    log "Vite déjà en écoute :5173"
  else
    [ -d "$RACINE/frontend/node_modules" ] || { log "npm install (frontend)..."; (cd "$RACINE/frontend" && npm install >/dev/null); }
    log "démarrage Vite :5173"
    ( cd "$RACINE/frontend" && exec $SETSID nohup npm run dev >"$LOGS/vite.log" 2>&1 < /dev/null ) &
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
