from fastapi import FastAPI
from .middleware import with_request_id
from ..common.settings import settings

app = FastAPI(title="Premium Ledger ELT", version="0.1.0")

# Minimal middleware for correlation; expands later
app.middleware("http")(with_request_id)

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": settings.SERVICE_NAME,
        "env": settings.ENV,
    }
