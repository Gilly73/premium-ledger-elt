FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Minimal runtime deps for API shell
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --upgrade pip && \
    pip install fastapi uvicorn[standard] pydantic-settings boto3

# Copy app code (also mounted read-only at runtime for fast edits)
COPY app /app

EXPOSE 8000
CMD ["uvicorn", "premium_ledger.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
