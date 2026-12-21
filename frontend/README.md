# Front-end GED ENSPD — Jalon 2 « Dépôt, Scan OCR & Explorateur »

Application React 18 (Vite + Tailwind CSS + Axios), PWA installable, conforme au contrat
`ARCHITECTURE.md` (source de vérité). Cette branche `front` ne contient **aucun
`docker-compose.yml` ni aucun Dockerfile d'orchestration** : le compose
(PostgreSQL 16 + FastAPI + worker OCR + Mailpit) appartient exclusivement à la branche `back`.

## Lancer en local (en réutilisant le compose de la branche `back`)

```bash
# 1. Backend + PostgreSQL 16 + Mailpit — depuis un checkout de la branche `back`
cp .env.example .env   # adapter JWT_SECRET si besoin
docker compose up --build

# 2. Front-end — depuis ce dossier frontend/
npm install
npm run dev            # http://localhost:5173 (proxy /api -> http://localhost:8000)
```

Le mail de vérification est visible dans Mailpit : http://localhost:8025
(ou dans les logs backend si `DEV_LOG_VERIFICATION_LINK=true`).

## Structure

```text
frontend/
├── package.json
├── vite.config.js            # Proxy /api -> http://localhost:8000 en dev
├── tailwind.config.js        # Couleurs ENSPD : #00355F (primaire), #0F766E (accents)
├── public/
│   ├── manifest.json         # PWA « GED ENSPD » installable
│   ├── sw.js                 # Service worker minimal (network-first, /api jamais mis en cache)
│   └── icons/                # icon.svg (any 192/512) + icon-maskable.svg
└── src/
    ├── api/
    │   ├── client.js         # Axios baseURL /api, parseur d'erreurs uniformes,
    │   │                     # interceptor 401 -> POST /auth/refresh (1 tentative)
    │   ├── auth.js           # register / verifyEmail / login / refreshToken / me
    │   ├── referentiels.js   # GET /referentiels (arborescence en une réponse)
    │   ├── documents.js      # explorer / fiche / deposer / creer / telecharger (blob)
    │   ├── ocr.js            # POST /ocr/scan + GET /ocr/status/{id}
    │   └── tokens.js         # Stockage access_token / refresh_token
    ├── context/AuthContext.jsx
    ├── hooks/
    │   ├── useDebounce.js
    │   ├── useReferentiels.js  # chargement unique (garde StrictMode) + helpers
    │   └── useOcrStatus.js     # polling 2 s -> 5 s, stop PRET/ECHEC, timeout 5 min
    ├── components/
    │   ├── layout/           # Sidebar (>= 768px), BottomNav (< 768px), AppLayout
    │   ├── common/           # Alerte, EcranChargement, Logo
    │   └── documents/        # CarteDocument, BadgeStatut, BadgeSource,
    │                         # BarreProgression, FormulaireIndexation
    ├── pages/
    │   ├── Connexion.jsx     # Onglets Connexion/Inscription (Étudiant | Enseignant)
    │   ├── VerificationEmail.jsx
    │   ├── Accueil.jsx       # + actions rapides Explorateur / Dépôt
    │   ├── Explorateur.jsx   # hiérarchie + compteurs + filtres + pagination + détail
    │   └── DepotIndexation.jsx # 3 onglets : fichier / scan OCR / création Markdown
    └── utils/                # Regex matricules + erreurs + documents (validations,
                              # formats) + telechargements (aperçu/téléchargement blob)
```

## Endpoints consommés (contrat section 6 — aucun autre appel)

| Appel | Corps / entête | Usage front |
| --- | --- | --- |
| `POST /api/auth/register` | `{matricule, email, nom, prenom, mot_de_passe}` (5 champs exacts) | Inscription (profil détecté par le back) |
| `POST /api/auth/verify-email` | `{token}` | Écran de vérification (`/verification?token=…`) |
| `POST /api/auth/login` | `{matricule, mot_de_passe}` (2 champs exacts) | Connexion |
| `POST /api/auth/refresh` | `{refresh_token}` | Interceptor 401 (une seule tentative) |
| `GET /api/auth/me` | `Authorization: Bearer access_token` | Restauration de session, profil courant |
| `GET /api/referentiels` | Bearer | Référentiels (départements/filières/axes, promotions, modules, types+extensions) |
| `GET /api/documents/explorer` | Bearer + query (`id_departement…page_size`) | Explorateur : compteurs + page de documents |
| `GET /api/documents/{id}` | Bearer | Fiche complète + versions (panneau détail) |
| `POST /api/documents` | multipart : `fichier, titre, description?, id_type, id_module, id_promotion, id_axe?, visibilite, commentaire?` | Dépôt de fichier (barre de progression) |
| `POST /api/documents/create` | JSON : `titre, contenu, description?, id_type, id_module, id_promotion, id_axe?, visibilite, commentaire?` | Création Markdown -> PDF serveur |
| `GET /api/versions/{id}/download?inline=true\|false` | Bearer + `responseType: blob` | Aperçu / téléchargement (URL objet, Authorization impossible en `<a href>`/iframe) |
| `POST /api/ocr/scan` | multipart : `images (1-10), titre, …` | Scan OCR -> 202 TRAITEMENT_OCR |
| `GET /api/ocr/status/{document_id}` | Bearer | Suivi OCR (TRAITEMENT_OCR / PRET / ECHEC) |

**Aucune route des jalons 3/4 n'est appelée** : `/documents/search`, `/documents/{id}/versions`,
`/documents/{id}/rollback`, `/versions/{id}/decision`, `/moderation/*`, `/admin/*`,
`/notifications/*`, `/annonces` sont ignorés.

`annee_academique` n'est **jamais envoyée** (le back la déduit de la promotion) et
`badge_source` est déduit du rôle côté back. À l'inscription, `id_promotion` /
`id_departement` restent hors du formulaire et hors du payload `register`
(comportement Jalon 1 inchangé).

## Gestion des erreurs uniformes

Tout échec backend `{"code","message","details"}` est converti en objet
`{status, code, message, details}` par `src/api/client.js`, puis traduit en libellé UI par
`src/utils/erreurs.js` :

| Cas | Libellé affiché |
| --- | --- |
| `422` / `MATRICULE_INVALIDE` | « Matricule invalide — vérifiez le format » + exemples (24G00333 / G133656 / 1234567) |
| `422` / `VALIDATION_ERROR` (dépôt) | Erreurs champ par champ à partir de `details[]` (champ + message), sous chaque champ |
| `409` doublon | « Ce matricule ou cet e-mail est déjà utilisé » + bouton « Ce compte existe déjà ? Se connecter » |
| `403` / `EMAIL_NON_VERIFIE` | « Votre e-mail n'a pas encore été vérifié… » + lien vers l'écran de vérification |
| `403` / `ACCES_REFUSE` (documents) | « Accès refusé » |
| `404` / `INTROUVABLE` | « Référence inconnue — rechargez la page » |
| `413` / `FICHIER_TROP_VOLUMINEUX` | « Fichier trop volumineux — 20 Mo maximum » (message bloquant immédiat dès la sélection) |
| `415` / `TYPE_NON_AUTORISE` | « Type de fichier non autorisé pour ce type de document » + extensions autorisées ou type réel détecté (couple type ↔ extension) |
| `401` / `IDENTIFIANTS_INVALIDES` | « Matricule ou mot de passe incorrect » |
| Jeton de vérification invalide/expiré | Message dédié sur l'écran de vérification + saisie manuelle du jeton |
| Backend indisponible / réseau | « Service indisponible, réessayez » |
| `alerte_doublon=true` (201) | Encart distinct non bloquant : « Un document identique (même empreinte SHA-256) existe déjà dans la GED » |
| OCR `ECHEC` | `message_erreur` du back ; timeout 5 min -> erreur dédiée OCR_TIMEOUT |

Jamais `undefined`, jamais `[object Object]`, jamais de stack trace à l'écran.

## Regex matricules ENSPD (section 4.1 du contrat)

- Étudiant : `^[0-9]{2}G[0-9]{5}$` (ex. `24G00333`)
- Enseignant SIGIPES/ANTILOPE : `^[A-Z][0-9]{6}$` (ex. `G133656`)
- Enseignant AIGLES (réforme MINFOPRA 2025) : `^1[0-9]{6}$` (ex. `1234567`)

## Build & tests

```bash
npm run build   # sortie dans dist/, sans erreur au Jalon 2
npm test        # Vitest : validations taille/extension, images scan, libellés 413/415/404/403
```
