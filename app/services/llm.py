"""Strict BYOK inference: every model call uses the account's own keys. The server has none."""
import base64
import hashlib
import ipaddress
import os
import socket
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from app.config import settings
from app.models import AIKey
from app.services.ytdl import Friendly

# None = the SDK's own default endpoint. Everything except anthropic speaks the OpenAI chat format.
PROVIDERS = {
    "anthropic": None,
    "openai": None,
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "xai": "https://api.x.ai/v1",
    "together": "https://api.together.xyz/v1",
    "ollama": "http://localhost:11434/v1",  # self-host only
    "custom": "",
}

# Speech-to-text with word timestamps in the OpenAI format: provider -> model ("" = user's choice).
SPEECH = {"groq": "whisper-large-v3-turbo", "openai": "whisper-1", "custom": ""}


class AIError(Friendly):
    """A provider problem the user can act on. Never contains a key."""


def redact(err: object, key: str) -> str:
    text = str(err)
    return (text.replace(key, "***") if key else text)[:200]


def load(db, account_id: str) -> tuple[list[dict], dict | None]:
    """(scoring configs in fallback order, speech config or None), keys decrypted."""
    models, speech = [], None
    for row in db.query(AIKey).filter_by(account_id=account_id).order_by(AIKey.id):
        cfg = {"provider": row.provider, "model": row.model, "base_url": row.base_url or "",
               "key": decrypt(row.key_enc) if row.key_enc else ""}
        if row.purpose == "speech":
            speech = cfg
        else:
            models.append(cfg)
    return models, speech


def require(db, account_id: str):
    """Refuse up front when an analysis couldn't run."""
    have = {row.purpose for row in db.query(AIKey).filter_by(account_id=account_id)}
    missing = [name for purpose, name in (("speech", "a speech key"), ("llm", "a scoring key")) if purpose not in have]
    if missing:
        raise HTTPException(409, {"code": "need_key", "message":
            f"Add {' and '.join(missing)} under Settings first. Free options are linked there."})


def _fernet() -> Fernet:
    secret = settings.secret_key
    if not secret:  # self-host without SECRET_KEY: keep a random one on disk
        path = os.path.join(os.path.dirname(settings.api_key_file) or ".", "llm_secret")
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(Fernet.generate_key().decode())
        with open(path, encoding="utf-8") as f:
            secret = f.read()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"llm:" + secret.encode()).digest()))


def encrypt(key: str) -> str:
    return _fernet().encrypt(key.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise AIError("Your saved AI key can't be read any more. Enter it again in Settings.")


def check_base_url(provider: str, base_url: str) -> str:
    """The URL to call. Hosted servers must not be pointed at their own network."""
    if provider not in PROVIDERS:
        raise ValueError("Unknown provider.")
    hosted = settings.clipd_mode == "hosted"
    if hosted and provider == "ollama":
        raise ValueError("Ollama only works on a self-hosted install.")
    if provider != "custom":
        return PROVIDERS[provider] or ""
    url = urlparse(base_url)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise ValueError("Enter a full base URL, such as https://host/v1")
    if hosted:
        try:
            ips = {i[4][0] for i in socket.getaddrinfo(url.hostname, url.port or 443)}
        except OSError:
            raise ValueError("That host can't be found.")
        if url.scheme != "https" or not all(ipaddress.ip_address(ip).is_global for ip in ips):
            raise ValueError("The base URL must be a public https address.")
    return base_url


def complete(configs: list[dict], system: str, text: str, images: list[bytes] | None = None) -> str:
    """One prompt (plus optional JPEG images) in, the model's text out. Tries each of the account's
    providers in order, so a rate limit on one falls through to the next."""
    errors = []
    for i, cfg in enumerate(configs):
        retries = 2 if i == len(configs) - 1 else 0  # only wait out a limit when nothing is left to try
        try:
            url = check_base_url(cfg["provider"], cfg["base_url"])
            try:
                return _call(cfg, url, system, text, images or [], retries)
            except Exception as e:  # retry without images for models that can't see them
                if images and getattr(e, "status_code", None) in (400, 404, 422):
                    return _call(cfg, url, system, text, [], retries)
                raise
        except Exception as e:
            errors.append(f"{cfg['provider']}: {redact(e, cfg['key'])}")
    if not errors:
        raise AIError("Add a scoring key under Settings.")
    raise AIError("Your AI provider failed. " + "; ".join(errors))


def openai_client(key: str, url: str, retries: int = 2):
    from openai import DefaultHttpxClient, OpenAI

    return OpenAI(api_key=key or "none", base_url=url or None, timeout=180, max_retries=retries,
                  http_client=DefaultHttpxClient(follow_redirects=False))


def _call(cfg, url, system, text, images, retries) -> str:
    b64 = [base64.b64encode(i).decode() for i in images]
    if cfg["provider"] == "anthropic":
        import anthropic

        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": d}} for d in b64]
        client = anthropic.Anthropic(api_key=cfg["key"], timeout=180, max_retries=retries)
        msg = client.messages.create(model=cfg["model"], max_tokens=8000, system=system,
                                     messages=[{"role": "user", "content": content + [{"type": "text", "text": text}]}])
        return "".join(b.text for b in msg.content if b.type == "text")

    content = [{"type": "text", "text": text}] + [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{d}"}} for d in b64]
    r = openai_client(cfg["key"], url, retries).chat.completions.create(model=cfg["model"], messages=[
        {"role": "system", "content": system},
        {"role": "user", "content": content if images else text}])
    return r.choices[0].message.content or ""
