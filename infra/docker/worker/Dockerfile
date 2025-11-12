FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --upgrade pip && \
    pip install celery redis pydantic-settings boto3

# Copy app code (also mounted read-only at runtime)
COPY app /app

# Boot a no-op Celery worker to prove wiring; tasks will come later
CMD ["bash", "-lc", "celery -A premium_ledger.jobs.celery_app worker -l info --concurrency=${CELERY_CONCURRENCY:-2}"]
