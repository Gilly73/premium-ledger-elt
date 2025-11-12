from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    API_KEY: str = "change-me"
    LOG_LEVEL: str = "INFO"
    ENV: str = "local"
    SERVICE_NAME: str = "premium-ledger-elt"

    # Infra
    REDIS_URL: str = "redis://redis:6379/0"

    # S3/MinIO (not used yet in Step 2)
    S3_ENDPOINT: str = "http://minio:9000"
    S3_REGION: str = "us-east-1"
    S3_BUCKET_BRONZE: str = "bronze"
    S3_BUCKET_SILVER: str = "silver"
    S3_BUCKET_GOLD: str = "gold"

    class Config:
        env_file = ".env"


settings = Settings()
