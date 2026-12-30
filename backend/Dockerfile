# Production image for the spendlens API (used by Render; also runs anywhere Docker does).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

ENV ENV=production
EXPOSE 8000
# Render sets $PORT. uvicorn does NOT rewrite the client address from X-Forwarded-For: with
# --forwarded-allow-ips='*' it took the left-most, client-controlled entry, so anyone could fake their IP.
# app/ratelimit.py reads only the entry Render appends (TRUSTED_PROXY_HOPS, 1 in production).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers --no-access-log"]
