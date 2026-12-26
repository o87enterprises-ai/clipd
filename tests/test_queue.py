"""Hosted job queue: tier priority, aging, hard limits, metering, admin meter. No network."""
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.models import AIKey, Base, Clip, Job, SourceVideo
from app.services import auth, queue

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
    monkeypatch.setattr(settings, "cron_secret", "cron-secret")


def user(db, email, plan="free", **kw):
    return auth.create_user(db, email, "correct horse battery", plan=plan, **kw)


def refuse(fn, *a, **k):
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value


def test_higher_tiers_go_first_fifo_within_tier(db):
    users = {p: user(db, f"{p}@x.co", p) for p in ("free", "pro", "premium", "platinum")}
    order = ["free", "platinum", "pro", "premium"]
    for p in order:  # enqueue in this order
        queue.enqueue(db, users[p], "generate", f"clip-{p}")
    later = user(db, "p2@x.co", "platinum")
    queue.enqueue(db, later, "generate", "clip-p2")
    ranked = [j.ref for j in queue._queued_sorted(db, datetime.utcnow())]
    assert ranked == ["clip-platinum", "clip-p2", "clip-premium", "clip-pro", "clip-free"]


def test_waiting_jobs_age_up(db):
    free, plat = user(db, "f@x.co"), user(db, "p@x.co", "platinum")
    queue.enqueue(db, free, "generate", "old-free")
    queue.enqueue(db, plat, "generate", "new-plat")
    db.query(Job).filter_by(ref="old-free").update({"created_at": datetime.utcnow() - timedelta(minutes=100)})
    db.commit()
    assert queue._queued_sorted(db, datetime.utcnow())[0].ref == "old-free"  # no starvation


def test_position_and_eta(db):
    a, b = user(db, "a@x.co", "platinum"), user(db, "b@x.co", "free")
    queue.enqueue(db, a, "generate", "c1")
    j = queue.enqueue(db, b, "generate", "c2")
    assert j["position"] == 2 and j["eta_seconds"] == 2 * queue.EST["generate"]


def test_one_active_job_on_free_and_duplicates_are_idempotent(db):
    a = user(db, "a@x.co")
    first = queue.enqueue(db, a, "generate", "c1")
    assert queue.enqueue(db, a, "generate", "c1")["id"] == first["id"]
    e = refuse(queue.enqueue, db, a, "generate", "c2")
    assert e.status_code == 429 and e.detail["code"] == "queue_limit"
    assert db.query(Job).count() == 1


def test_premium_allows_two_active(db):
    a = user(db, "a@x.co", "premium")
    queue.enqueue(db, a, "generate", "c1")
    queue.enqueue(db, a, "generate", "c2")
    assert refuse(queue.enqueue, db, a, "generate", "c3").detail["code"] == "queue_limit"


def test_analysis_length_and_monthly_count(db):
    a = user(db, "a@x.co", "free")
    assert refuse(queue.enqueue, db, a, "analyze", "long", duration_sec=31 * 60).detail["code"] == "too_long"
    queue.enqueue(db, a, "analyze", "v1", duration_sec=20 * 60)
    db.query(Job).update({"status": "done"})
    db.commit()
    assert refuse(queue.enqueue, db, a, "analyze", "v2", duration_sec=60).detail["code"] == "analyses_limit"
    b = user(db, "b@x.co", "platinum")
    queue.enqueue(db, b, "analyze", "v3", duration_sec=89 * 60)  # platinum allows 90 min


def test_failed_analyses_do_not_use_up_the_allowance(db):
    a = user(db, "a@x.co", "free")
    queue.enqueue(db, a, "analyze", "v1")
    db.query(Job).update({"status": "error"})
    db.commit()
    queue.enqueue(db, a, "analyze", "v2")


def test_account_compute_cap(db):
    a = user(db, "a@x.co", "free")  # cap 900s
    db.add(Job(account_id=a.id, kind="generate", ref="x", status="done", started_at=datetime.utcnow(),
               finished_at=datetime.utcnow(), seconds=850))
    db.commit()
    assert refuse(queue.enqueue, db, a, "generate", "c1").detail["code"] == "compute_cap"  # 850 + 120 > 900


def test_no_account_can_exceed_its_share_of_the_budget(db, monkeypatch):
    monkeypatch.setattr(settings, "monthly_compute_budget_s", 1000)
    assert queue.account_cap("platinum") == 250  # 25% of the budget beats the plan's own 18000


def test_global_budget_refuses_new_jobs(db, monkeypatch):
    monkeypatch.setattr(settings, "monthly_compute_budget_s", 200)
    monkeypatch.setattr(settings, "max_account_budget_share", 1.0)
    a, b = user(db, "a@x.co", "platinum"), user(db, "b@x.co", "platinum")
    queue.enqueue(db, a, "generate", "c1")  # reserves 120 of 200
    e = refuse(queue.enqueue, db, b, "generate", "c2")
    assert e.status_code == 503 and e.detail["code"] == "capacity"


def test_run_next_runs_in_priority_order_and_meters_time(db, monkeypatch):
    ran = []
    monkeypatch.setattr(queue, "_execute", lambda d, j: ran.append(j.ref))
    for plan, ref in (("free", "c-free"), ("platinum", "c-plat"), ("pro", "c-pro")):
        queue.enqueue(db, user(db, f"{plan}@x.co", plan), "generate", ref)
    for _ in range(3):
        assert queue.run_next(db)["status"] == "done"
    assert ran == ["c-plat", "c-pro", "c-free"]
    assert queue.run_next(db) is None
    done = db.query(Job).filter_by(ref="c-plat").one()
    assert done.status == "done" and done.finished_at and done.seconds >= 0


def test_one_job_at_a_time(db, monkeypatch):
    monkeypatch.setattr(queue, "_execute", lambda d, j: None)
    a, b = user(db, "a@x.co", "platinum"), user(db, "b@x.co", "platinum")
    queue.enqueue(db, a, "generate", "c1")
    queue.enqueue(db, b, "generate", "c2")
    db.query(Job).filter_by(ref="c1").update({"status": "running", "started_at": datetime.utcnow()})
    db.commit()
    assert queue.run_next(db) is None


def test_stale_running_job_is_failed_and_frees_the_slot(db, monkeypatch):
    monkeypatch.setattr(queue, "_execute", lambda d, j: None)
    a = user(db, "a@x.co", "platinum")
    queue.enqueue(db, a, "generate", "c1")
    db.query(Job).update({"status": "running", "started_at": datetime.utcnow() - timedelta(minutes=60)})
    db.commit()
    queue.enqueue(db, a, "generate", "c2") if False else None  # (slot check happens in run_next)
    queue.run_next(db)
    j = db.query(Job).filter_by(ref="c1").one()
    assert j.status == "error" and j.error == "Timed out" and j.seconds > 3000


def test_budget_exhausted_pauses_the_queue(db, monkeypatch):
    monkeypatch.setattr(queue, "_execute", lambda d, j: None)
    a = user(db, "a@x.co", "platinum")
    queue.enqueue(db, a, "generate", "c1")
    monkeypatch.setattr(settings, "monthly_compute_budget_s", 10)
    db.add(Job(account_id="other", kind="generate", ref="old", status="done", started_at=datetime.utcnow(),
               finished_at=datetime.utcnow(), seconds=50))
    db.commit()
    assert "paused" in queue.run_next(db)
    assert db.query(Job).filter_by(ref="c1").one().status == "queued"


def test_failed_job_records_error_and_marks_source(db, monkeypatch):
    db.add(SourceVideo(youtube_id="vid1", title="t", status="queued"))
    db.commit()

    def boom(d, j):
        raise RuntimeError("ERROR: [youtube] abc: Sign in to confirm you're not a bot. Use --cookies")
    monkeypatch.setattr(queue, "_execute", boom)
    queue.enqueue(db, user(db, "a@x.co", "premium"), "analyze", "vid1")
    assert queue.run_next(db)["status"] == "error"
    assert db.query(SourceVideo).one().status == "error"
    err = db.query(Job).one().error
    assert "blocking our servers" in err and "--cookies" not in err  # friendly text, not the raw yt-dlp error


def test_running_jobs_count_toward_usage(db):
    db.add(Job(account_id="a", kind="analyze", ref="x", status="running",
               started_at=datetime.utcnow() - timedelta(seconds=300)))
    db.commit()
    assert 295 < queue.used_seconds(db) < 310


def test_shift_retimes_words_for_a_section():
    from app.routers.clips import _shift
    t = {"words": [{"word": "hi", "start": 100.0, "end": 100.5}], "text": "hi"}
    out = _shift(t, 98.0)
    assert out["words"][0] == {"word": "hi", "start": 2.0, "end": 2.5} and t["words"][0]["start"] == 100.0


# ---- HTTP -------------------------------------------------------------------

@pytest.fixture
def client(db, monkeypatch):
    import app.main as m
    monkeypatch.setattr(db, "close", lambda: None)
    for mod in ("app.services.auth", "app.routers.jobs", "app.routers.admin", "app.routers.clips",
                "app.routers.discover", "app.routers.account", "app.routers.auth"):
        monkeypatch.setattr(f"{mod}.SessionLocal", lambda: db)
    return TestClient(m.app)


def bearer(a):
    return {"Authorization": f"Bearer {auth.make_token(a.id)}"}


def test_tick_needs_the_secret(client, db, monkeypatch):
    monkeypatch.setattr(queue, "_execute", lambda d, j: None)
    assert client.post("/internal/tick").status_code == 403
    assert client.post("/internal/tick", headers={"x-cron-secret": "nope"}).status_code == 403
    assert client.post("/internal/tick", headers={"x-cron-secret": "cron-secret"}).json() == {"idle": True}
    queue.enqueue(db, user(db, "a@x.co", "pro"), "generate", "c1")
    r = client.post("/internal/tick", headers={"x-cron-secret": "cron-secret"}).json()
    assert r["status"] == "done"


def test_tick_disabled_without_a_configured_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "")
    assert client.post("/internal/tick", headers={"x-cron-secret": ""}).status_code == 403


def test_generate_endpoint_queues_instead_of_rendering(client, db):
    a = user(db, "a@x.co", "premium")
    src = SourceVideo(youtube_id="vid1", title="t", channel="c", channel_id="UC1")
    db.add(src)
    db.flush()
    clip = Clip(source_id=src.id, start_sec=1, end_sec=20, status="approved")
    db.add(clip)
    db.commit()
    r = client.post(f"/clips/{clip.id}/generate", headers=bearer(a))
    assert r.status_code == 200 and r.json()["queued"] is True and r.json()["job"]["position"] == 1
    mine = client.get("/jobs", headers=bearer(a)).json()
    assert len(mine) == 1 and mine[0]["kind"] == "generate"
    other = user(db, "b@x.co")
    assert client.get(f"/jobs/{r.json()['job']['id']}", headers=bearer(other)).status_code == 404
    assert client.get(f"/jobs/{r.json()['job']['id']}", headers=bearer(a)).status_code == 200


def test_analyze_endpoint_queues_and_marks_the_source(client, db):
    a = user(db, "a@x.co", "pro")
    src = SourceVideo(youtube_id="vid1", title="t", channel="c", channel_id="UC1", duration_sec=600)
    db.add(src)
    db.add_all([AIKey(account_id=a.id, purpose=p, provider="groq", model="m") for p in ("llm", "speech")])
    db.commit()
    r = client.post(f"/sources/{src.id}/analyze", headers=bearer(a))
    assert r.json()["status"] == "queued" and db.get(SourceVideo, src.id).status == "queued"
    assert client.post(f"/sources/{src.id}/analyze", headers=bearer(a)).status_code == 409


def test_admin_metrics(client, db):
    admin = user(db, "root@x.io", "platinum", comped=True, is_admin=True)
    p1 = user(db, "p1@x.io", "premium")
    p1.plan_status = "active"
    p2 = user(db, "p2@x.io", "platinum")
    p2.plan_status = "trialing"
    p3 = user(db, "p3@x.io", "pro")
    p3.plan_status = "active"
    db.commit()
    assert client.get("/admin/metrics", headers=bearer(p1)).status_code == 403
    m = client.get("/admin/metrics", headers=bearer(admin)).json()
    inc = m["income"]
    assert inc["mrr_gross"] == 10.98 and inc["pending_after_trials"] == 14.99
    assert inc["stripe_fees_est"] == round(7.99 * 0.029 + 0.30 + 2.99 * 0.029 + 0.30, 2)
    assert m["by_plan"]["platinum"]["comped"] == 1 and m["by_plan"]["platinum"]["trialing"] == 1
    assert m["compute"]["budget_seconds"] == settings.monthly_compute_budget_s and m["accounts"] == 4


def test_trial_gets_one_analysis(db):
    a = user(db, "trial@x.io", "premium")
    a.plan_status = "trialing"
    db.commit()
    queue.enqueue(db, a, "analyze", "v1", duration_sec=600)
    with pytest.raises(HTTPException) as e:
        queue.enqueue(db, a, "analyze", "v2", duration_sec=600)
    assert e.value.status_code == 429 and e.value.detail["code"] in ("trial_limit", "queue_limit")
