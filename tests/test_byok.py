"""Strict BYOK: every model call uses the account's own keys. No network."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as m
from app.config import settings
from app.models import AIKey, Base, Job, SourceVideo
from app.services import auth, highlight, llm


def cfg(provider, key):
    return {"provider": provider, "model": "m", "key": key, "base_url": ""}


def test_the_server_has_no_inference_key_of_its_own():
    assert not {"openai_api_key", "llm_base_url", "llm_model", "whisper_model"} & set(type(settings).model_fields)


def test_a_rate_limited_provider_falls_through_to_the_next(monkeypatch):
    def call(c, *_):
        if c["provider"] == "groq":
            raise RuntimeError("429 rate limit for key gsk-secret")
        return "from " + c["provider"]

    monkeypatch.setattr(llm, "_call", call)
    assert llm.complete([cfg("groq", "gsk-secret"), cfg("openrouter", "k2")], "s", "t") == "from openrouter"
    with pytest.raises(llm.AIError) as e:
        llm.complete([cfg("groq", "gsk-secret")], "s", "t")
    assert "429" in str(e.value) and "gsk-secret" not in str(e.value)
    with pytest.raises(llm.AIError):
        llm.complete([], "s", "t")


def test_a_dead_key_is_an_error_not_an_empty_result(monkeypatch):
    words = {"words": [{"word": "hi", "start": 0.0, "end": 30.0}]}
    monkeypatch.setattr(llm, "_call", lambda *a: (_ for _ in ()).throw(RuntimeError("401 bad key")))
    with pytest.raises(llm.AIError):
        highlight.find_highlights(words, [cfg("groq", "k")])
    monkeypatch.setattr(llm, "_call", lambda *a: 'ok {"start": 1, "end": 25, "score": 8, "reason": "r"}')
    assert highlight.find_highlights(words, [cfg("groq", "k")])[0]["score"] == 8


def test_analyze_needs_both_keys(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    for mod in ("app.services.auth", "app.routers.discover", "app.routers.account"):
        monkeypatch.setattr(f"{mod}.SessionLocal", session)
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    monkeypatch.setattr(settings, "secret_key", "x" * 40)
    db = session()
    a = auth.create_user(db, "a@x.co", "correct horse battery")
    src = SourceVideo(youtube_id="vid1", duration_sec=60)
    db.add(src)
    db.commit()
    h = {"Authorization": f"Bearer {auth.make_token(a.id)}"}
    client = TestClient(m.app)
    analyze = lambda: client.post(f"/sources/{src.id}/analyze", headers=h)

    r = analyze()
    assert r.status_code == 409 and r.json()["detail"]["code"] == "need_key" and db.query(Job).count() == 0
    client.put("/account/ai", headers=h, json={"purpose": "llm", "provider": "groq", "model": "m", "api_key": "k1"})
    assert "speech" in analyze().json()["detail"]["message"]
    bad = client.put("/account/ai", headers=h, json={"purpose": "speech", "provider": "anthropic", "api_key": "k"})
    assert bad.status_code == 422
    r = client.put("/account/ai", headers=h, json={"purpose": "speech", "provider": "groq", "api_key": "k2"})
    assert r.json()["saved"][1]["model"] == "whisper-large-v3-turbo"
    assert analyze().json()["status"] == "queued"
    b = auth.create_user(db, "b@x.co", "correct horse battery")
    other = {"Authorization": f"Bearer {auth.make_token(b.id)}"}
    mine = r.json()["saved"][0]["id"]
    client.delete(f"/account/ai/{mine}", headers=other)
    assert db.query(AIKey).count() == 2  # nobody can delete another account's key
