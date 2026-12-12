from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/clipd"
    redis_url: str = "redis://localhost:6379/0"
    openai_api_key: str = ""
    youtube_client_secrets_file: str = "./secrets/youtube_client.json"
    youtube_token_file: str = "./secrets/youtube_token.json"
    media_root: str = "./media"

    # selfhost: user supplies their own YouTube keys, no plan limits.
    # hosted:   our keys (YOUTUBE_API_KEY + OAuth), subscription quotas enforced.
    clipd_mode: str = "selfhost"
    youtube_api_key: str = ""
    api_key_file: str = "./secrets/youtube_api_key.txt"
    # Run Celery tasks inline (no Redis needed). For local dev / demos.
    clipd_eager: bool = False
    # Skip the real YouTube upload and return a fake id (UI/flow testing only).
    clipd_dry_run: bool = False


settings = Settings()
