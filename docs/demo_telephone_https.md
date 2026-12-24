# Démo soutenance — HTTPS pour le téléphone + OCR réel (Paddle)

Ce guide couvre les deux préparations du **LOT 0** (branche `refonte-ui`) à faire
**une fois, sur la machine de démonstration**, avant `docker compose up` :

1. HTTPS sur nginx avec un certificat **mkcert** (la caméra du téléphone exige https) ;
2. pré-téléchargement des modèles **PaddleOCR** dans le volume `paddle_models`.

---

## 1. HTTPS (lot 0b) — pourquoi et comment

### Pourquoi

Chrome (Android) et Safari (iOS) **bloquent `getUserMedia` (caméra) sur une page
http non-localhost**. Le nouveau scanner intégré (lot 2) ouvre la caméra arrière
directement dans l'application : depuis le téléphone, la démo doit donc être servie
en **HTTPS** sur le réseau local. Le certificat est un **mkcert** : il est émis par
une autorité locale créée sur votre PC, reconnue par le navigateur du téléphone
après installation de la racine — pas d'alerte de sécurité pendant la soutenance.

### a) Installer mkcert sur la machine de démo

```bash
# Debian/Ubuntu
sudo apt-get install libnss3-tools
# binaire officiel (dernière release) :
curl -JLO "https://dl.google.com/go/mkcert/linux-amd64"
# ou via Homebrew (macOS) : brew install mkcert / scoop (Windows)
sudo cp linux-amd64 /usr/local/bin/mkcert && sudo chmod +x /usr/local/bin/mkcert
```

### b) Créer l'autorité locale et le certificat du serveur

Trouver l'IP locale du PC (même Wi-Fi que le téléphone) :

```bash
hostname -I            # Linux — ex. 192.168.1.50
# ipconfig             # Windows
```

Générer le certificat dans le dossier attendu par nginx **(jamais versionné)** :

```bash
mkcert -install        # crée et fait confiance à l'autorité locale sur CE PC
mkcert -cert-file nginx/certs/docuware.crt -key-file nginx/certs/docuware.key \
       localhost 127.0.0.1 <IP-LAN> ged-enspd.local
```

Vérifier : `nginx/certs/docuware.crt` et `docuware.key` existent (des fichiers
d'exemple `docuware.crt.example`/`docuware.key.example` peuvent servir de repère,
mais nginx exige les vrais fichiers aux noms exacts `docuware.crt`/`docuware.key`).

### c) Adapter le `.env` (URLs des e-mails)

Les liens de vérification et de réinitialisation sont construits par le backend :
ils doivent viser l'URL **https** que le téléphone saura ouvrir :

```env
EMAIL_VERIFY_BASE_URL=https://<IP-LAN>:8443/verification
EMAIL_RESET_BASE_URL=https://<IP-LAN>:8443/reinitialisation
```

### d) Démarrer et vérifier

```bash
docker compose up -d --build
curl -k https://localhost:8443/          # -> HTML du front
curl    http://localhost:8080/           # le 80 reste utile sur le PC
```

### e) Accès depuis le téléphone

**Android** : ouvrir `https://<IP-LAN>:8443` -> bandeau « certificat non approuvé »
seulement si la racine mkcert n'y est pas encore installée :

1. copier `$(mkcert -CAROOT)/rootCA.pem` sur le téléphone (câble, e-mail local…) ;
2. *Paramètres → Sécurité → Plus de paramètres → Chiffrement et identifiants →
   Installer un certificat → Certificat CA* (mot de passe/PIN demandé) ;
3. rouvrir `https://<IP-LAN>:8443` : plus d'alerte, l'icône cadenas est visible ;
4. au premier scan : autoriser la **caméra** quand le navigateur le demande.

**iOS** : ouvrir `https://<IP-LAN>:8443/rootCA.pem` depuis Safari → *Profils
téléchargés → Installer* ; puis *Réglages → Général → À propos → Certificats de
confiance des racines → activer mkcert*. (Option : servir `rootCA.pem` via un
fichier copié sur le téléphone, même principe.)

**Sans installation de la racine** : le navigateur du téléphone affiche un
avertissement « Avancé → Poursuivre » ; la caméra reste fonctionnelle en https
même si l'utilisateur accepte l'avertissement.

### f) Dépannage

| Symptôme | Cause probable | Remède |
| --- | --- | --- |
| `nginx: [emerg] cannot load certificate` | certificats absents | refaire l'étape b AVANT `compose up` |
| Page inaccessible depuis le téléphone | pare-feu du PC | ouvrir 8443/tcp (`sudo ufw allow 8443/tcp`) |
| Caméra refusée dans le navigateur | permission non accordée | *i* à côté de l'URL → Autorisations → Caméra |
| Liens e-mail ouverts en erreur sur le téléphone | `.env` encore en `http://localhost` | refaire l'étape c puis `docker compose up -d` |

---

## 2. OCR réel (lot 0a) — modèles Paddle pré-téléchargés

En compose, le service **worker** est désormais construit avec les extras OCR
épinglés (`paddleocr==3.8.0`, `paddlepaddle==3.3.1`, build-arg `INSTALL_OCR=true`)
et démarre avec `OCR_ENGINE=${OCR_ENGINE:-PADDLE}`. Les modèles PP-OCRv5 (détection
+ reconnaissance, ~10 Mo) se téléchargent **au premier chargement du moteur** dans
le volume nommé `paddle_models` (monté sur `/root/.paddlex`).

### Pré-télécharger AVANT la démo (aucun réseau nécessaire ensuite)

```bash
docker compose build worker                      # installe les extras épinglés
docker compose run --rm worker python -c \
  "from app.services.ocr_service import _initialiser_moteur; _initialiser_moteur(); print('modèles prêts')"
```

Vérifier que le volume est rempli :

```bash
docker compose run --rm worker ls /root/.paddlex/official_models
```

### Preuve de bout en bout attendue pour la soutenance

1. se connecter, aller sur le scan -> photographier (ou importer) une **vraie page** ;
2. suivre la progression OCR -> le document apparaît ;
3. ouvrir le document : le **texte reconnu** est affiché et le PDF téléchargeable
   est **recherchable** (Ctrl+F trouve les mots de la page photographiée).

Revenir au simulateur de dev si besoin : `OCR_ENGINE=MOCK` dans `.env`
(le YAML du worker n'est pas modifié — la variable `.env` garde la priorité).

---

## 3. Ce qui change et où (trace des modifications lot 0)

| Fichier | Changement |
| --- | --- |
| `backend/Dockerfile` | `ARG INSTALL_OCR` + installation épinglée `paddleocr==3.8.0`/`paddlepaddle==3.3.1` quand `true` |
| `docker-compose.yml` | worker : `INSTALL_OCR=true`, `OCR_ENGINE=${OCR_ENGINE:-PADDLE}`, volume `paddle_models` ; frontend : `8443:443` + montage `./nginx/certs` |
| `frontend/nginx.conf` | server **443 ssl** (mkcert, TLS 1.2/1.3) + `client_max_body_size 21m` (dépôts 20 Mo) |
| `frontend/Dockerfile` | `EXPOSE 80 443` |
| `.env.example` | variantes https des liens e-mail + notice OCR PADDLE |
| `.gitignore` | `nginx/certs/*` (certificats jamais versionnés) |
| `frontend/src/pages/AdminDashboard.jsx` | lot 0c : `niveau` envoyé seulement s'il existe (> 0) + `id_axe` renvoyé — plus d'écrasement du niveau à 0 ni d'effacement de l'axe |
