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

    # Hosted auth: signs login tokens. Required (long random string) when CLIPD_MODE=hosted.
    secret_key: str = ""
    allow_signup: bool = True
    token_days: int = 14
    app_url: str = "http://localhost:3000"  # dashboard origin, used for Stripe redirects

    # YouTube quota protection (search.list = 100 units, default project quota = 10,000/day).
    search_cache_hours: int = 24
    yt_daily_unit_budget: int = 9000   # stop fresh searches past this many units a day, all accounts
    search_burst_per_minute: int = 10  # per account, cache hits included

    # Stripe (create prices with `python -m scripts.stripe_setup`).
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_pro: str = ""
    stripe_price_premium: str = ""
    stripe_price_platinum: str = ""


settings = Settings()
