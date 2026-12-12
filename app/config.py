from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/clipd"
    redis_url: str = "redis://localhost:6379/0"
    openai_api_key: str = ""
    youtube_client_secrets_file: str = "./secrets/youtube_client.json"
    youtube_token_file: str = "./secrets/youtube_token.json"
    media_root: str = "./media"


settings = Settings()
