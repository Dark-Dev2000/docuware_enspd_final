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

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
