# Front-end GED ENSPD — Jalon 3 « Modération, Versions & Recherche »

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

Promotion d'un modérateur (outil de dev du back, lancé depuis `backend/`) :

```bash
python -m app.scripts.promouvoir_moderateur \
    --matricule 24G00003 --type-perimetre FILIERE --id-cible 3
```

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
    │   │                     # + Jalon 3 : rechercher / ajouterVersion / restaurer
    │   ├── moderation.js     # GET /moderation/queue + POST /versions/{id}/decision
    │   ├── notifications.js  # GET /notifications + PATCH /notifications/{id}/read
    │   ├── ocr.js            # POST /ocr/scan + GET /ocr/status/{id}
    │   └── tokens.js         # Stockage access_token / refresh_token
    ├── context/AuthContext.jsx   # role + perimetres_actifs (GET /auth/me)
    ├── hooks/
    │   ├── useDebounce.js        # anti-rebond de saisie (recherche : 400 ms)
    │   ├── useReferentiels.js    # chargement unique (garde StrictMode) + helpers
    │   ├── useOcrStatus.js       # polling 2 s -> 5 s, stop PRET/ECHEC, timeout 5 min
    │   └── useNotifications.js   # badge partagé non-lues, intervalle unique 60 s,
    │                             # rafraîchissement immédiat après décision/dépôt
    ├── components/
    │   ├── layout/           # Sidebar (>= 768px), BottomNav (< 768px), AppLayout
    │   │                     # + cloche mobile Notifications (point rouge non-lues)
    │   ├── common/           # Alerte, EcranChargement, Logo
    │   ├── documents/        # CarteDocument (+ extrait texte brut), BadgeStatut,
    │   │                     # BadgeSource, BarreProgression, FormulaireIndexation
    │   └── moderation/       # ItemBannette, FormulaireDecision (motif obligatoire si REJETE)
    ├── pages/
    │   ├── Connexion.jsx     # Onglets Connexion/Inscription (Étudiant | Enseignant)
    │   ├── VerificationEmail.jsx
    │   ├── Accueil.jsx       # + actions rapides (Rechercher / Bannette avec compteur)
    │   ├── Explorateur.jsx   # hiérarchie + compteurs + filtres + pagination + détail
    │   ├── DepotIndexation.jsx # 3 onglets : fichier / scan OCR / création Markdown
    │   ├── Recherche.jsx       # debounce 400 ms, filtres référentiels, tri, extrait,
    │   │                       # pagination, lien partageable ?q=
    │   ├── BannetteValidation.jsx # file du périmètre, aperçu blob, Valider/Rejeter (motif)
    │   ├── ApercuVersions.jsx     # visionneuse + métadonnées côte à côte, historique,
    │   │                          # rollback, ajout de version (re-moderation étudiant)
    │   └── Notifications.jsx      # liste filtrée, marquer lue, tout marquer (séquentiel)
    └── utils/                # erreurs (libellés uniformes), documents, moderation
                              # (validerDecision), telechargements (blob/URL objet)
```

## Endpoints consommés (contrat section 6 — aucun autre appel)

| Appel | Corps / entête | Usage front |
| --- | --- | --- |
| `POST /api/auth/register` | `{matricule, email, nom, prenom, mot_de_passe}` (5 champs exacts) | Inscription (profil détecté par le back) |
| `POST /api/auth/verify-email` | `{token}` | Écran de vérification (`/verification?token=…`) |
| `POST /api/auth/login` | `{matricule, mot_de_passe}` (2 champs exacts) | Connexion |
| `POST /api/auth/refresh` | `{refresh_token}` | Interceptor 401 (une seule tentative) |
| `GET /api/auth/me` | Bearer | Restauration de session, profil + `perimetres_actifs` |
| `GET /api/referentiels` | Bearer | Référentiels (départements/filières/axes, promotions, modules, types+extensions) |
| `GET /api/documents/explorer` | Bearer + query | Explorateur : compteurs + page de documents |
| `GET /api/documents/{id}` | Bearer | Fiche complète + versions (détail, historique) |
| `POST /api/documents` | multipart : `fichier, titre, description?, id_type, id_module, id_promotion, id_axe?, visibilite, commentaire?` | Dépôt de fichier |
| `POST /api/documents/create` | JSON : `titre, contenu, …` | Création Markdown -> PDF serveur |
| `GET /api/versions/{id}/download?inline=true\|false` | Bearer + blob | Aperçu / téléchargement (URL objet) |
| `POST /api/ocr/scan` | multipart : `images (1-10), …` | Scan OCR -> 202 TRAITEMENT_OCR |
| `GET /api/ocr/status/{document_id}` | Bearer | Suivi OCR (TRAITEMENT_OCR / PRET / ECHEC) |
| `GET /api/documents/search` | Bearer + query `q, id_filiere, id_axe, niveau, id_type, annee, tri (PERTINENCE\|DATE), page, page_size` | Recherche plein texte + extrait texte brut `[…]` |
| `POST /api/documents/{id}/versions` | multipart : `fichier, commentaire?` — AUCUN autre champ | Ajout de version (auteur/admin), re-moderation si étudiant |
| `POST /api/documents/{id}/rollback/{version_id}` | Bearer | Restauration d'une version antérieure (auteur/admin) |
| `GET /api/moderation/queue` | Bearer + query `page, page_size` | Bannette de validation (MODERATEUR/ADMINISTRATEUR) |
| `POST /api/versions/{id_version}/decision` | JSON : `{decision: "VALIDE"\|"REJETE", motif?}` — motif obligatoire si REJETE (validation client bloquante) | Décision de modération |
| `GET /api/notifications` | Bearer + query `lues?, page, page_size` (`non_lues` global dans la réponse) | Boîte de réception + badge |
| `PATCH /api/notifications/{id}/read` | Bearer | Marquer une notification lue |

**Aucune route du Jalon 4 n'est appelée** : `/moderation/requetes`, `/moderation/avertissements`,
`/admin/*`, `/documents/{id}/archive` et `/annonces` sont ignorés.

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
| `422` / champ `q` (recherche) | « Saisissez un terme de recherche (1 à 200 caractères) » |
| `409` / `DEJA_TRAITEE` | « Ce dépôt a déjà été traité par un autre modérateur » + retrait de la file |
| `409` / `DOUBLON_VERSION` | « Ce fichier est déjà la version actuelle de ce document » |
| `409` doublon inscription | « Ce matricule ou cet e-mail est déjà utilisé » |
| `403` / `HORS_PERIMETRE` | « Document hors de votre périmètre de modération » |
| `403` / `EMAIL_NON_VERIFIE` | « Votre e-mail n'a pas encore été vérifié… » |
| `403` / `ACCES_REFUSE` | « Accès refusé » |
| `404` / `INTROUVABLE` | « Référence inconnue — rechargez la page » |
| `413` / `FICHIER_TROP_VOLUMINEUX` | « Fichier trop volumineux — 20 Mo maximum » |
| `415` / `TYPE_NON_AUTORISE` | « Type de fichier non autorisé » + extensions autorisées ou type réel détecté |
| `401` / `IDENTIFIANTS_INVALIDES` | « Matricule ou mot de passe incorrect » |
| Backend indisponible / réseau | « Service indisponible, réessayez » |
| `alerte_doublon=true` (201) | Encart distinct non bloquant (empreinte SHA-256 déjà présente pour un AUTRE document) |
| OCR `ECHEC` | `message_erreur` du back ; timeout 5 min -> erreur dédiée OCR_TIMEOUT |

Jamais `undefined`, jamais `[object Object]`, jamais de stack trace à l'écran.

## Regex matricules ENSPD (section 4.1 du contrat)

- Étudiant : `^[0-9]{2}G[0-9]{5}$` (ex. `24G00333`)
- Enseignant SIGIPES/ANTILOPE : `^[A-Z][0-9]{6}$` (ex. `G133656`)
- Enseignant AIGLES (réforme MINFOPRA 2025) : `^1[0-9]{6}$` (ex. `1234567`)

## Build & tests

```bash
npm run build   # sortie dans dist/, sans erreur au Jalon 3
npm test        # Vitest 32 tests : validations Jalon 2 + Jalon 3
                #   (motif obligatoire si REJETE, codes 409 DEJA_TRAITEE /
                #    409 DOUBLON_VERSION / 403 HORS_PERIMETRE, 422 champ q,
                #    estDecisionPossible, libellés de statuts)
```
