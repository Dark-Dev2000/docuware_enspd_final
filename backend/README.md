# GED ENSPD — Backend (API FastAPI)

API de la Gestion Électronique des Documents de l'ENSPD (Université de Douala).
Le contrat technique de référence est `ARCHITECTURE.md` à la racine du dépôt (source de vérité) :
toute route, champ JSON et règle métier viennent de lui, hors extensions explicitement validées par l'Architecte.

## Démarrage local

```bash
# 1) Configuration
cp .env.example .env   # puis adapter DB_URL / JWT_SECRET au besoin

# 2) Via docker-compose (5 services : db, backend, worker OCR, frontend, mailpit)
docker compose up -d --build
# API : http://localhost:8000 — documentation : http://localhost:8000/docs
# Front (build nginx) : http://localhost:8080 — Mailpit : http://localhost:8025

# 3) Ou en local hors compose (PostgreSQL disponible)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[ocr]"        # extras OCR OPTIONNELS (PaddleOCR) ; sans, OCR_ENGINE=MOCK
alembic upgrade head           # schéma 0001 + seeds 0002 + documents/OCR 0003 + modération 0004 + admin/alertes 0005
uvicorn app.main:app --reload
python -m app.tasks.ocr_worker # worker OCR (processus SÉPARÉ, jamais dans la requête HTTP)
```

## Tests

```bash
cd backend
pytest                         # suite verte : Jalons 1-4 (47 tests : auth, dépôt/OCR, modération/recherche/versions, admin/alertes/annonces)
```

Les fixtures recréent la base `ged_enspd_test` puis appliquent `alembic upgrade head`, exactement comme en production.

## Administration (Jalon 4)

Les routes `GET /api/admin/moderateurs`, `GET /api/admin/users`, `POST /api/admin/moderateurs`,
`PATCH /api/admin/moderateurs/{id}/perimetre`, `DELETE /api/admin/moderateurs/{id}`,
`GET /api/admin/journal`, `GET /api/admin/requetes` et `POST /api/admin/requetes/{id}/traiter`
sont réservées au rôle **ADMINISTRATEUR** (403 `ACCES_REFUSE` pour tout autre rôle, modérateur inclus).
Le contrôle des quotas de modérateurs (contrat section 4.4) est appliqué en transaction sur les
routes de nomination et de modification de périmètre (`409 QUOTA_EXCEEDED`, aucune écriture).

### Créer le PREMIER administrateur (INSERT SQL direct)

Il n'existe **aucune route d'auto-nomination** : le premier compte ADMINISTRATEUR est créé par
INSERT SQL direct, comme fait aux E2E. Après `alembic upgrade head` :

```bash
# depuis backend/ avec la même configuration que l'API (DB_URL) :
python - <<'PY'
import asyncio
from app.core import security
from app.core.db import SessionLocale
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur

async def main():
    async with SessionLocale() as session:
        session.add(Utilisateur(
            matricule="A000001",
            email="admin@enspd-udo.cm",
            email_verifie=True,
            nom="ADMIN", prenom="ENSPD",
            mot_de_passe_hash=security.hasher_mot_de_passe("Changer#CeMotDePasse2026"),
            role=RoleUtilisateur.ADMINISTRATEUR,
            statut_compte=StatutCompte.ACTIF,
        ))
        await session.commit()

asyncio.run(main())
PY
```

Équivalent SQL pur (hash à produire par `app.core.security.hasher_mot_de_passe`) :

```sql
INSERT INTO utilisateur (matricule, email, email_verifie, nom, prenom, mot_de_passe_hash, role, statut_compte)
VALUES ('A000001', 'admin@enspd-udo.cm', true, 'ADMIN', 'ENSPD', '<hash bcrypt>',
        'ADMINISTRATEUR', 'ACTIF');
```

Les administrateurs SUIVANTS sont nommés par l'API même si le contrat ne prévoit pas de
route de promotion vers ADMIN : l'opération reste un INSERT SQL documenté ci-dessus
(`role='ADMINISTRATEUR'` sur le compte ciblé) — l'API ne rétrograde jamais un administrateur
(`409 ROLE_INCOMPATIBLE` à la nomination) et la révocation remet un modérateur en `ETUDIANT`.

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

Le script est désormais **redondant** avec la nomination par l'administrateur
(`POST /api/admin/moderateurs`, route C du Jalon 4) mais il est **conservé** pour les usages
dev/E2E (aucune dépendance réseau, exécutable hors API).
