"""Per-account "Connect YouTube": Google OAuth, then uploads go to that user's own channel."""
from urllib.parse import urlencode

import requests
from cryptography.fernet import InvalidToken
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings
from app.models import YouTubeLink
from app.services import keys, llm

UPLOAD = "https://www.googleapis.com/auth/youtube.upload"
SCOPES = f"{UPLOAD} https://www.googleapis.com/auth/youtube.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def configured() -> bool:
    return bool(settings.google_client_id and settings.google_client_secret)


def redirect_uri() -> str:
    return settings.app_url.rstrip("/") + "/app/settings/"


def consent_url(account_id: str) -> str:
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": settings.google_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent",
        "state": llm.encrypt(f"yt-state:{account_id}")})


def _state_is_for(state: str, account_id: str) -> bool:
    try:
        return llm._fernet().decrypt(state.encode(), ttl=600).decode() == f"yt-state:{account_id}"
    except InvalidToken:
        return False


def _credentials(refresh_token: str | None, token: str | None = None) -> Credentials:
    return Credentials(token=token, refresh_token=refresh_token, token_uri=TOKEN_URL,
                       client_id=settings.google_client_id, client_secret=settings.google_client_secret)


def _channel(creds: Credentials) -> dict | None:
    items = build("youtube", "v3", credentials=creds, cache_discovery=False).channels().list(
        part="snippet", mine=True).execute().get("items")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]} if items else None


def finish(db, account_id: str, code: str, state: str) -> YouTubeLink:
    """Called by the signed-in dashboard after Google redirects back. The state must have been issued
    to this same account, so nobody can trick another user into linking a channel to their login."""
    if not _state_is_for(state, account_id):
        raise ValueError("That sign-in link expired or belongs to another account. Try again.")
    r = requests.post(TOKEN_URL, timeout=30, data={
        "code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
        "redirect_uri": redirect_uri(), "grant_type": "authorization_code"})
    data = r.json() if r.ok else {}
    if not data.get("refresh_token"):
        raise ValueError("Google didn't complete the sign-in. Try connecting again.")
    if UPLOAD not in data.get("scope", "").split():
        raise ValueError("Upload permission wasn't granted. Connect again and tick every box.")
    channel = _channel(_credentials(data["refresh_token"], data["access_token"]))
    if not channel:
        raise ValueError("That Google account has no YouTube channel.")
    link = db.get(YouTubeLink, account_id) or YouTubeLink(account_id=account_id)
    link.channel_id, link.channel_title = channel["id"], channel["title"]
    link.token_enc = llm.encrypt(data["refresh_token"])
    db.add(link)
    db.commit()
    return link


def disconnect(db, account_id: str):
    link = db.get(YouTubeLink, account_id)
    if not link:
        return
    try:
        requests.post("https://oauth2.googleapis.com/revoke", timeout=15,
                      data={"token": llm.decrypt(link.token_enc)})
    except (requests.RequestException, ValueError):
        pass  # forgetting our copy matters more than Google's answer
    db.delete(link)
    db.commit()


def credentials_for(db, account_id: str) -> Credentials | None:
    """The account's own channel. Self-host also accepts the token from scripts/youtube_auth."""
    link = db.get(YouTubeLink, account_id)
    if link:
        return _credentials(llm.decrypt(link.token_enc))
    if settings.clipd_mode != "hosted" and keys.can_publish():
        return Credentials.from_authorized_user_file(settings.youtube_token_file)
    return None
