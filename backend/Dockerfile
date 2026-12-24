# Image des services `backend` et `worker` du docker-compose (GED ENSPD)
FROM python:3.12-slim

# libmagic1 : requis par python-magic (Jalon 2)
RUN apt-get update \
    && apt-get install -y --no-install-recommends libmagic1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

# Deps + package `app` installes depuis pyproject.toml (pwdlib[argon2], PAS de passlib)
COPY backend/ /app/backend/
RUN pip install --no-cache-dir .

# Lot 0a (refonte-ui) : extras OCR REELS installe UNIQUEMENT dans l'image du worker.
# Le docker-compose passe --build-arg INSTALL_OCR=true au service `worker` ; le service
# `backend` construit SANS l'argument (false par defaut) et reste leger.
# Versions EPINGLES (exigence soutenance) : paddleocr==3.8.0 + paddlepaddle==3.3.1.
# Le premier chargement du moteur telecharge les modeles PP-OCRv5 (mobiles) dans
# /root/.paddlex — en compose ce chemin est un volume nomme `paddle_models` :
# modeles telecharges UNE fois (voir docs/demo_telephone_https.md), conserves
# entre les redemarrages, jamais re-telecharges pendant la demo.
ARG INSTALL_OCR=false
RUN if [ "$INSTALL_OCR" = "true" ]; then \
        pip install --no-cache-dir "paddleocr==3.8.0" "paddlepaddle==3.3.1"; \
    fi

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
