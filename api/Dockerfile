# syntax=docker/dockerfile:1.7

# ---------- base : socle commun (utilisateur non-root, variables Python) ----------
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src
RUN useradd --create-home --uid 1000 appuser
WORKDIR /app

# ---------- builder : installe les dépendances (jeté après le build) ----------
FROM base AS builder
COPY api/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --prefix=/install -r requirements.txt

# ---------- dev : rechargement automatique + tests (cible du compose.override.yml) ----------
FROM base AS dev
COPY --from=builder /install /usr/local
COPY api/requirements-dev.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements-dev.txt
COPY --chown=appuser:appuser data/clean/echantillon_france.csv ./data/clean/
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser tests/api ./tests/api
USER 1000:1000
EXPOSE 8000
CMD ["uvicorn", "nutriscope_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/app/src"]

# ---------- test : fait échouer le build si les tests échouent ----------
FROM dev AS test
RUN pytest -q -p no:cacheprovider tests/api

# ---------- runner : image de production, minimale ----------
FROM base AS runner
COPY --from=builder /install /usr/local
COPY --chown=appuser:appuser data/clean/echantillon_france.csv ./data/clean/
COPY --chown=appuser:appuser src ./src
USER 1000:1000
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health/live', timeout=2)"]
CMD ["uvicorn", "nutriscope_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
