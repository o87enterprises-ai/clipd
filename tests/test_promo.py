from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.models import Base, PromoCode
from app.services import auth, promo

SECRET = "x" * 40


@pytest.fixture
def db():
    e = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(e)
    s = sessionmaker(bind=e)()
    yield s
    s.close()


@pytest.fixture(autouse=True)
def hosted(monkeypatch):
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    monkeypatch.setattr(settings, "secret_key", SECRET)
    promo._FAILS.clear()


@pytest.fixture
def client(db, monkeypatch):
    import app.main as m
    monkeypatch.setattr(db, "close", lambda: None)
    for mod in ("app.services.auth", "app.routers.account", "app.routers.auth"):
        monkeypatch.setattr(f"{mod}.SessionLocal", lambda: db)
    return TestClient(m.app)


def user(db, email, **kw):
    return auth.create_user(db, email, "correct horse battery", **kw)


def bearer(a):
    return {"Authorization": f"Bearer {auth.make_token(a.id)}"}


def test_code_is_stored_hashed_and_case_insensitive(db):
    promo.create(db, "Friend-Code-1", "platinum", 1)
    row = db.query(PromoCode).one()
    assert "friend" not in row.code_hash.lower() and row.code_hash == promo.code_hash(" FRIEND-CODE-1 ")


def test_redeem_grants_comped_plan_once(client, db):
    promo.create(db, "Friend-Code-1", "platinum", 1)
    a, b = user(db, "a@x.io"), user(db, "b@x.io")
    r = client.post("/account/promo", json={"code": "friend-code-1"}, headers=bearer(a))
    assert r.status_code == 200 and r.json()["plan"] == "platinum"
    db.refresh(a)
    assert (a.plan, a.comped) == ("platinum", True)
    r2 = client.post("/account/promo", json={"code": "Friend-Code-1"}, headers=bearer(b))  # single use, already taken
    assert r2.status_code == 404
    db.refresh(b)
    assert (b.plan, b.comped) == ("free", False)


def test_wrong_expired_and_blank_codes(client, db):
    promo.create(db, "good-code", "premium", 5, expires_at=datetime.utcnow() - timedelta(days=1))
    a = user(db, "a@x.io")
    for code in ("nope", "good-code", "   "):
        assert client.post("/account/promo", json={"code": code}, headers=bearer(a)).status_code == 404


def test_attempts_are_limited(client, db):
    promo.create(db, "secret-code", "platinum", 1)
    a = user(db, "a@x.io")
    for _ in range(5):
        assert client.post("/account/promo", json={"code": "guess"}, headers=bearer(a)).status_code == 404
    r = client.post("/account/promo", json={"code": "secret-code"}, headers=bearer(a))
    assert r.status_code == 429  # even the right code waits out the lockout


def test_paying_subscriber_must_cancel_first(client, db):
    promo.create(db, "code-1234", "platinum", 1)
    a = user(db, "a@x.io", plan="pro")
    a.plan_status, a.stripe_subscription_id = "active", "sub_1"
    db.commit()
    assert client.post("/account/promo", json={"code": "code-1234"}, headers=bearer(a)).status_code == 409
    assert db.query(PromoCode).one().uses == 0


def test_register_with_promo(client, db):
    promo.create(db, "friend-code", "platinum", 1)
    r = client.post("/auth/register", json={"email": "f@x.io", "password": "long enough pw", "promo": "friend-code"})
    assert r.status_code == 200 and r.json()["account"]["plan"] == "platinum" and r.json()["account"]["comped"]
    bad = client.post("/auth/register", json={"email": "g@x.io", "password": "long enough pw", "promo": "wrong"})
    assert bad.status_code == 404
    assert client.post("/auth/login", json={"email": "g@x.io", "password": "long enough pw"}).status_code == 401  # no account made


def test_create_rejects_free_plan_and_short_codes(db):
    for args in (("abcd", "free"), ("ab", "platinum")):
        with pytest.raises(ValueError):
            promo.create(db, *args)
