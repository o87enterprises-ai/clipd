import os

import pytest

from app.config import settings
from app.services import ytdl


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(settings, "ytdlp_cookies", "")
    monkeypatch.setattr(settings, "ytdlp_cookies_file", "")
    monkeypatch.setattr(settings, "ytdlp_proxy", "")
    monkeypatch.setattr(ytdl, "_cookie_path", None)


def test_no_cookies_or_proxy_by_default():
    o = ytdl.base_opts()
    assert "cookiefile" not in o and "proxy" not in o and o["quiet"] and not ytdl.cookies_configured()


def test_cookie_contents_go_to_a_private_temp_file(monkeypatch):
    monkeypatch.setattr(settings, "ytdlp_cookies", "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc")
    o = ytdl.base_opts()
    assert ytdl.cookies_configured() and os.path.isfile(o["cookiefile"])
    assert "SID" in open(o["cookiefile"]).read()
    assert ytdl.base_opts()["cookiefile"] == o["cookiefile"]  # reused, not rewritten per call
    os.remove(o["cookiefile"])


def test_cookie_file_is_copied_so_readonly_mounts_work(monkeypatch, tmp_path):
    src = tmp_path / "cookies.txt"
    src.write_text("# Netscape HTTP Cookie File\n")
    monkeypatch.setattr(settings, "ytdlp_cookies_file", str(src))
    o = ytdl.base_opts()
    assert o["cookiefile"] != str(src) and os.path.isfile(o["cookiefile"])
    os.remove(o["cookiefile"])


def test_proxy_and_overrides(monkeypatch):
    monkeypatch.setattr(settings, "ytdlp_proxy", "http://u:p@proxy:8080")
    o = ytdl.base_opts(format="bestaudio", quiet=False)
    assert o["proxy"] == "http://u:p@proxy:8080" and o["format"] == "bestaudio" and o["quiet"] is False


@pytest.mark.parametrize("raw,needle", [
    ("ERROR: [youtube] abc: Sign in to confirm you're not a bot. Use --cookies", "blocking our servers"),
    ("ERROR: Sign in to confirm your age. This video may be inappropriate", "age-restricted"),
    ("ERROR: Private video. Sign in if you've been granted access", "private"),
    ("ERROR: Video unavailable", "unavailable"),
    ("HTTP Error 429: Too Many Requests", "rate-limiting"),
    ("something nobody has seen before", "Something went wrong"),
])
def test_friendly_errors(raw, needle):
    msg = ytdl.friendly_error(Exception(raw))
    assert needle in msg and "yt-dlp" not in msg and "--cookies" not in msg


def test_age_rule_does_not_match_ordinary_words():
    assert "age-restricted" not in ytdl.friendly_error("storage message image manager")
