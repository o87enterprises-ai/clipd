"""Universal BYOK inference: one `complete()` for any provider, using the account's own key."""
import base64
import hashlib
import ipaddress
import os
import socket
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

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
        raise ValueError("Your saved AI key can't be read any more. Enter it again in Settings.")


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


def complete(provider: str, model: str, key: str, base_url: str, system: str, text: str,
             images: list[bytes] | None = None) -> str:
    """One prompt (plus optional JPEG images) in, the model's text out. Retries without images
    for models that can't see them."""
    url = check_base_url(provider, base_url)
    images = images or []
    try:
        return _call(provider, model, key, url, system, text, images)
    except Exception as e:
        if images and getattr(e, "status_code", None) in (400, 404, 422):
            return _call(provider, model, key, url, system, text, [])
        raise


def _call(provider, model, key, url, system, text, images) -> str:
    b64 = [base64.b64encode(i).decode() for i in images]
    if provider == "anthropic":
        import anthropic

        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": d}} for d in b64]
        msg = anthropic.Anthropic(api_key=key, timeout=180).messages.create(
            model=model, max_tokens=8000, system=system,
            messages=[{"role": "user", "content": content + [{"type": "text", "text": text}]}])
        return "".join(b.text for b in msg.content if b.type == "text")

    from openai import DefaultHttpxClient, OpenAI

    client = OpenAI(api_key=key or "none", base_url=url or None, timeout=180,
                    http_client=DefaultHttpxClient(follow_redirects=False))
    content = [{"type": "text", "text": text}] + [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{d}"}} for d in b64]
    r = client.chat.completions.create(model=model, messages=[
        {"role": "system", "content": system},
        {"role": "user", "content": content if images else text}])
    return r.choices[0].message.content or ""
