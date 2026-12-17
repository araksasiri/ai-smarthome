FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8095

WORKDIR /app

# Install minimal runtime libs for Pillow/QR processing
RUN apt-get update && apt-get install -y --no-install-recommends \
    libjpeg62-turbo \
    zlib1g \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app

# Run as non-root user for container security
RUN useradd -m -u 1000 appuser && mkdir -p /app/data/uploads && chown -R appuser:appuser /app
USER appuser

EXPOSE 8095

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8095} --proxy-headers --forwarded-allow-ips='*'"]
