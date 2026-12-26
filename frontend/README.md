# Front-end GED ENSPD — Jalon 4 « Admin, Alertes & Finitions »

Application React 18 (Vite + Tailwind CSS + Axios), PWA installable, conforme au contrat
`ARCHITECTURE.md` (source de vérité, amendé v1.1 : `GET /admin/users` au contrat). Cette
branche `front` ne contient **aucun `docker-compose.yml` ni aucun Dockerfile
d'orchestration** : le compose (PostgreSQL 16 + FastAPI + worker OCR + Mailpit) appartient
exclusivement à la branche `back`.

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
├── vite.config.js            # Proxy /api -> http://localhost:8000 en dev (INCHANGÉ)
├── tailwind.config.js        # Couleurs ENSPD : #00355F (primaire), #0F766E (accents)
├── public/
│   ├── manifest.json         # PWA « GED ENSPD » installable (INCHANGÉ)
│   ├── sw.js                 # Service worker minimal (network-first, /api jamais mis en cache)
│   └── icons/                # icon.svg (any 192/512) + icon-maskable.svg
└── src/
    ├── api/
    │   ├── client.js         # Axios baseURL /api, parseur d'erreurs uniformes,
    │   │                     # interceptor 401 -> POST /auth/refresh (1 tentative)
    │   ├── auth.js           # register / verifyEmail / login / refreshToken / me
    │   ├── referentiels.js   # GET /referentiels (arborescence en une réponse)
    │   ├── documents.js      # explorer / fiche (+ lien_whatsapp) / deposer / creer /
    │   │                     # telecharger (blob) / rechercher / ajouterVersion /
    │   │                     # restaurer / archiverDocument (Jalon 4)
    │   ├── moderation.js     # GET /moderation/queue + POST /versions/{id}/decision
    │   │                     # + Jalon 4 : suggererSuppression (cible DOCUMENT|COMPTE),
    │   │                     #   emettreAvertissement
    │   ├── notifications.js  # GET /notifications + PATCH /notifications/{id}/read
    │   ├── admin.js          # Jalon 4 : listerUtilisateurs (v1.1 q/role/pagination),
    │   │                     #   listerModerateurs (quotas), nommerModerateur,
    │   │                     #   modifierPerimetre, revoquerModerateur, journalAdmin,
    │   │                     #   listerRequetes, traiterRequete
    │   ├── annonces.js       # Jalon 4 : publierAnnonce (CLASSE = module × promotion)
    │   ├── ocr.js            # POST /ocr/scan + GET /ocr/status/{id}
    │   └── tokens.js         # Stockage access_token / refresh_token
    ├── context/AuthContext.jsx   # role + perimetres_actifs (GET /auth/me)
    ├── hooks/
    │   ├── useDebounce.js        # anti-rebond de saisie (recherche & annuaire : 400 ms)
    │   ├── useReferentiels.js    # chargement unique (garde StrictMode) + helpers
    │   ├── useOcrStatus.js       # polling 2 s -> 5 s, stop PRET/ECHEC, timeout 5 min
    │   └── useNotifications.js   # badge partagé non-lues, intervalle unique 60 s,
    │                             # rafraîchissement immédiat après décision/dépôt
    ├── components/
    │   ├── layout/           # Sidebar (>= 768px, lien Administration pour ADMIN),
    │   │                     # BottomNav (< 768px, MAX 5 items — SANS Administration),
    │   │                     # AppLayout + cloche mobile Notifications
    │   ├── common/           # Alerte, EcranChargement, Logo, Modale (Jalon 4)
    │   ├── admin/            # Jalon 4 : SelecteurUtilisateur (annuaire v1.1 debouncé,
    │   │                     #   badge « suspendu », exclusion du compte courant),
    │   │                     #   FormulaireAvertissement (nature/motif partagé)
    │   ├── documents/        # CarteDocument (+ extrait texte brut), BadgeStatut,
    │   │                     # BadgeSource, BarreProgression, FormulaireIndexation
    │   └── moderation/       # ItemBannette (indice « OCR en cours… »),
    │                         # FormulaireDecision (ceinture OCR : boutons désactivés)
    ├── pages/
    │   ├── Connexion.jsx     # Onglets Connexion/Inscription (Étudiant | Enseignant)
    │   ├── VerificationEmail.jsx
    │   ├── Accueil.jsx       # actions rapides : Explorateur / Dépôt / Recherche /
    │   │                     #   Bannette (compteur) / Publier une annonce /
    │   │                     #   Administration (ADMINISTRATEUR)
    │   ├── Explorateur.jsx   # hiérarchie + compteurs + filtres + pagination + détail
    │   ├── DepotIndexation.jsx # 3 onglets : fichier / scan OCR / création Markdown
    │   ├── Recherche.jsx       # debounce 400 ms, filtres référentiels, tri, extrait
    │   ├── BannetteValidation.jsx # file du périmètre, Valider/Rejeter (motif),
    │   │                     #   ceinture OCR : TRAITEMENT_OCR -> « OCR en cours… »,
    │   │                     #   décisions désactivées (reprise résiduel Jalon 2)
    │   ├── ApercuVersions.jsx     # visionneuse + métadonnées, historique, rollback,
    │   │                     #   ajout de version + Jalon 4 : Partager sur WhatsApp
    │   │                     #   (lien_whatsapp, window.open noopener), Archiver
    │   │                     #   (motif optionnel, badge ARCHIVE immédiat), Suggérer
    │   │                     #   la suppression (MODERATEUR seul, motif 1-1000 +
    │   │                     #   confirmation), Avertir l'auteur, bandeau ARCHIVE
    │   ├── Notifications.jsx      # liste filtrée, libellés de TOUS les types Jalon 4,
    │   │                     #   lien « Ouvrir le document » SEULEMENT si id_document
    │   ├── Annonces.jsx           # Jalon 4 : titre 1-200, contenu 1-5000 (compteur),
    │   │                     #   cible CLASSE/PROMOTION/AXE/FILIERE/DEPARTEMENT via
    │   │                     #   référentiels, confirmation N destinataires
    │   ├── AdminDashboard.jsx     # Jalon 4 (ADMINISTRATEUR) : 4 onglets Modérateurs
    │   │                     #   (quotas en barres, nomination, périmètre actif+
    │   │                     #   date_fin_mandat, révocation), Requêtes (traitement,
    │   │                     #   409 DEJA_TRAITEE), Journal d'activité (JSON repliable),
    │   │                     #   Avertissements & suspension
    │   └── Connexion/Verification (publics)
    └── utils/                # erreurs (libellés uniformes + codes Jalon 4), documents,
                              # moderation (validerDecision, avertissement, libellés de
                              # types de notifications), admin (nomination, requêtes,
                              # quotas, mandat clos), annonces (validerAnnonce),
                              # telechargements (blob/URL objet)
```

## Navigation et accès par rôle (Jalon 4)

| Route | Rôles | Entrées UI |
| --- | --- | --- |
| `/admin` | **ADMINISTRATEUR** uniquement (garde stricte, même pattern que `/moderation`) | Sidebar PC « Administration » ; carte d'action rapide Accueil (accès mobile — la BottomNav reste à 5 items MAX, SANS Administration) |
| `/annonces` | ENSEIGNANT / MODERATEUR / ADMINISTRATEUR | Carte d'action rapide Accueil « Publier une annonce » (conditionnée au rôle) ; Sidebar PC à côté de Dépôt | 
| `/moderation` | MODERATEUR / ADMINISTRATEUR | Sidebar PC + onglet conditionnel BottomNav (inchangé) |
| `/documents/:id` | Tous rôles (visibilité serveur) | Explorateur, Recherche, Notifications, Bannette |
| `/notifications` | Tous rôles | Sidebar + cloche mobile (badge 60 s, hook partagé inchangé) |

Redirection vers l'accueil avec bandeau « Accès réservé… » si le rôle ne suffit pas
(« Accès réservé aux administrateurs. » pour `/admin`) ; le RBAC serveur reste le
contrôle final.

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
| `POST /api/documents/{id}/archive` | JSON : `{motif?}` — omis si vide | Archivage logique (MODERATEUR périmètre / ADMINISTRATEUR) ; 409 DEJA_ARCHIVEE |
| `GET /api/documents/{id}` (champ `lien_whatsapp`) | Bearer | Partage WhatsApp (window.open, noopener) |
| `POST /api/moderation/requetes` | JSON : `{cible: "DOCUMENT"\|"COMPTE", id_cible, motif (1-1000)}` | Suggérer la suppression (MODERATEUR ; écran : cible DOCUMENT) ; 409 REQUETE_EXISTANTE |
| `POST /api/moderation/avertissements` | JSON : `{id_utilisateur_cible, nature: "AVERTISSEMENT"\|"SUSPENSION", motif, id_document?}` | Avertir / suspendre (MODERATEUR/ADMINISTRATEUR) |
| `POST /api/annonces` | JSON : `{titre (1-200), contenu (1-5000), cible, id_cible, id_promotion?}` — `id_promotion` obligatoire pour CLASSE | Publication ciblée (ENSEIGNANT/MOD/ADMIN) -> `nombre_destinataires` |
| `GET /api/admin/users` (v1.1) | Bearer + query `q?, role?, page, page_size` | Annuaire paginé du sélecteur (recherche serveur debouncée 400 ms) |
| `GET /api/admin/moderateurs` | Bearer + query `actifs_seulement?, page, page_size` | Onglet Modérateurs + quotas (`quota_par_niveau`) |
| `POST /api/admin/moderateurs` | JSON : `{id_utilisateur, type_perimetre, id_cible, niveau?, date_fin_mandat?}` | Nommer un modérateur ; 409 QUOTA_EXCEEDED / ROLE_INCOMPATIBLE |
| `PATCH /api/admin/moderateurs/{id}/perimetre` | JSON : `{id_perimetre, type_perimetre, id_cible, niveau?, actif, date_fin_mandat?}` | Modifier actif / mandat ({id} = id UTILISATEUR) |
| `DELETE /api/admin/moderateurs/{id}` | Bearer | Révoquer (confirmation native) ; 409 PAS_MODERATEUR |
| `GET /api/admin/journal` | Bearer + query `action?, id_utilisateur?, depuis?, jusqua?, page, page_size` | Journal d'activité (JSON repliable) |
| `GET /api/admin/requetes` / `POST /api/admin/requetes/{id}/traiter` | GET : `statut?, cible?, page` ; POST : `{decision: "ACCEPTEE"\|"REJETEE", commentaire_admin?}` | Traiter les suggestions ; 409 DEJA_TRAITEE -> message dédié + rafraîchissement |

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
| `409` / `DEJA_TRAITEE` | Bannette : « Ce dépôt a déjà été traité par un autre modérateur » ; requêtes admin : « Cette requête a déjà été traitée » + rafraîchissement |
| `409` / `DOUBLON_VERSION` | « Ce fichier est déjà la version actuelle de ce document » |
| `409` / `QUOTA_EXCEEDED` | Message du back (entité concernée) + taux d'occupation « actifs/quota_max » du quota (barres rafraîchies) |
| `409` / `ROLE_INCOMPATIBLE` | « Un administrateur ne peut pas être nommé modérateur » |
| `409` / `PAS_MODERATEUR` | « Ce compte n'est pas modérateur : rien à révoquer » |
| `409` / `REQUETE_EXISTANTE` | « Une requête est déjà en attente pour cette cible » |
| `409` / `DEJA_ARCHIVEE` | « Ce document est déjà archivé » |
| `403` / `COMPTE_SUSPENDU` (login) | « Votre compte est suspendu… » |
| `409` / `MATRICULE_DEJA_UTILISE` | « Ce matricule est déjà utilisé par un compte existant et vérifié… » |
| `409` / `EMAIL_DEJA_UTILISE` | « Cette adresse e-mail est déjà utilisée par un compte existant et vérifié… » |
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
npm run build   # sortie dans dist/, sans erreur au Jalon 4
npm test        # Vitest 79 tests : validations Jalon 2 + Jalon 3 + Jalon 4 (+ sémantique PATCH revue)
                #   — admin.test.js (32) : nomination (TRONC_COMMUN sans niveau /
                #     mandat passé bloquants, QUOTA_EXCEEDED + taux, ROLE_INCOMPATIBLE,
                #     PAS_MODERATEUR), révocation (confirmation + DELETE), requêtes
                #     (sans décision bloquant, DEJA_TRAITEE dédié, POST conforme),
                #     avertissement (motif vide, confirmation SUSPENSION renforcée,
                #     POST avec id_document omis), garde /admin, libellés des 10
                #     nouveaux types de notifications, sélecteur v1.1 (q/role servis,
                #     compte courant exclu, corps de nomination), suggestion de
                #     suppression (motif 1-1000, cible DOCUMENT, REQUETE_EXISTANTE),
                #     mandat clos (badge) ;
                #   — annonces.test.js (11) : CLASSE sans promotion bloquant, contenu
                #     vide/>5000 et titre >200 bloquants, POST /annonces conforme
                #     (id_promotion uniquement pour CLASSE), confirmation N
                #     destinataires, archivage (POST avec/ sans motif, DEJA_ARCHIVEE).
                # Les 32 tests des jalons 2-3 restent verts.
```
