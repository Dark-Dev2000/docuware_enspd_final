# ARCHITECTURE.md — GED ENSPD (Source de vérité technique)

Ce document est le contrat technique partagé entre l'agent **Architecte**, l'agent **Back-end (FastAPI)** et l'agent **Front-end (React)**. Aucun agent ne doit inventer de route, de nom de champ JSON ou de règle métier en dehors de ce contrat sans validation de l'Architecte.

## 0. Mandat opérationnel de l'Agent Architecte (orchestration, prompts & GitHub)

L'Agent Architecte agit comme **chef de projet technique et intégrateur** entre l'utilisateur, l'agent Front et l'agent Back. Ses responsabilités obligatoires sont :

1. **Gestion du dépôt GitHub (`main`, `back`, `front`) :**
   * Vérifier que le dépôt possède les 3 branches (`main`, `back`, `front`) et contrôler la cohérence de leur contenu à chaque étape.
   * Récupérer et **exécuter / tester** localement le travail produit sur `back` (migrations, `pytest`, `/docs` / `/openapi.json`) et sur `front` (`npm run build`, consommation des routes réelles).
   * Effectuer le **merge** de `back` et `front` vers `main` **uniquement** après avoir validé l'absence d'erreur bloquante, la conformité aux règles métier ENSPD et l'alignement du contrat d'API.
2. **Génération des prompts pour les autres agents :**
   * À chaque jalon (et après chaque correction), rédiger pour l'utilisateur un **prompt précis, court et prêt à copier-coller** destiné à l'agent **Back-end** et un autre destiné à l'agent **Front-end**.
   * Chaque prompt doit référencer strictement les endpoints, noms de champs JSON, codes d'erreur et règles métier définis dans ce fichier (ou dans `/openapi.json`).
3. **Suivi de l'avancement et arbitrage :**
   * Tenir l'utilisateur informé de l'état exact du projet après chaque passe : **ce qui fonctionne**, **ce qui reste à faire**, **les écarts détectés entre `front` et `back`**, et **la prochaine étape prioritaire**.
   * Mettre à jour ce fichier `ARCHITECTURE.md` dès qu'un changement de contrat (route, champ, règle) est validé.

## 1. Stack technique et contraintes non négociables

| Couche | Choix technique | Contrainte clé |
| --- | --- | --- |
| **Front-end** | React 18+ (Vite, Tailwind CSS, Axios) | PWA **entièrement responsive** (mobile, tablette et PC) |
| **Back-end** | Python 3.11+ / **FastAPI** (asynchrone) | API REST typée avec **Pydantic v2** et doc OpenAPI `/docs` |
| **ORM / Migrations** | SQLAlchemy 2.0 (async) + Alembic | Migrations versionnées, zéro SQL ad hoc en prod |
| **Base de données** | PostgreSQL 16+ | Recherche plein texte française (`tsvector` + index `GIN`) |
| **Stockage binaire** | Disque isolé (`backend/storage/`) puis MinIO/S3 | Jamais de dossier public ; téléchargement via route RBAC |
| **Scan & OCR** | **PaddleOCR** (worker asynchrone) | **Interdit** dans une requête HTTP synchrone |
| **Auth** | JWT (access + refresh) + Argon2/bcrypt | RBAC strict côté serveur (`Depends(require_role(...))`) |

## 2. Stratégie Git & flux multi-agents

* **Branches :**
  * `main` : version intégrée et testée de bout en bout (mergée uniquement par l'Agent Architecte).
  * `back` : développements FastAPI, Alembic, worker PaddleOCR et tests `pytest`.
  * `front` : développements React, Tailwind, PWA et appels API Axios.
* **Règle de synchronisation :** le back-end expose `/openapi.json`. Toute modification d'endpoint ou de schéma Pydantic est répercutée dans `ARCHITECTURE.md` avant que l'agent Front ne consomme la route.
* **Développement vertical :** livrer **une fonctionnalité complète (Back + Front + test)** par jalon plutôt que coder tout le back avant de commencer le front.

## 3. Arborescence cible du dépôt

```text
ged-enspd/
├── ARCHITECTURE.md               # Ce contrat partagé
├── docker-compose.yml            # PostgreSQL + backend FastAPI + worker OCR + frontend React
├── .env.example                  # Variables d'environnement (DB_URL, JWT_SECRET, SMTP_*, STORAGE_PATH)
├── backend/
│   ├── pyproject.toml
│   ├── alembic/                  # Migrations + seed initial (10 départements, axes, quotas ENSPD)
│   ├── app/
│   │   ├── main.py               # App FastAPI, CORS, gestionnaires d'erreurs uniformes
│   │   ├── core/
│   │   │   ├── config.py         # Pydantic Settings
│   │   │   ├── db.py             # Engine SQLAlchemy async + AsyncSession
│   │   │   └── security.py       # Argon2, JWT, regex matricules ENSPD/MINESUP/AIGLES
│   │   ├── models/               # SQLAlchemy : user.py, academic.py, document.py, moderation.py, audit.py
│   │   ├── schemas/              # Pydantic v2 : auth.py, document.py, moderation.py, admin.py, referentiel.py
│   │   ├── api/
│   │   │   ├── deps.py           # get_db, get_current_user, require_role, check_perimetre
│   │   │   └── routers/          # auth.py, documents.py, ocr.py, moderation.py, notifications.py, admin.py, referentiels.py
│   │   ├── services/
│   │   │   ├── storage.py        # Upload streaming (<= 20 Mo), MIME réel, SHA-256, UUID path
│   │   │   ├── ocr_service.py    # Interface isolée PaddleOCR (génération PDF recherchable + texte)
│   │   │   ├── pdf_service.py    # Conversion HTML/Markdown -> PDF (création directe)
│   │   │   └── workflow.py       # Règles publication directe vs EN_ATTENTE, FOR UPDATE, quotas
│   │   └── tasks/                # Worker async : OCR, notifications, relances modérateurs
│   ├── storage/                  # Fichiers binaires isolés (ignoré par Git)
│   └── tests/                    # pytest + httpx (AsyncClient)
└── frontend/
    ├── package.json
    ├── vite.config.js            # Proxy /api -> http://localhost:8000 en dev
    ├── public/manifest.json      # Configuration PWA
    └── src/
        ├── api/                  # client.js (Axios + refresh 401), auth.js, documents.js, ocr.js, admin.js
        ├── context/AuthContext.jsx
        ├── hooks/                # useDocuments.js, useDebounce.js, useOcrStatus.js
        ├── components/           # layout/ (BottomNav mobile + Sidebar PC), common/, documents/, moderation/, admin/
        └── pages/                # Connexion, Explorateur, Recherche, DepotIndexation,
                                  # BannetteValidation, ApercuVersions, AdminDashboard
```

## 4. Règles métier non négociables

### 4.1 Inscription publique & détection par matricule (ENSPD)

* **2 profils d'inscription publics uniquement :** `ETUDIANT` et `ENSEIGNANT` (jamais `MODERATEUR`).
* **Regex de pré-qualification du matricule :**
  * `ETUDIANT` : `^[0-9]{2}G[0-9]{5}$` (ex. `24G00333`, `22G20075`).
  * `ENSEIGNANT` (ancien SIGIPES/ANTILOPE) : `^[A-Z][0-9]{6}$` (ex. `G133656`).
  * `ENSEIGNANT` (AIGLES, réforme MINFOPRA 2025) : `^1[0-9]{6}$`.
* **Sécurité :** vérification obligatoire par **e-mail** (`email_verifie = true`) avant l'activation du compte pour bloquer toute usurpation de matricule lors de la première inscription.
* **Reforme 2026-12-26 (demande du propriétaire) :** la restriction de domaine e-mail INSTITUTIONNEL (`DOMAINES_INSTITUTIONNELS`) est SUPPRIMÉE — toute adresse e-mail normale (Gmail, Yahoo…) est acceptée pour tous les profils ; le code `422 DOMAINE_NON_INSTITUTIONNEL` n'est plus émis. La barrière anti-usurpation d'un matricule enseignant reste la vérification e-mail + la validation MANUELLE de l'administration (voir C4 ci-dessous, toujours en vigueur).
* **Revue 2026-12-24 (C4, arbitrée « les deux ») :** validation MANUELLE de l'administration pour le profil `ENSEIGNANT` : après vérification de son e-mail, le compte reste `EN_ATTENTE_VALIDATION` (login/API 403 `COMPTE_EN_VALIDATION`) jusqu'à `POST /api/admin/utilisateurs/{id}/activer-enseignant`. Les `ETUDIANT` passent directement `ACTIF`.
* **Revue 2026-12-24 (M5a) :** un compte encore `EN_ATTENTE_EMAIL` (jamais vérifié) ne bloque pas le matricule de son vrai propriétaire — la réinscription remplace le compte en attente ; un compte VÉRIFIÉ reste protégé (`409 MATRICULE_DEJA_UTILISE`). Reforme 2026-12-26 : la même protection s'applique à l'EMAIL — un compte jamais vérifié qui squatte une adresse est remplacé par la réinscription (autre matricule + même e-mail -> 201, fin des 409 répétés « matricule ou e-mail déjà utilisé ») ; un e-mail d'un compte VÉRIFIÉ reste protégé (`409 EMAIL_DEJA_UTILISE`).
* **Revue 2026-12-24 (M5b/M5c/M5d/M5e) :** renvoi du lien de vérification (`/auth/renvoi-verif`), mot de passe oublié (`/auth/mot-de-passe-oublie` + `/auth/reinitialisation-mot-de-passe`, jeton 30 min, sessions invalidées), anti-bruteforce (10 échecs/15 min -> `429 TROP_DE_TENTATIVES`), rotation du refresh token par `jti`.

### 4.2 Rôles & workflow de validation différencié

* **`ETUDIANT` :** tout dépôt, création directe ou scan PaddleOCR démarre en statut `EN_ATTENTE` et doit être validé par un modérateur du périmètre cible (ou l'admin).
* **`ENSEIGNANT` :** **publication directe au statut `VALIDE`** sans passer par le modérateur. Badge visuel `Officiel / Enseignant` + entrée obligatoire dans `JournalActivite`.
* **`MODERATEUR` (rôle attribué par l'admin, non un profil d'inscription) :** **publication directe au statut `VALIDE`** sans passer par un autre modérateur (badge `Modérateur` + log obligatoire). Dans son périmètre uniquement, il valide/rejette les dépôts étudiants (motif obligatoire), avertit/suspend en cas de récidive, suggère des suppressions et publie des annonces.
* **`ADMINISTRATEUR` :** publication directe, nomination/révocation des modérateurs dans la limite des quotas, **modification dynamique de leur périmètre** et de leur `date_fin_mandat`, traitement des requêtes de suppression, gestion des référentiels et lecture de `JournalActivite`.

### 4.3 Concurrence & intégrité

* **Verrou anti-double décision :** lors de `POST /api/versions/{id}/decision`, exécuter `SELECT ... FROM version_document WHERE id = :id FOR UPDATE` et vérifier `statut == 'EN_ATTENTE'` avant d'écrire `VALIDE` ou `REJETE` (sinon `HTTP 409 Conflict`).
* **Fichiers :** lecture en streaming, refus immédiat si taille > `20 * 1024 * 1024` octets (`HTTP 413`), vérification du type MIME réel (`python-magic`) + couple `REGLE_TYPE_EXTENSION`, empreinte `SHA-256` stockée sur `VersionDocument` (alerte doublon).
* **Seuil des 3 rejets :** alerte/escalade automatique vers la modération ou l'administration après 3 rejets sur un même dépôt.
* **PaddleOCR asynchrone :** renvoyer `HTTP 202 Accepted` avec `statut = 'TRAITEMENT_OCR'`. Isoler PaddleOCR dans `ocr_service.py` pour qu'une indisponibilité OCR ne bloque jamais le reste de la GED.

### 4.4 Quotas de modérateurs (structure réelle ENSPD)

* **Troncs communs (`TCO`, `SCO`, Niv. 1 et 2) :** max `2` à `3` modérateurs actifs par promotion et tronc commun.
* **Filières divisées dès la 3e année (`GIT` : GI, GL, RT ; `GESI` : GESI/IEE, Robotique/ISA) :** max `2` modérateurs actifs par **axe et niveau** (+ optionnellement `1` coordinateur de filière).
* **Filières divisées en 4e/5e année (`QHSEI`, `GPR`, `GCI`, `GM`, `GAM`, `GMP`, `GE`, `GP`) :** max `2` modérateurs actifs en Niv. 3 unifié, puis max `2` par axe dès la spécialisation.
* **Application serveur :** `POST /api/admin/moderateurs` et `PATCH /api/admin/moderateurs/{id}/perimetre` vérifient en transaction le nombre de modérateurs `ACTIF` vs `quota_max_moderateurs`. Dépassement = **`HTTP 409 Conflict`**.

## 5. Schéma relationnel PostgreSQL (entités clés)

Conventions : clés primaires entières ou UUID, noms en `snake_case`, horodatages en UTC.

1. **`utilisateur`** : `id`, `matricule` (UK), `email` (UK), `email_verifie` (bool), `nom`, `prenom`, `mot_de_passe_hash`, `role` (`ETUDIANT | ENSEIGNANT | MODERATEUR | ADMINISTRATEUR`), `statut_compte` (`ACTIF | SUSPENDU | EN_ATTENTE_EMAIL | EN_ATTENTE_VALIDATION`), `id_promotion` (FK nullable), `id_departement` (FK nullable), `date_creation`, + revue 2026-12-24 (migration 0006) : `role_avant_nomination` (M4, restauration à la révocation), `refresh_jti_courant` (M5e, rotation).
2. **`departement`**, **`filiere`**, **`axe`**, **`promotion`**, **`module`** :
   * Chaque niveau de ciblage (`tronc_commun` / `filiere` / `axe`) porte `quota_max_moderateurs` (int, défaut 2).
   * `axe` référence `filiere` et précise `niveau_debut_division` (3, 4 ou 5).
3. **`perimetre_moderateur`** : `id`, `id_utilisateur` (FK), `type_perimetre` (`TRONC_COMMUN | DEPARTEMENT | FILIERE | AXE`), `id_cible` (int), `id_axe` (FK nullable), `niveau` (int nullable), `date_designation`, `date_fin_mandat` (date nullable), `actif` (bool).
4. **`type_document`**, **`extension`**, **`regle_type_extension`** : contrôle autorisé type ↔ extension.
5. **`document`** : `id`, `titre`, `description`, `statut` (`TRAITEMENT_OCR | EN_ATTENTE | VALIDE | REJETE | ARCHIVE`), `visibilite` (`PUBLIC | FILIERE | PROMOTION | DEPARTEMENT | RESTREINT`), `origine` (`IMPORT | CREATION | SCAN`), `badge_source` (`ETUDIANT | ENSEIGNANT | MODERATEUR | ADMIN`), `annee_academique`, `id_type`, `id_promotion`, `id_axe` (nullable), `id_module`, `id_auteur`, `id_version_courante` (nullable), `search_vector` (`tsvector` indexé `GIN`), `nombre_rejets` (int, défaut 0).
6. **`version_document`** : `id`, `id_document` (FK), `numero_version` (int), `chemin_fichier`, `hash_sha256` (`char(64)`), `taille_octets` (int), `texte_ocr` (text nullable), `commentaire`, `statut` (`TRAITEMENT_OCR | EN_ATTENTE | VALIDE | REJETE | ARCHIVE`), `id_auteur`, `date_depot`.
7. **`validation`** : `id`, `id_version` (FK), `id_moderateur` (FK), `decision` (`VALIDE | REJETE`), `motif` (text, obligatoire si `REJETE`), `date_decision`.
8. **`requete_moderateur`**, **`avertissement`**, **`commentaire`**, **`annonce`**, **`notification`**, **`journal_activite`** (traçabilité obligatoire de chaque dépôt direct, décision, nomination, modification de périmètre, révocation et suppression).

## 6. Contrat d'API REST FastAPI (préfixe `/api`)

| Domaine | Méthode & Chemin | Accès | Comportement attendu |
| --- | --- | --- | --- |
| **Auth** | `POST /auth/register` | Public | Détecte `ETUDIANT` / `ENSEIGNANT` via regex matricule ; toute adresse e-mail normale est acceptée (reforme 2026-12-26, restriction institutionnelle supprimée) ; un compte JAMAIS vérifié ne squatte plus le matricule NI l'e-mail (réinscription = remplacement, M5a + reforme 2026-12-26) |
| **Auth** | `POST /auth/verify-email` | Public | Active le compte (`email_verifie = true`) ; un ENSEIGNANT passe en `EN_ATTENTE_VALIDATION` (revue C4) et reste 403 au login jusqu'à l'activation admin |
| **Auth** | `POST /auth/renvoi-verif` | Public | Revue M5b : renvoi du lien de vérification d'un compte en attente (`{matricule}`) — réponse TOUJOURS générique (pas d'énumération) |
| **Auth** | `POST /auth/mot-de-passe-oublie` | Public | Revue M5c : demande de réinitialisation (`{email}`) — jeton 30 min par e-mail, réponse générique ; compte SUSPENDU : aucun jeton |
| **Auth** | `POST /auth/reinitialisation-mot-de-passe` | Public | Revue M5c : consomme le jeton (`{token, nouveau_mot_de_passe}`) — rehash Argon2 + invalidation de toutes les sessions (`refresh_jti_courant = null`) |
| **Auth** | `POST /auth/login` / `POST /auth/refresh` | Public | Retourne `access_token`, `refresh_token`, infos user + rôle + périmètre. Revue M5d : 10 échecs de login en 15 min par matricule -> `429 TROP_DE_TENTATIVES` (compteur réarmé au succès). Revue M5e : ROTATION du refresh token par `jti` (colonne `refresh_jti_courant`, migration 0006) — un refresh déjà consommé -> `401 TOKEN_INVALIDE` |
| **Auth** | `GET /auth/me` | Authentifié | Profil courant, rôle et périmètres actifs si `MODERATEUR` |
| **Référentiels** | `GET /referentiels` | Authentifié | Arborescence départements → filières → axes → promotions → modules + types/extensions |
| **Documents** | `GET /documents/explorer` | Authentifié | Compteurs et listes par département/filière/axe/niveau filtrés selon droits |
| **Documents** | `GET /documents/search` | Authentifié | Paramètres `q`, `id_filiere`, `id_axe`, `niveau`, `id_type`, `annee`, `tri` (`PERTINENCE\|DATE`, défaut `PERTINENCE`), `include_archived`, `page`, `page_size`, + revue M8 : `auteur` (matricule/nom/prénom ILIKE), `date_debut`, `date_fin` (dates de dépôt). Requête PAR PRÉFIXE (`token:*`, tokens nettoyés sans accents) contre un `search_vector` normalisé NFKD incluant le CODE MODULE (ex. « GL-BDA ») — « reseaux » trouve « Réseaux », « resea » trouve le titre ; repli `websearch_to_tsquery` si aucun token exploitable, extraits `ts_headline` en texte brut |
| **Documents** | `POST /documents` | Authentifié | Upload `multipart/form-data` (≤ 20 Mo, MIME, SHA-256). `VALIDE` direct si Enseignant/Modérateur/Admin, sinon `EN_ATTENTE` |
| **Documents** | `POST /documents/create` | Authentifié | Création directe HTML/Markdown → PDF serveur |
| **Documents** | `GET /documents/{id}` | Authentifié | Fiche complète + métadonnées + liste des versions + `lien_whatsapp` construit côté serveur (`https://wa.me/?text=<titre encodé>`, Jalon 4) |
| **Documents** | `POST /documents/{id}/versions` | Auteur / Admin | Ajoute une nouvelle version horodatée (streaming 20 Mo / MIME / SHA-256, `409 DOUBLON_VERSION` si même empreinte dans le même document ; étudiant : version EN_ATTENTE + document re-modéré) |
| **Documents** | `POST /documents/{id}/rollback/{version_id}` | Auteur / Admin | Restaure `id_version_courante` + aligne `document.statut` sur la version restaurée (aucune suppression de fichier) |
| **Documents** | `GET /versions/{id}/download` | Authentifié | Vérifie droits puis renvoie le fichier (`?inline=true` pour aperçu PDF) |
| **Documents** | `POST /documents/{id}/archive` | Modérateur / Admin | Passe le statut en `ARCHIVE` — suppression logique, aucun fichier détruit ; `409 DEJA_ARCHIVEE` si déjà archivé, `403 HORS_PERIMETRE` hors périmètre du modérateur ; fiche archivée réservée à l'auteur et au staff, document exclu de `/search` sans `include_archived=true` et des compteurs de l'explorateur |
| **OCR** | `POST /ocr/scan` | Authentifié | Reçoit 1+ images, crée job asynchrone PaddleOCR, retourne `202` + `job_id` / `document_id` |
| **OCR** | `GET /ocr/status/{document_id}` | Authentifié | Retourne `TRAITEMENT_OCR`, `PRET` ou `ECHEC` + progression |
| **Modération** | `GET /moderation/queue` | Modérateur / Admin | File `EN_ATTENTE` filtrée sur `PerimetreModerateur` |
| **Modération** | `POST /versions/{id}/decision` | Modérateur / Admin | Body `{decision, motif}` (motif obligatoire si `REJETE`). Verrou `FOR UPDATE` + log + notif auteur ; `409 DEJA_TRAITEE`, `403 HORS_PERIMETRE` hors périmètre ; alerte `ALERTE_REJETS` à tous les admins au 3e rejet |
| **Modération** | `POST /moderation/requetes` | Modérateur | Suggère suppression de document ou de compte à l'admin (`409 REQUETE_EXISTANTE` si suggestion `EN_ATTENTE` déjà ouverte par le même modérateur sur la même cible ; notification à chaque admin) |
| **Modération** | `POST /moderation/avertissements` | Modérateur / Admin | Avertit ou suspend un utilisateur en cas de récidive (SUSPENSION → `statut_compte=SUSPENDU`, login et refresh → `403 COMPTE_SUSPENDU`) |
| **Social** | `GET /notifications` / `PATCH /notifications/{id}/read` | Authentifié | Liste et marquage lu des notifications |
| **Social** | `POST /annonces` | Enseignant / Mod / Admin | Diffusion ciblée (`CLASSE`, `PROMOTION`, `AXE`, `FILIERE`, `DEPARTEMENT`) |
| **Admin** | `GET /admin/moderateurs` | Admin | Liste des modérateurs actifs, périmètres, mandats et taux d'occupation des quotas |
| **Admin** | `POST /admin/moderateurs` | Admin | Nomme un utilisateur `MODERATEUR` (contrôle quota → `409` si plein) |
| **Admin** | `PATCH /admin/moderateurs/{id}/perimetre` | Admin | Modifie dynamiquement le périmètre / `date_fin_mandat` (contrôle quota → `409`). Sémantique PATCH (revue 2026-12-23) : `date_fin_mandat` **omise = inchangée**, `null` explicite = effacement volontaire du mandat (`model_fields_set`) ; les coordonnées (`type_perimetre`, `id_cible`, `niveau`, `id_axe`) sont en **remplacement** (renvoyées par le client comme à la nomination) |
| **Admin** | `DELETE /admin/moderateurs/{id}` | Admin | Révoque le rôle : ferme les mandats actifs et RESTAURE le rôle d'origine (`role_avant_nomination`, revue M4 arbitrée 2026-12-24 — un ENSEIGNANT révoqué redevient ENSEIGNANT ; fallback `ETUDIANT` pour les comptes legacy) |
| **Admin** | `POST /admin/utilisateurs/{id}/activer-enseignant` | Admin | Revue C4 : VALIDE un compte ENSEIGNANT vérifié resté `EN_ATTENTE_VALIDATION` -> `ACTIF` (journal `ACTIVATION_ENSEIGNANT` + notification) ; `409 STATUT_INCOMPATIBLE` si la cible n'est pas un enseignant en validation |
| **Admin** | `GET /admin/journal` | Admin | Lecture paginée de `JournalActivite` |
| **Admin** | `GET /admin/requetes` / `POST /admin/requetes/{id}/traiter` | Admin | Traite les suggestions des modérateurs (ACCEPTEE : document → `ARCHIVE` ou compte → `SUSPENDU` ; REJETEE sans effet ; `409 DEJA_TRAITEE`) |
| **Admin** | `GET /admin/users` | Admin | Annuaire paginé des comptes pour nomination et ciblage (v1.1 — option B validée par le propriétaire) : recherche `q` (matricule/nom/prénom/email), filtre `role`, jamais de `mot_de_passe_hash` ni de champ sensible ; unique route de listing de comptes du contrat (variantes `/admin/comptes`, écriture et exports interdites) |

**Format d'erreur JSON uniforme côté FastAPI :**

```json
{
  "code": "QUOTA_EXCEEDED",
  "message": "Le quota maximum de modérateurs est atteint pour cet axe.",
  "details": {}
}
```

**État réalisé après Jalon 4 + revue technique 2026-12-24 (lots 1-4, A-F) :** 37 routes exposées (8 auth + 8 documents/OCR + 7 modération/versions/notifications + 14 admin/alertes/annonces). `GET /documents/search` est déclaré avant `GET /documents/{id}` (piège FastAPI). Les tables `requete_moderateur`, `avertissement` et `annonce` (migration `0005_admin_alertes`) sont exposées par les routes ci-dessus ; la table `commentaire` reste volontairement sans route, ainsi que toute messagerie — reportées après validation du propriétaire. Les codes d'erreur runtime (`409 QUOTA_EXCEEDED`, `ROLE_INCOMPATIBLE`, `PAS_MODERATEUR`, `REQUETE_EXISTANTE`, `DEJA_ARCHIVEE`, `403 COMPTE_SUSPENDU`, `HORS_PERIMETRE`...) suivent le format uniforme ci-dessus et sont vérifiés par la suite pytest (112 tests après la revue 2026-12-24 : lots 1-4 — M7/B1/M6-config, C1-C3, C5/M1/M2, B3/B2 ; lots A-F — M3/M4, M5, C4, M8, M9, mineurs).

## 7. Conventions UI React (Responsive Mobile, Tablette & PC)

* **Mobile (`< 768px`) :** barre de navigation inférieure (`BottomNav`), actions tactiles, bouton scan déclenchant `capture="environment"`.
* **Tablette / PC (`>= 768px` / `>= 1024px`) :** `Sidebar` fixe à gauche, grilles multi-colonnes dans `Explorateur` et `Recherche`, visionneuse PDF large côte à côte avec métadonnées/versions dans `ApercuVersions`, tableaux paginés dans `AdminDashboard`.
* **Palette « université » (refonte 2, ancrée dans la charte réelle de l'ENSPD — skin officiel enspd-udo.cm) :** clair — fond #F2F4F8, surface #FFFFFF, texte #17233D, primaire #1F386B (blanc dessus), or #C2B45F (encre #221A04 dessus ; texte or #7A681F, bordures or #9C8B2F), danger #C62828 ; sombre — fond #0B1226, surface #131C33, texte #E9EDF6, primaire #9CB8EC, or #DCC884, danger #FF8B80. Jetons = triplets RGB dans `frontend/src/index.css` consommés par Tailwind (`tailwind.config.js`) ; contrastes WCAG 2.1 vérifiés (règle : l'or brut est réservé aux fonds marine).
* **Écran `Connexion.jsx` :** uniquement 2 onglets d'inscription publics (**Étudiant** / **Enseignant** via matricule). Aucun bouton « Modérateur » à l'inscription.

## 8. Ordre de réalisation (4 jalons verticaux)

1. **Jalon 1 — Socle & Auth :** `docker-compose.yml` (PostgreSQL + FastAPI + React), migrations Alembic, seed ENSPD (10 départements, axes, quotas), inscription matricule + vérif e-mail, JWT et `Connexion.jsx` responsive.
2. **Jalon 2 — Dépôt, Scan & Explorateur :** upload streaming (20 Mo, MIME, SHA-256), `ocr_service.py` (PaddleOCR async avec statut `TRAITEMENT_OCR`), création directe, `DepotIndexation.jsx` et `Explorateur.jsx`.
3. **Jalon 3 — Modération, Versions & Recherche :** publication directe Enseignant/Modérateur/Admin avec badges et logs, `BannetteValidation.jsx` (`FOR UPDATE` + motif obligatoire), `ApercuVersions.jsx` (rollback) et recherche `tsvector`.
4. **Jalon 4 — Admin, Alertes & Finitions :** `AdminDashboard.jsx` (quotas, périmètres modifiables, `date_fin_mandat`, requêtes, `JournalActivite`), notifications ciblées, partage WhatsApp, archivage logique et tests bout en bout.
