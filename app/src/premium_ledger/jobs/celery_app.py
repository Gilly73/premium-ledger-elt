import os
from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

celery_app = Celery(
    "premium_ledger",
    broker=REDIS_URL,
    backend=None,  # We'll keep state in-memory/Redis only later if needed
)

# No tasks yet; worker should still boot successfully
