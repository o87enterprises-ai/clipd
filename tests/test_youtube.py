"""Connect YouTube: each account posts only to its own channel. No network."""
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.models import Base, YouTubeLink
from app.services import llm, yt_oauth


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    monkeypatch.setattr(settings, "clipd_dry_run", False)  # a local .env may turn it on
    monkeypatch.setattr(settings, "secret_key", "x" * 40)
    monkeypatch.setattr(settings, "google_client_id", "cid")
    monkeypatch.setattr(settings, "google_client_secret", "secret")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine)()
    yield s
    s.close()


def google(monkeypatch, scope=yt_oauth.UPLOAD):
    reply = type("R", (), {"ok": True, "json": lambda self: {
        "refresh_token": "refresh-123", "access_token": "a", "scope": scope}})()
    monkeypatch.setattr(yt_oauth.requests, "post", lambda *a, **k: reply)
    monkeypatch.setattr(yt_oauth, "_channel", lambda c: {"id": "UC1", "title": "Mine"})


def state_for(account_id):
    return parse_qs(urlparse(yt_oauth.consent_url(account_id)).query)["state"][0]


def test_connect_stores_an_encrypted_token_for_that_account_only(db, monkeypatch):
    google(monkeypatch)
    yt_oauth.finish(db, "alice", "code", state_for("alice"))
    link = db.get(YouTubeLink, "alice")
    assert link.channel_title == "Mine" and "refresh-123" not in link.token_enc
    assert yt_oauth.credentials_for(db, "alice").refresh_token == "refresh-123"
    assert yt_oauth.credentials_for(db, "bob") is None


def test_a_sign_in_link_only_works_for_the_account_that_asked(db, monkeypatch):
    google(monkeypatch)
    for state in (state_for("attacker"), "junk", llm.encrypt("alice")):
        with pytest.raises(ValueError):
            yt_oauth.finish(db, "alice", "code", state)
    assert db.query(YouTubeLink).count() == 0


def test_missing_upload_permission_is_refused(db, monkeypatch):
    google(monkeypatch, scope="https://www.googleapis.com/auth/youtube.readonly")
    with pytest.raises(ValueError):
        yt_oauth.finish(db, "alice", "code", state_for("alice"))


def test_you_cannot_post_someone_elses_clip_or_reel(db, monkeypatch):
    from fastapi.testclient import TestClient

    import app.main as m
    from app.models import Clip, Reel, UsageEvent
    from app.services import auth

    session = sessionmaker(bind=db.get_bind())
    for mod in ("app.services.auth", "app.routers.publish", "app.routers.reels"):
        monkeypatch.setattr(f"{mod}.SessionLocal", session)
    a = auth.create_user(db, "a@x.co", "correct horse battery")
    b = auth.create_user(db, "b@x.co", "correct horse battery")
    clip = Clip(start_sec=0, end_sec=20, status="generated", file_path=__file__)
    reel = Reel(account_id=a.id, title="r", status="done", file_path=__file__, options={})
    db.add_all([clip, reel])
    db.commit()
    db.add(UsageEvent(account_id=a.id, clip_id=str(clip.id)))
    db.commit()
    client = TestClient(m.app)
    hb = {"Authorization": f"Bearer {auth.make_token(b.id)}"}
    ha = {"Authorization": f"Bearer {auth.make_token(a.id)}"}
    body = {"clip_id": str(clip.id), "title": "t"}
    assert client.post("/publish/approve", headers=hb, json=body).status_code == 404
    assert client.post(f"/reels/{reel.id}/publish", headers=hb, json={}).status_code == 404
    r = client.post(f"/reels/{reel.id}/publish", headers=ha, json={})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "youtube_not_connected"
