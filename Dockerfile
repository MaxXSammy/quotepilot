FROM node:26-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    QP_DATABASE_URL=sqlite:////data/quotepilot.db \
    QP_STATIC_DIR=/srv/static \
    QP_SAMPLE_DATA_DIR=/srv/sampledata
WORKDIR /srv
COPY backend/pyproject.toml backend/constraints.txt backend/alembic.ini ./
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY sampledata ./sampledata
RUN pip install --no-cache-dir -c constraints.txt . \
    && useradd --system --uid 10001 app \
    && mkdir /data && chown app /data
COPY --from=frontend /build/dist ./static
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
CMD ["sh", "-c", "python -m alembic upgrade head && exec python -m uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000"]
