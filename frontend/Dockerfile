# Image du service `frontend` du docker-compose (GED ENSPD).
# Build multi-stage : Vite produit le dist statique (node:20-alpine), nginx le sert
# avec la reecriture SPA et le proxy /api vers le backend du reseau compose.
FROM node:20-alpine AS build

WORKDIR /app/frontend
# Deps d'abord : la couche Docker est reutilisee tant que package-lock.json ne change pas
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# VITE_API_BASE_URL=/api (relatif) : les appels du navigateur passent par nginx -> backend
RUN npm run build

FROM nginx:1.27-alpine

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html

# Lot 0b (refonte-ui) : + 443 — HTTPS mkcert pour la caméra du téléphone
# (certificats montés par docker-compose dans /etc/nginx/certs ; voir nginx.conf
# et docs/demo_telephone_https.md).
EXPOSE 80 443
