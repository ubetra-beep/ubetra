FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UBETRA_ALLOW_PUBLIC_REGISTER=false \
    UBETRA_MFA_REQUIRED=true

COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY backend ./backend
COPY frontend ./frontend
COPY wiki ./wiki
COPY userscripts ./userscripts
COPY plugins ./plugins
COPY scripts ./scripts
COPY VERSION ./VERSION

RUN mkdir -p /app/backend/data /app/backend/data/redgifs

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
