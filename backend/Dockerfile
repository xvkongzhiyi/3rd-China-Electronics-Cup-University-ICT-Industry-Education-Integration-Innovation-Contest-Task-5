FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libarchive13 curl ca-certificates nodejs npm antiword catdoc && rm -rf /var/lib/apt/lists/*
RUN npm install -g @openai/codex@0.153.2
COPY pyproject.toml ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
RUN pip install --no-cache-dir '.[cloud-ocr]'
RUN mkdir -p /app/data
ENV DATABASE_URL=sqlite:////app/data/app.db UPLOAD_DIR=/app/data/uploads CACHE_DIR=/app/data/cache
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live')"
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
