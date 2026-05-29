FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# `tini` gives us proper signal handling so docker stop is fast and clean.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tini ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# 1) Python deps first (cache-friendly).
COPY requirements.txt .
RUN pip install -r requirements.txt

# 2) Playwright Chromium + all OS dependencies for headless rendering.
#    --with-deps runs apt-get for the libs (libnss3, libatk*, fonts, etc.).
RUN playwright install --with-deps chromium

# 3) Application code.
COPY . .

# Persistent data lives under /app/data (SQLite) and /app/output (xlsx files).
# Both are mounted as volumes by docker-compose so they survive container restarts.
RUN mkdir -p /app/data /app/output \
    && chmod +x docker/entrypoint.sh

ENTRYPOINT ["/usr/bin/tini", "--", "docker/entrypoint.sh"]
CMD ["celery", "-A", "estate_scraper", "worker", "-l", "info", "--concurrency=1"]
