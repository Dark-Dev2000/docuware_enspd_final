# DocuWare ENSPD — Gestion Électronique des Documents

Plateforme web PWA entièrement responsive (React + FastAPI + PaddleOCR) pour centraliser, organiser, indexer, valider, versionner et diffuser les documents académiques de l'École Nationale Supérieure Polytechnique de Douala (ENSPD — Université de Douala) : cours magistraux, fiches de TD, TP, anciens sujets, rapports.

Constat terrain (sondage auprès de 102 étudiants de l'ENSPD) :
- 97,1 % reçoivent leurs documents via des groupes WhatsApp dispersés ;
- 43,2 % ne disposent d'aucun système de classement personnel fiable ;
- 53,9 % souhaitent une validation par un modérateur avant publication.

## Stack technique

| Couche | Choix |
| --- | --- |
| Front-end | React 18 (Vite, Tailwind CSS, Axios) — PWA responsive mobile / tablette / PC |
| Back-end | Python 3.11+ / FastAPI async (SQLAlchemy 2.0, Alembic, Pydantic v2, JWT / RBAC) |
| Base de données | PostgreSQL 16+ (recherche plein texte française : tsvector + GIN) |
| Stockage | `backend/storage/` isolé puis MinIO/S3 — jamais de dossier public |
| Scan & OCR | PaddleOCR en worker asynchrone (PDF recherchable + texte indexé) |

## Stratégie Git — 3 branches

| Branche | Rôle |
| --- | --- |
| `main` | Version intégrée et testée de bout en bout — merges uniquement par l'Agent Architecte |
| `back` | Développements FastAPI, Alembic, worker PaddleOCR, tests pytest |
| `front` | Développements React, Tailwind, PWA, appels API Axios |

Règle de synchronisation : le back expose `/openapi.json` ; toute modification d'endpoint ou de schéma Pydantic est répercutée dans `ARCHITECTURE.md` avant consommation par le front.

## Jalons

1. **Jalon 1 — Socle & Auth** : docker-compose, migrations Alembic + seed ENSPD (10 départements, axes, quotas), inscription matricule + vérification e-mail institutionnel, JWT, `Connexion.jsx` responsive.
2. **Jalon 2 — Dépôt, Scan & Explorateur** : upload streaming (20 Mo, MIME, SHA-256), PaddleOCR async, création directe, `DepotIndexation.jsx`, `Explorateur.jsx`.
3. **Jalon 3 — Modération, Versions & Recherche** : publication directe avec badges + journalisation, `BannetteValidation.jsx` (FOR UPDATE, motif obligatoire), `ApercuVersions.jsx` (rollback), recherche tsvector.
4. **Jalon 4 — Admin, Alertes & Finitions** : `AdminDashboard.jsx` (quotas, périmètres, mandats), notifications ciblées, partage WhatsApp, archivage logique, tests E2E.

## Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — contrat technique partagé (source de vérité) : routes, champs JSON, règles métier, quotas de modérateurs, jalons.
- [`docs/SPECIFICATION_GED_ENSPD.txt`](docs/SPECIFICATION_GED_ENSPD.txt) — spécification validée du projet.
