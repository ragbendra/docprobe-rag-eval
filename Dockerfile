# Deployment image: one container serving the UI and the API. For local development with two
# containers use docker-compose.yml (Dockerfile.api and ui/Dockerfile).
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /srv
ENV DEMO_MODE=true SEED_DEMO=true DATA_DIR=/srv/data EMBEDDER=hash PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY eval eval
COPY docs docs
COPY demo demo
COPY --from=ui /ui/dist ui/dist
# Index the sample documents and load the sample runs now, so a sleeping service wakes quickly.
RUN python -c "from app.api.main import seed; from app.config import Settings; from app.services import Services; seed(Services(Settings()))" \
    && useradd --create-home probe && chown -R probe /srv/data
USER probe
CMD ["sh", "-c", "exec uvicorn app.api.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
