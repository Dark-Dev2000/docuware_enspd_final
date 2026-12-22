# GED ENSPD — Backend (API FastAPI)

API de la Gestion Électronique des Documents de l'ENSPD (Université de Douala).
Le contrat technique de référence est `ARCHITECTURE.md` à la racine du dépôt (source de vérité) :
toute route, champ JSON et règle métier viennent de lui, hors extensions explicitement validées par l'Architecte.

## Démarrage local

```bash
# 1) Configuration
cp .env.example .env   # puis adapter DB_URL / JWT_SECRET au besoin

# 2) Via docker-compose (4 services : db, backend, worker OCR, mailpit)
docker compose up -d
# API : http://localhost:8000 — documentation : http://localhost:8000/docs

# 3) Ou en local hors compose (PostgreSQL disponible)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[ocr]"        # extras OCR OPTIONNELS (PaddleOCR) ; sans, OCR_ENGINE=MOCK
alembic upgrade head           # schéma 0001 + seeds ENSPD 0002 + documents/OCR 0003 + modération 0004
uvicorn app.main:app --reload
python -m app.tasks.ocr_worker # worker OCR (processus SÉPARÉ, jamais dans la requête HTTP)
```

## Tests

```bash
cd backend
pytest                         # suite verte : Jalons 1 + 2 + 3 (auth, dépôt/OCR, modération/recherche/versions)
```

Les fixtures recréent la base `ged_enspd_test` puis appliquent `alembic upgrade head`, exactement comme en production.

## Outils de dev

### Promotion d'un modérateur (hors contrat d'API — tests / E2E uniquement)

Fichier : `backend/app/scripts/promouvoir_moderateur.py` (package `app/scripts/` — ne PAS le placer
hors du package, la commande `-m` échouerait avec `ModuleNotFoundError`).

Effet : passe l'utilisateur ciblé au rôle `MODERATEUR` (`statut_compte=ACTIF`, `email_verifie=true`)
et lui crée un périmètre de modération **actif** (`actif=true`, `date_fin_mandat` NULL).

Commande exacte, **lancée depuis `backend/`** (mécanique `-m` identique au worker OCR) :

```bash
python -m app.scripts.promouvoir_moderateur \
    --matricule <matricule> \
    --type-perimetre AXE|FILIERE|TRONC_COMMUN|DEPARTEMENT \
    --id-cible <id> \
    [--niveau N] [--axe ID]
```

- `--niveau` est **requis** pour un périmètre `TRONC_COMMUN` (le contrat cible un tronc commun de niveau donné) ;
- `--axe` renseigne la colonne optionnelle `perimetre_moderateur.id_axe` ;
- les identifiants cibles proviennent de `GET /api/referentiels`.

Exemple (modérateur de l'axe GL) :

```bash
python -m app.scripts.promouvoir_moderateur --matricule 24G00503 --type-perimetre AXE --id-cible 5 --niveau 3
```
