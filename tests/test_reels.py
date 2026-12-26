"""Reel pipeline with real ffmpeg on tiny synthetic inputs. No network."""
import shutil
import subprocess

import pytest

from app.services import agent, llm, overlays, reels

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


SPEECH = {"provider": "groq", "model": "w", "key": "k", "base_url": ""}


def make(path, *args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, str(path)], check=True)
    return str(path)


def test_plan_cuts_rotates_under_a_voice_and_keeps_order_without_one():
    a, b = {"duration": 3.0, "n": "a"}, {"duration": 10.0, "n": "b"}
    rot = reels.plan_cuts([a, b], 2.0, 8.0, False)
    assert [(c["n"], s) for c, s, _ in rot] == [("a", 0), ("b", 0), ("a", 0), ("b", 2)]
    seq = reels.plan_cuts([a, b], 2.0, 8.0, True)
    assert [(c["n"], s, n) for c, s, n in seq] == [("a", 0, 2), ("a", 2, 1), ("b", 0, 2), ("b", 2, 2), ("b", 4, 1)]


def test_playlists_and_junk_are_rejected(tmp_path):
    bad = tmp_path / "clip.mp4"
    bad.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\n/etc/passwd\n#EXT-X-ENDLIST\n")
    with pytest.raises(ValueError):
        reels.probe(str(bad))


@pytest.mark.parametrize("with_voice", [True, False])
def test_render(tmp_path, monkeypatch, with_voice):
    monkeypatch.setattr(overlays, "render_overlays", lambda *a: (_ for _ in ()).throw(RuntimeError("off")))
    heard = []
    monkeypatch.setattr(reels, "transcribe",
                        lambda p, d, c: heard.append(p) or {"words": [{"word": "hello", "start": 0.2, "end": 0.8}]})
    clip = make(tmp_path / "a.mp4", "-f", "lavfi", "-i", "testsrc=s=640x360:d=3", "-f", "lavfi",
                "-i", "sine=d=3", "-shortest", "-pix_fmt", "yuv420p")
    still = make(tmp_path / "b.png", "-f", "lavfi", "-i", "color=c=red:s=300x300", "-frames:v", "1")
    voice = make(tmp_path / "v.wav", "-f", "lavfi", "-i", "sine=f=300:d=4") if with_voice else None
    out = reels.render(str(tmp_path / "work"), [clip, still], voice=voice, reference=clip, title="Hi {there}", speech=SPEECH)
    info = reels.probe(out)
    assert info["video"] and info["audio"]
    assert abs(info["duration"] - (4 if with_voice else 8)) < 0.4
    assert len(heard) == 1 and not (tmp_path / "work" / "tmp").exists()


def test_voice_only_gets_a_plain_background(tmp_path, monkeypatch):
    monkeypatch.setattr(reels, "transcribe", lambda p, d, c: {"words": []})
    voice = make(tmp_path / "v.wav", "-f", "lavfi", "-i", "sine=d=2")
    assert reels.probe(reels.render(str(tmp_path / "w"), [], voice=voice, speech=SPEECH))["video"]


def test_api_saves_renders_and_hides_reels_from_others(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    import app.main as m
    from app.config import settings
    from app.models import Base, Job
    from app.services import auth, queue

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    for mod in ("app.services.auth", "app.routers.reels"):
        monkeypatch.setattr(f"{mod}.SessionLocal", session)
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    monkeypatch.setattr(settings, "secret_key", "x" * 40)
    monkeypatch.setattr(settings, "media_root", str(tmp_path))
    monkeypatch.setattr(reels, "transcribe", lambda p, d, c: {"words": []})
    db = session()
    a = auth.create_user(db, "a@x.co", "correct horse battery")
    b = auth.create_user(db, "b@x.co", "correct horse battery")
    bearer = lambda u: {"Authorization": f"Bearer {auth.make_token(u.id)}"}
    client = TestClient(m.app)
    voice = make(tmp_path / "v.wav", "-f", "lavfi", "-i", "sine=d=1")

    with open(voice, "rb") as f:
        r = client.post("/reels", headers=bearer(a), files={"voice": ("v.wav", f)})
    assert r.status_code == 200 and r.json()["status"] == "queued"
    assert queue.run_next(db)["status"] == "done"
    rid = r.json()["id"]
    assert client.get("/reels", headers=bearer(a)).json()[0]["status"] == "done"
    assert client.get(f"/reels/{rid}/video", headers=bearer(a)).status_code == 200
    assert client.get(f"/reels/{rid}/video", headers=bearer(b)).status_code == 404
    assert client.get("/reels", headers=bearer(b)).json() == []
    with open(voice, "rb") as f:  # free plan: one a month
        assert client.post("/reels", headers=bearer(a), files={"voice": ("v.wav", f)}).status_code == 402
    assert client.post("/reels", headers=bearer(b), files={"voice": ("v.wav", b"junk")}).status_code == 422
    assert db.query(Job).count() == 1


def test_plan_from_the_model_is_clamped():
    media = [{"duration": 3.0, "image": False}]
    reply = 'sure!\n```json\n{"shots": [{"clip": 0, "start": 99, "length": 50, "zoom": 9}, {"clip": 7}, "x"],' \
            ' "accent": "red; }", "captions": {"words": "NaN"}, "overlays": [{"type": "script", "text": "x"},' \
            ' {"type": "title", "text": "<b>hi</b>", "start": 1, "duration": 99}]}\n```'
    plan = agent.parse_plan(reply, media, 10.0)
    assert [(s, n, z) for _, s, n, z in plan["shots"]] == [(0.0, 3.0, 1.3)]
    assert plan["accent"] == "#FFD400" and plan["captions"]["words"] == 4
    assert [(o["type"], o["duration"]) for o in plan["overlays"]] == [("title", 6.0)]
    assert "<b>" not in overlays.page(plan["overlays"], plan["accent"])
    with pytest.raises(ValueError):
        agent.parse_plan("no json here", media, 10.0)


def test_render_follows_the_model_plan(tmp_path, monkeypatch):
    seen = {}

    def fake(models, system, text, images=None):
        seen.update(images=images)
        return '{"style": "snappy", "shots": [{"clip": 0, "start": 1, "length": 1.5}]}'

    monkeypatch.setattr(llm, "complete", fake)
    monkeypatch.setattr(reels, "transcribe", lambda p, d, c: {"words": [], "text": ""})
    clip = make(tmp_path / "a.mp4", "-f", "lavfi", "-i", "testsrc=s=640x360:d=3", "-pix_fmt", "yuv420p")
    notes = []
    out = reels.render(str(tmp_path / "w"), [clip], reference=clip, notes=notes,
                       models=[{"provider": "openai", "model": "m", "key": "k", "base_url": ""}])
    assert abs(reels.probe(out)["duration"] - 1.5) < 0.3 and notes == ["snappy"]
    assert len(seen["images"]) == 7  # six from the example, one from the clip


def test_hosted_base_url_cannot_point_inside(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    for url in ("http://example.com/v1", "https://127.0.0.1/v1", "https://169.254.169.254/v1"):
        with pytest.raises(ValueError):
            llm.check_base_url("custom", url)
    with pytest.raises(ValueError):
        llm.check_base_url("ollama", "")


def test_llm_settings_api_never_returns_the_key(monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    import app.main as m
    from app.config import settings
    from app.models import AIKey, Base
    from app.services import auth

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    for mod in ("app.services.auth", "app.routers.account"):
        monkeypatch.setattr(f"{mod}.SessionLocal", session)
    monkeypatch.setattr(settings, "clipd_mode", "hosted")
    monkeypatch.setattr(settings, "secret_key", "x" * 40)
    db = session()
    a = auth.create_user(db, "a@x.co", "correct horse battery")
    h = {"Authorization": f"Bearer {auth.make_token(a.id)}"}
    client = TestClient(m.app)
    r = client.put("/account/ai", headers=h, json={"purpose": "llm", "provider": "openai", "model": "m",
                                                   "api_key": "sk-test-123"})
    assert r.status_code == 200 and "sk-test-123" not in r.text and r.json()["saved"][0]["has_key"]
    row = session().query(AIKey).filter_by(account_id=a.id).one()
    assert "sk-test-123" not in row.key_enc and llm.decrypt(row.key_enc) == "sk-test-123"
    custom = {"purpose": "llm", "provider": "custom", "model": "m", "base_url": "https://8.8.8.8/v1",
              "api_key": "sk-custom-1"}
    assert client.put("/account/ai", headers=h, json=custom).status_code == 200
    r = client.put("/account/ai", headers=h, json={**custom, "base_url": "https://1.1.1.1/v1", "api_key": ""})
    assert not r.json()["saved"][1]["has_key"]  # old key not carried to a new endpoint
