# Front-end GED ENSPD — Jalon 1 « Socle & Auth »

Application React 18 (Vite + Tailwind CSS + Axios), PWA installable, conforme au contrat
`ARCHITECTURE.md` (source de vérité). Cette branche `front` ne contient **aucun
`docker-compose.yml` ni aucun Dockerfile d'orchestration** : le compose
(PostgreSQL 16 + FastAPI + Mailpit) appartient exclusivement à la branche `back`.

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
    │   └── tokens.js         # Stockage access_token / refresh_token
    ├── context/AuthContext.jsx
    ├── hooks/useDebounce.js
    ├── components/
    │   ├── layout/           # Sidebar (>= 768px), BottomNav (< 768px), AppLayout
    │   └── common/           # Alerte, EcranChargement, Logo
    ├── pages/
    │   ├── Connexion.jsx     # Onglets Connexion/Inscription (Étudiant | Enseignant)
    │   ├── VerificationEmail.jsx
    │   └── Accueil.jsx
    └── utils/                # Regex matricules ENSPD + libellés d'erreurs
```

## Endpoints consommés (contrat section 6 — aucun autre appel)

| Appel | Corps / entête | Usage front |
| --- | --- | --- |
| `POST /api/auth/register` | `{matricule, email, nom, prenom, mot_de_passe}` (5 champs exacts) | Inscription (profil détecté par le back) |
| `POST /api/auth/verify-email` | `{token}` | Écran de vérification (`/verification?token=…`) |
| `POST /api/auth/login` | `{matricule, mot_de_passe}` (2 champs exacts) | Connexion |
| `POST /api/auth/refresh` | `{refresh_token}` | Interceptor 401 (une seule tentative) |
| `GET /api/auth/me` | `Authorization: Bearer access_token` | Restauration de session, profil courant |

`id_promotion` / `id_departement` sont **optionnels côté back au Jalon 1** : ils ne sont
ni affichés dans le formulaire, ni codés en dur, ni envoyés dans le payload `register`.

## Gestion des erreurs uniformes

Tout échec backend `{"code","message","details"}` est converti en objet
`{status, code, message, details}` par `src/api/client.js`, puis traduit en libellé UI par
`src/utils/erreurs.js` :

| Cas | Libellé affiché |
| --- | --- |
| `422` / `MATRICULE_INVALIDE` | « Matricule invalide — vérifiez le format » + exemples (24G00333 / G133656 / 1234567) |
| `409` doublon | « Ce matricule ou cet e-mail est déjà utilisé » + bouton « Ce compte existe déjà ? Se connecter » |
| `403` / `EMAIL_NON_VERIFIE` | « Votre e-mail n'a pas encore été vérifié… » + lien vers l'écran de vérification |
| `401` / `IDENTIFIANTS_INVALIDES` | « Matricule ou mot de passe incorrect » |
| Jeton de vérification invalide/expiré | Message dédié sur l'écran de vérification + saisie manuelle du jeton |
| Backend indisponible / réseau | « Service indisponible, réessayez » |

Jamais `undefined`, jamais `[object Object]`, jamais de stack trace à l'écran.

## Regex matricules ENSPD (section 4.1 du contrat)

- Étudiant : `^[0-9]{2}G[0-9]{5}$` (ex. `24G00333`)
- Enseignant SIGIPES/ANTILOPE : `^[A-Z][0-9]{6}$` (ex. `G133656`)
- Enseignant AIGLES (réforme MINFOPRA 2025) : `^1[0-9]{6}$` (ex. `1234567`)

## Build

```bash
npm run build   # sortie dans dist/, sans erreur au Jalon 1
```
