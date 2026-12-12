import os

from app.config import settings


class MissingKeyError(RuntimeError):
    pass


def get_api_key() -> str:
    """Hosted mode always uses our key. Self-host uses the user's own."""
    if settings.clipd_mode == "hosted":
        return settings.youtube_api_key
    if settings.youtube_api_key:
        return settings.youtube_api_key
    if os.path.exists(settings.api_key_file):
        with open(settings.api_key_file, encoding="utf-8") as f:
            return f.read().strip()
    return ""


def save_api_key(key: str):
    os.makedirs(os.path.dirname(settings.api_key_file) or ".", exist_ok=True)
    with open(settings.api_key_file, "w", encoding="utf-8") as f:
        f.write(key.strip())


def can_publish() -> bool:
    return os.path.exists(settings.youtube_token_file)


def needs_key() -> bool:
    return not get_api_key() and not can_publish()
