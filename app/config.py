from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/clipd"
    redis_url: str = "redis://localhost:6379/0"
    openai_api_key: str = ""   # any OpenAI-compatible key; Groq has a free tier
    llm_base_url: str = ""     # e.g. https://api.groq.com/openai/v1 (empty = OpenAI)
    whisper_model: str = "whisper-1"
    llm_model: str = "gpt-4o-mini"
    ytdlp_cookies: str = ""        # Netscape cookies.txt contents from a throwaway Google account (see services/ytdl.py)
    ytdlp_cookies_file: str = ""   # or a path to that file
    ytdlp_proxy: str = ""          # optional proxy for yt-dlp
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

    # Hosted compute guard. Cloud Run's free tier is 180k vCPU-seconds a month; with 2 vCPUs that is
    # 90k seconds of wall time. Stop taking jobs at about two thirds, leaving room for web requests.
    monthly_compute_budget_s: int = 60000
    max_account_budget_share: float = 0.25  # no single account may use more than this share
    max_parallel_jobs: int = 1
    queue_aging_minutes: int = 30           # a waiting job gains one tier of priority per this long
    stale_job_minutes: int = 25             # a "running" job older than this is marked failed
    cron_secret: str = ""                   # shared secret for POST /internal/tick (Cloud Scheduler)

    # Stripe (create prices with `python -m scripts.stripe_setup`).
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_pro: str = ""
    stripe_price_premium: str = ""
    stripe_price_platinum: str = ""


settings = Settings()
