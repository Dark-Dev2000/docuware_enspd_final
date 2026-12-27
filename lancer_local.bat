@echo off
REM GED ENSPD - lancement LOCAL complet SANS Docker (Windows natif, 2026-12-28).
REM
REM   Double-cliquez lancer_local.bat  (ou lancez-le depuis une invite cmd)
REM
REM Equivalent Windows de lancer_local.sh : verifie Python, cree le venv .venv si
REM besoin, installe les dependances, verifie PostgreSQL, applique les migrations
REM Alembic, puis ouvre trois fenetres dediees : API :8000, worker OCR, Vite :5173,
REM et ouvre le navigateur sur http://localhost:5173
REM Texte volontairement sans accents pour rester lisible dans toutes les pages de
REM codes de la console Windows. Details : docs\execution_locale.md
setlocal EnableExtensions
title GED ENSPD - lancement local
cd /d "%~dp0"
set "RACINE=%CD%"

echo.
echo ================================================
echo   GED ENSPD - lancement LOCAL (Windows)
echo ================================================
echo.

REM ---------- 0) curl.exe (verification des ports) ----------
where curl >nul 2>nul || goto curl_absent

REM ---------- 1) Python : venv du projet (.venv) sinon creation ----------
set "PY=%RACINE%\.venv\Scripts\python.exe"
if exist "%PY%" goto py_ok
echo [local] venv .venv absent - creation (py sinon python)...
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
if not exist "%PY%" goto py_echec
:py_ok
echo [local] Python : %PY%
goto etap_deps

:py_echec
echo [local] ECHEC : Python introuvable ou creation du venv impossible.
echo   Installez Python 3.11+ depuis https://www.python.org/downloads/
echo   en cochant "Add python.exe to PATH", puis relancez ce fichier.
echo   Ou creez le venv a la main, a la racine du projet : python -m venv .venv
pause
exit /b 1

REM ---------- 2) dependances backend ----------
:etap_deps
"%PY%" -c "import fastapi, uvicorn, asyncpg, sqlalchemy, alembic, pydantic_settings, jwt, pwdlib" >nul 2>&1
if not errorlevel 1 goto etap_env
echo [local] dependances manquantes - installation (pip install -e backend)...
echo         quelques minutes a la premiere execution...
"%PY%" -m pip install -e "%RACINE%\backend"
if errorlevel 1 goto dep_echec
goto etap_env

:dep_echec
echo [local] ECHEC pip install -e backend - voir messages ci-dessus.
pause
exit /b 1

REM ---------- 3) .env racine ----------
:etap_env
if exist "%RACINE%\.env" goto etap_pg
echo [local] .env absent - copie de .env.example (a adapter : JWT_SECRET, SMTP)
copy "%RACINE%\.env.example" "%RACINE%\.env" >nul

REM ---------- 4) PostgreSQL :5432 ----------
:etap_pg
powershell -NoProfile -Command "try{$c=New-Object Net.Sockets.TcpClient('127.0.0.1',5432);$c.Close();exit 0}catch{exit 1}" >nul 2>nul
if errorlevel 1 goto pg_echec
echo [local] PostgreSQL :5432 joignable
goto etap_mig

:pg_echec
echo [local] ECHEC : PostgreSQL ne repond pas sur 127.0.0.1:5432.
echo.
echo   1. Demarrez le service PostgreSQL : touche Windows - "Services" -
echo      "postgresql-x64-15/16/17" (nom selon votre version), ou en invite
echo      ADMINISTRATEUR :    net start postgresql-x64-16
echo.
echo   2. Premiere installation : creez le compte et la base une seule fois
echo      (adaptez le chemin a votre version) :
echo        "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE USER ged_enspd WITH PASSWORD 'ged_enspd';"
echo        "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE ged_enspd OWNER ged_enspd;"
echo.
echo   Details : docs\execution_locale.md
pause
exit /b 1

REM ---------- 5) migrations Alembic ----------
:etap_mig
echo [local] migrations Alembic...
pushd "%RACINE%\backend"
"%PY%" -m alembic upgrade head
if errorlevel 1 goto mig_echec
popd
echo [local] alembic OK
goto etap_api

:mig_echec
popd
echo [local] ECHEC alembic - voir messages ci-dessus.
pause
exit /b 1

REM ---------- 6) API uvicorn :8000 ----------
:etap_api
curl -s -o nul http://127.0.0.1:8000/docs
if not errorlevel 1 goto api_deja
echo [local] demarrage API uvicorn :8000 (fenetre dediee)
start "GED API :8000" /D "%RACINE%\backend" cmd /k ""%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
set /a essais=0
:att_api
curl -s -o nul http://127.0.0.1:8000/docs
if not errorlevel 1 goto api_ok
set /a essais+=1
if %essais% lss 30 (
  ping -n 2 127.0.0.1 >nul
  goto att_api
)
echo [local] ECHEC API :8000 - regardez la fenetre "GED API :8000".
echo         Les liens de verification e-mail s'y affichent aussi.
pause
exit /b 1

:api_deja
echo [local] API deja en ecoute :8000
goto etap_worker

:api_ok
echo [local] API :8000 OK

REM ---------- 7) worker OCR ----------
:etap_worker
powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter 'Name=''python.exe''' | Where-Object { $_.CommandLine -match 'ocr_worker' }) { exit 0 } else { exit 1 }" >nul 2>nul
if errorlevel 1 goto wkr_demarre
echo [local] worker OCR deja lance
goto etap_vite

:wkr_demarre
echo [local] demarrage worker OCR (fenetre dediee)
start "GED worker OCR" /D "%RACINE%\backend" cmd /k ""%PY%" -m app.tasks.ocr_worker"

REM ---------- 8) frontend Vite :5173 ----------
:etap_vite
curl -s -o nul http://localhost:5173
if not errorlevel 1 goto vite_deja
if exist "%RACINE%\frontend\node_modules" goto vite_start
echo [local] npm install (frontend) - quelques minutes a la premiere execution...
pushd "%RACINE%\frontend"
call npm install
popd

:vite_start
echo [local] demarrage Vite :5173 (fenetre dediee)
start "GED Vite :5173" /D "%RACINE%\frontend" cmd /k npm run dev
set /a essais=0
:att_vite
curl -s -o nul http://localhost:5173
if not errorlevel 1 goto vite_ok
set /a essais+=1
if %essais% lss 30 (
  ping -n 2 127.0.0.1 >nul
  goto att_vite
)
echo [local] ECHEC Vite :5173 - regardez la fenetre "GED Vite :5173".
pause
exit /b 1

:vite_deja
echo [local] Vite deja en ecoute :5173
goto fin

:vite_ok
echo [local] Vite :5173 OK

REM ---------- fin ----------
:fin
start "" http://localhost:5173
echo.
echo [local] PILE LOCALE COMPLETE - PG:5432 API:8000 worker Vite:5173
echo [local] Application : http://localhost:5173
echo [local] Liens de verification e-mail : fenetre "GED API :8000" (mode console)
echo.
echo Les trois fenetres "GED API :8000", "GED worker OCR" et "GED Vite :5173"
echo restent ouvertes : fermez-les pour arreter la pile.
echo Cette fenetre de lancement peut etre fermee.
pause
exit /b 0

:curl_absent
echo [local] ECHEC : curl.exe introuvable (livre avec Windows 10 1803 et +).
echo   Installez Windows 10/11 a jour, ou ajoutez curl.exe au PATH.
pause
exit /b 1
