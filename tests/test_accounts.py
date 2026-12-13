"""Accounts, search cache and limits, Stripe webhook. No network, no Stripe keys needed."""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.models import Account, Base, SearchCache, SearchLog
from app.services import auth, billing, plans, search_guard

SECRET = "x" * 40


@pytest.fixture
def db():
    e = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(e)
    s = sessionmaker(bind=e)()
    yield s
    s.close()


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    monkeypatch.setattr(settings, "secret_key", SECRET)
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test")
    for p in ("pro", "premium", "platinum"):
        monkeypatch.setattr(settings, f"stripe_price_{p}", f"price_{p}")


def user(db, email="a@b.co", plan="free", **kw):
    return auth.create_user(db, email, "correct horse battery", plan=plan, **kw)


# ---- plans & auth -------------------------------------------------------

def test_plan_table():
    assert {k: (v["limit"], v["window_days"], v["price"]) for k, v in plans.PLANS.items()} == {
        "free": (1, 30, 0), "pro": (2, 7, 2.99), "premium": (6, 7, 7.99), "platinum": (12, 7, 14.99)}
    assert plans.TRIAL_DAYS == 30


def test_password_and_token(hosted):
    h = auth.hash_password("hunter2hunter2")
    assert auth.verify_password("hunter2hunter2", h) and not auth.verify_password("nope", h)
    assert not auth.verify_password("x", None)
    t = auth.make_token("abc")
    assert auth.read_token(t) == "abc"
    assert auth.read_token(t[:-2] + "00") is None
    assert auth.read_token("garbage") is None


def test_expired_token(hosted, monkeypatch):
    monkeypatch.setattr(settings, "token_days", -1)
    assert auth.read_token(auth.make_token("abc")) is None


def test_hosted_requires_secret(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "")
    with pytest.raises(RuntimeError):
        auth.make_token("abc")


def test_create_user_flags(db):
    a = user(db, "boss@x.io", "platinum", comped=True, is_admin=True)
    assert (a.plan, a.comped, a.is_admin) == ("platinum", True, True)
    again = user(db, "BOSS@x.io")  # same email, case-insensitive: updates rather than duplicates
    assert again.id == a.id and db.query(Account).count() == 1


# ---- search cache and rate limits ----------------------------------------

def run_search(db, acct, q="Cats", fn=None, kind="videos"):
    calls = []

    def default():
        calls.append(1)
        return [{"youtube_id": "v1", "title": "t"}]
    out = search_guard.cached_search(db, acct, kind, q, {"order": "viewCount"}, fn or default)
    return out, calls


def test_cache_hit_skips_youtube(db, hosted):
    a = user(db)
    _, c1 = run_search(db, a)
    out, c2 = run_search(db, a)
    assert c1 == [1] and c2 == [] and out[0]["youtube_id"] == "v1"
    assert json.loads(db.query(SearchCache).one().payload)[0]["title"] == "t"  # plain JSON text
    assert db.query(SearchLog).filter(SearchLog.units > 0).count() == 1


def test_cache_expires(db, hosted):
    a = user(db)
    run_search(db, a)
    db.query(SearchCache).update({"created_at": datetime.utcnow() - timedelta(hours=settings.search_cache_hours + 1)})
    db.commit()
    _, calls = run_search(db, a)
    assert calls == [1]
    assert db.query(SearchCache).count() == 1  # replaced, not duplicated


def test_different_filters_are_different_entries(db, hosted):
    a = user(db)
    run_search(db, a)
    search_guard.cached_search(db, a, "videos", "Cats", {"order": "date"}, lambda: [])
    assert db.query(SearchCache).count() == 2


def test_daily_cap_per_plan(db, hosted):
    a = user(db, plan="free")
    cap = plans.PLANS["free"]["searches_per_day"]
    for i in range(cap):
        run_search(db, a, q=f"q{i}")
    with pytest.raises(HTTPException) as e:
        run_search(db, a, q="one more")
    assert e.value.status_code == 429 and e.value.detail["code"] == "search_quota"
    _, calls = run_search(db, a, q="q0")  # cached repeats stay free
    assert calls == []
    a.plan = "platinum"
    db.commit()
    assert run_search(db, a, q="one more")[1] == [1]


def test_cap_is_per_account(db, hosted):
    a, b = user(db, "a@x.co"), user(db, "b@x.co")
    for i in range(plans.PLANS["free"]["searches_per_day"]):
        run_search(db, a, q=f"q{i}")
    assert run_search(db, b, q="fresh")[1] == [1]


def test_global_unit_budget(db, hosted, monkeypatch):
    monkeypatch.setattr(settings, "yt_daily_unit_budget", 150)
    a, b = user(db, "a@x.co", "platinum"), user(db, "b@x.co", "platinum")
    run_search(db, a, q="one")
    with pytest.raises(HTTPException) as e:
        run_search(db, b, q="two")
    assert e.value.detail["code"] == "capacity"


def test_burst_limit_counts_cached_requests(db, hosted, monkeypatch):
    monkeypatch.setattr(settings, "search_burst_per_minute", 3)
    a = user(db)
    for _ in range(3):
        search_guard.start_request(db, a)
    with pytest.raises(HTTPException) as e:
        search_guard.start_request(db, a)
    assert e.value.detail["code"] == "rate_limited" and e.value.headers["Retry-After"] == "60"


def test_selfhost_has_no_limits_but_still_caches(db, monkeypatch):
    monkeypatch.setattr(settings, "clipd_mode", "selfhost")
    a = plans.get_account(db)
    for i in range(30):
        run_search(db, a, q=f"q{i}")
        search_guard.start_request(db, a)
    assert run_search(db, a, q="q0")[1] == []


# ---- billing --------------------------------------------------------------

def sub(account_id="", status="trialing", price="price_premium", customer="cus_1", sid="sub_1", trial=True):
    return {"id": sid, "customer": customer, "status": status, "metadata": {"account_id": account_id},
            "trial_end": int(time.time()) + 86400 * 30 if trial else None,
            "items": {"data": [{"price": {"id": price}}]}}


def test_trial_then_active_then_canceled(db, hosted):
    a = user(db)
    billing.apply_subscription(db, sub(a.id, "trialing", "price_premium"))
    assert (a.plan, a.plan_status) == ("premium", "trialing") and a.trial_end
    billing.apply_subscription(db, sub(a.id, "active", "price_platinum", trial=False))
    assert a.plan == "platinum" and a.trial_end is None
    billing.apply_subscription(db, sub(a.id, "past_due", "price_platinum"))
    assert a.plan == "platinum"  # grace while Stripe retries the card
    billing.apply_subscription(db, sub("", "canceled", "price_platinum"))  # found by customer id
    assert a.plan == "free" and a.plan_status == "canceled"


def test_comped_accounts_are_untouched_by_billing(db, hosted):
    a = user(db, plan="platinum", comped=True)
    billing.apply_subscription(db, sub(a.id, "canceled"))
    assert a.plan == "platinum"


def test_checkout_gives_one_trial_only(db, hosted, monkeypatch):
    seen = {}

    class Sess:
        @staticmethod
        def create(**kw):
            seen.update(kw)
            return {"url": "https://stripe.test/pay"}

    class Cust:
        @staticmethod
        def create(**kw):
            return {"id": "cus_new"}
    fake = type("S", (), {"checkout": type("C", (), {"Session": Sess}), "Customer": Cust})
    monkeypatch.setattr(billing, "_stripe", lambda: fake)
    a = user(db)
    assert billing.checkout_url(db, a, "pro") == "https://stripe.test/pay"
    assert seen["subscription_data"]["trial_period_days"] == 30 and seen["line_items"][0]["price"] == "price_pro"
    assert seen["subscription_data"]["metadata"]["account_id"] == a.id
    a.stripe_subscription_id, a.plan_status = "sub_old", "canceled"  # resubscribing: no second free month
    billing.checkout_url(db, a, "pro")
    assert "trial_period_days" not in seen["subscription_data"]
    a.plan_status = "active"
    with pytest.raises(HTTPException) as e:
        billing.checkout_url(db, a, "pro")
    assert e.value.status_code == 409
    c = user(db, "c@x.co", plan="platinum", comped=True)
    with pytest.raises(HTTPException):
        billing.checkout_url(db, c, "pro")
    with pytest.raises(HTTPException):
        billing.checkout_url(db, a, "free")


def test_billing_off_without_stripe_config(db, monkeypatch):
    monkeypatch.setattr(settings, "stripe_secret_key", "")
    with pytest.raises(HTTPException) as e:
        billing.checkout_url(db, user(db), "pro")
    assert e.value.status_code == 503


# ---- HTTP layer ------------------------------------------------------------

@pytest.fixture
def client(db, hosted, monkeypatch):
    import app.main as m
    factory = lambda: db  # noqa: E731  (shared in-memory session; routers call .close(), which is a no-op here)
    monkeypatch.setattr(db, "close", lambda: None)
    for mod in ("app.services.auth", "app.routers.auth", "app.routers.billing", "app.routers.account",
                "app.routers.discover", "app.routers.admin", "app.routers.clips"):
        monkeypatch.setattr(f"{mod}.SessionLocal", factory)
    return TestClient(m.app)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_register_login_me(client):
    r = client.post("/auth/register", json={"email": "New@User.io", "password": "a long enough pass"})
    assert r.status_code == 200 and r.json()["account"]["plan"] == "free"
    tok = r.json()["token"]
    assert client.get("/auth/me", headers=bearer(tok)).json()["email"] == "new@user.io"
    assert client.post("/auth/register", json={"email": "new@user.io", "password": "a long enough pass"}).status_code == 409
    assert client.post("/auth/register", json={"email": "bad", "password": "a long enough pass"}).status_code == 422
    assert client.post("/auth/register", json={"email": "b@b.io", "password": "short"}).status_code == 422
    assert client.post("/auth/login", json={"email": "new@user.io", "password": "wrong password!"}).status_code == 401
    assert client.post("/auth/login", json={"email": "new@user.io", "password": "a long enough pass"}).status_code == 200


def test_login_lockout(client):
    for _ in range(8):
        client.post("/auth/login", json={"email": "lock@x.io", "password": "wrong password!"})
    assert client.post("/auth/login", json={"email": "lock@x.io", "password": "wrong password!"}).status_code == 429


def test_protected_routes_need_login(client):
    assert client.get("/clips/").status_code == 401
    assert client.get("/sources").status_code == 401
    assert client.post("/discover/search", json={"query": "x"}).status_code == 401
    assert client.get("/admin/users").status_code == 401
    cfg = client.get("/config").json()  # public
    assert cfg["authenticated"] is False and cfg["usage"] is None and cfg["billing"] is True
    assert cfg["plans"]["premium"]["limit"] == 6 and cfg["trial_days"] == 30


def test_forged_token_rejected(client):
    assert client.get("/auth/me", headers=bearer("e30." + "0" * 64)).status_code == 401


def test_admin_grants_comped_platinum(client, db):
    admin = user(db, "root@x.io", "platinum", comped=True, is_admin=True)
    friend = user(db, "friend@x.io")
    tok_admin, tok_friend = auth.make_token(admin.id), auth.make_token(friend.id)
    assert client.get("/admin/users", headers=bearer(tok_friend)).status_code == 403
    r = client.put(f"/admin/users/{friend.id}", headers=bearer(tok_admin), json={"plan": "platinum", "comped": True})
    assert r.status_code == 200 and r.json()["plan"] == "platinum" and r.json()["comped"] is True
    assert len(client.get("/admin/users", headers=bearer(tok_admin)).json()) == 2
    cfg = client.get("/config", headers=bearer(tok_friend)).json()
    assert cfg["usage"]["limit"] == 12 and cfg["account"]["comped"] is True


def sign(payload: bytes, secret="whsec_test", ts=None):
    ts = ts or int(time.time())
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return {"stripe-signature": f"t={ts},v1={mac}", "content-type": "application/json"}


def test_webhook_signature_and_plan_change(client, db):
    a = user(db)
    body = json.dumps({"type": "customer.subscription.created",
                       "data": {"object": sub(a.id, "trialing", "price_platinum")}}).encode()
    assert client.post("/billing/webhook", content=body, headers={"stripe-signature": "t=1,v1=bad"}).status_code == 400
    assert client.post("/billing/webhook", content=body).status_code == 400
    assert client.post("/billing/webhook", content=body, headers=sign(body, "whsec_other")).status_code == 400
    assert a.plan == "free"
    assert client.post("/billing/webhook", content=body, headers=sign(body)).status_code == 200
    db.refresh(a)
    assert a.plan == "platinum" and a.plan_status == "trialing"
    assert client.post("/billing/webhook", content=body, headers=sign(body, ts=1)).status_code == 400  # stale timestamp


def test_discover_endpoint_caches_and_limits(client, db, monkeypatch):
    calls = []
    monkeypatch.setattr("app.routers.discover.search_videos", lambda *a, **k: calls.append("v") or [{"youtube_id": "x"}])
    monkeypatch.setattr("app.routers.discover.search_channels", lambda *a, **k: calls.append("c") or [])
    a = user(db)
    h = bearer(auth.make_token(a.id))
    for _ in range(3):
        r = client.post("/discover/search", json={"query": "  Startup   Founders "}, headers=h)
        assert r.status_code == 200 and r.json()["videos"][0]["youtube_id"] == "x"
    assert calls == ["v", "c"]  # one fresh lookup each, then served from the database
    monkeypatch.setattr(settings, "search_burst_per_minute", 3)
    r = client.post("/discover/search", json={"query": "again"}, headers=h)
    assert r.status_code == 429 and r.headers["retry-after"] == "60"
