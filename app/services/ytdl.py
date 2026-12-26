"""Shared yt-dlp options and error handling.

YouTube answers "Sign in to confirm you're not a bot" to datacenter IPs (Cloud Run included). Three
optional, independent levers fight that, all configured through the environment:

  YTDLP_COOKIES       contents of a Netscape cookies.txt exported from a *throwaway* Google account
  YTDLP_COOKIES_FILE  or a path to such a file (e.g. a mounted Secret Manager secret)
  YTDLP_PROXY         e.g. http://user:pass@host:port (a residential/rotating proxy)

The PO-token provider plugin (bgutil) is baked into the Docker image and needs no setting here.
"""
import os
import shutil
import tempfile

from app.config import settings

_cookie_path: str | None = None


def _cookies() -> str | None:
    """A private, writable copy of the cookies (yt-dlp rewrites its cookie file, and secret mounts are read-only)."""
    global _cookie_path
    if _cookie_path and os.path.exists(_cookie_path):
        return _cookie_path
    fd, path = tempfile.mkstemp(prefix="ytdlp-cookies-", suffix=".txt")
    os.close(fd)
    os.chmod(path, 0o600)
    if settings.ytdlp_cookies.strip():
        with open(path, "w", encoding="utf-8") as f:
            f.write(settings.ytdlp_cookies.strip() + "\n")
    elif settings.ytdlp_cookies_file and os.path.isfile(settings.ytdlp_cookies_file):
        shutil.copyfile(settings.ytdlp_cookies_file, path)
    else:
        os.remove(path)
        return None
    _cookie_path = path
    return path


def base_opts(**extra) -> dict:
    """Options every yt-dlp call shares: quiet, retries, and cookies/proxy when configured."""
    opts: dict = {"quiet": True, "no_warnings": True, "retries": 3, "extractor_retries": 2, "socket_timeout": 30,
                  "js_runtimes": {"node": {}}}  # solves YouTube's JS challenges (node is in the image); ignored if unsupported
    cookies = _cookies()
    if cookies:
        opts["cookiefile"] = cookies
    if settings.ytdlp_proxy:
        opts["proxy"] = settings.ytdlp_proxy
    opts.update(extra)
    return opts


def cookies_configured() -> bool:
    return bool(settings.ytdlp_cookies.strip() or (settings.ytdlp_cookies_file and os.path.isfile(settings.ytdlp_cookies_file)))


# (substring in the raw error, message shown to the user), first match wins
_FRIENDLY = [
    ("not a bot", "YouTube is blocking our servers for this video right now. We're working on it; try again later."),
    ("confirm your age", "This video is age-restricted, so it can't be clipped."),
    ("sign in to confirm", "YouTube is blocking our servers for this video right now. We're working on it; try again later."),
    ("private video", "This video is private, so it can't be clipped."),
    ("members-only", "This video is for channel members only, so it can't be clipped."),
    ("age-restricted", "This video is age-restricted, so it can't be clipped."),
    ("video unavailable", "This video is unavailable (removed or blocked in our region)."),
    ("not available", "This video isn't available to us (removed or region-blocked)."),
    ("copyright", "This video is blocked for copyright reasons."),
    ("live event", "This is a live stream; wait until it has ended."),
    ("premieres in", "This video hasn't premiered yet."),
    ("http error 429", "YouTube is rate-limiting us. Try again in a few minutes."),
    ("too many requests", "YouTube is rate-limiting us. Try again in a few minutes."),
    ("timed out", "The download timed out. Try again."),
    ("whisper", "Transcription failed. Try again in a few minutes."),
    ("rate limit", "Our transcription service is busy. Try again in a few minutes."),
]


class Friendly(RuntimeError):
    """An error whose message is already meant for the user."""


def friendly_error(err: object) -> str:
    """Short plain-language version of a download/transcription failure (the raw text stays in the logs)."""
    if isinstance(err, Friendly):
        return str(err)[:500]
    raw = str(err)
    low = raw.lower()
    for needle, msg in _FRIENDLY:
        if needle in low:
            return msg
    return "Something went wrong while processing this video. Try again, or pick a different one."
