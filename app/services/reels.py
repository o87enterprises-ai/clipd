"""Reels from the user's own footage and/or voice: fast cuts, punch-ins, captions. FFmpeg only."""
import json
import logging
import os
import shutil
import subprocess

from app.services import agent, llm, overlays
from app.services.captions import build_ass
from app.services.whisper import transcribe

log = logging.getLogger("clipd.reels")
W, H, FPS = 1080, 1920, 30
MAX_SEC = 90
DEFAULT_CUT = 2.5
VOICE = "en-US-AndrewNeural"
IMAGE_FORMATS = {"png_pipe", "jpeg_pipe", "image2", "webp_pipe"}
# Anything else (hls, concat, ...) could make ffmpeg read other files on the server.
FORMATS = IMAGE_FORMATS | {"mov,mp4,m4a,3gp,3g2,mj2", "matroska,webm", "mp3", "wav", "aac", "ogg", "flac"}
INPUT = ["-protocol_whitelist", "file"]


def _run(cmd: list[str], cwd: str | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-400:]}")
    return proc.stdout if cmd[0] == "ffprobe" else proc.stderr


def probe(path: str) -> dict:
    """Format, duration and streams of an upload. Raises ValueError for anything we don't accept."""
    try:
        info = json.loads(_run(["ffprobe", "-v", "error", *INPUT, "-of", "json", "-show_format",
                                "-show_streams", os.path.abspath(path)]))
        fmt = info["format"]["format_name"]
    except (RuntimeError, KeyError, ValueError):
        raise ValueError("That file isn't a video, image or audio file we can read.")
    if fmt not in FORMATS:
        raise ValueError(f"Unsupported file type ({fmt}).")
    kinds = {s["codec_type"] for s in info["streams"]}
    image = fmt in IMAGE_FORMATS
    dur = float("inf") if image else float(info["format"].get("duration") or 0)
    return {"path": os.path.abspath(path), "duration": dur, "image": image,
            "video": "video" in kinds, "audio": "audio" in kinds}


def cut_length(reference: str) -> float:
    """Average shot length of an example reel: the one style trait we copy."""
    log = _run(["ffmpeg", *INPUT, "-t", str(MAX_SEC), "-i", os.path.abspath(reference), "-an",
                "-vf", "scale=320:-2,select='gt(scene,0.3)',showinfo", "-f", "null", "-"])
    shots = log.count("pts_time:") + 1
    return round(min(6.0, max(1.0, min(probe(reference)["duration"], MAX_SEC) / shots)), 2)


def plan_cuts(clips: list[dict], cut: float, total: float, keep_order: bool) -> list[tuple[dict, float, float]]:
    """(clip, start, length) shots. keep_order plays clips straight through (their speech stays intact);
    otherwise shots rotate between clips to cover a voice track."""
    shots, used = [], 0.0
    if keep_order:
        for c in clips:
            t = 0.0
            while min(c["duration"] - t, total - used) >= 0.3:
                n = min(cut, c["duration"] - t, total - used)
                shots.append((c, t, n))
                t, used = t + n, used + n
        return shots
    cursor = [0.0] * len(clips)
    i = 0
    while total - used >= 0.3:
        k = i % len(clips)
        c = clips[k]
        n = min(cut, total - used, c["duration"])
        if cursor[k] + n > c["duration"]:
            cursor[k] = 0.0
        shots.append((c, cursor[k], n))
        cursor[k], used, i = cursor[k] + n, used + n, i + 1
    return shots


def _shot(clip: dict | None, start: float, length: float, out: str, zoom: float, background: str):
    """Render one normalised 9:16 shot with PCM audio (silence when the source has none)."""
    if clip is None:
        src = ["-f", "lavfi", "-i", f"color=c={background}:s={W}x{H}:r={FPS}"]
    elif clip["image"]:
        src = [*INPUT, "-loop", "1", "-i", clip["path"]]
    else:
        src = ["-ss", str(start), *INPUT, "-i", clip["path"]]
    has_audio = bool(clip and clip["audio"])
    if not has_audio:
        src += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    w, h = int(W * zoom / 2) * 2, int(H * zoom / 2) * 2
    vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}"
    _run(["ffmpeg", "-y", *src, "-t", str(length), "-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0",
          "-vf", vf, "-af", "aresample=44100,apad", "-ac", "2", "-c:v", "libx264", "-preset", "ultrafast",
          "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", out])


def speak(script: str, out: str):
    import edge_tts

    edge_tts.Communicate(script, VOICE).save_sync(out)


def _frame(path: str, at: float, out: str) -> bytes | None:
    """One small JPEG for the model to look at."""
    seek = ["-ss", f"{at:.2f}"] if at > 0 else []
    try:
        _run(["ffmpeg", "-y", *seek, *INPUT, "-i", path, "-frames:v", "1", "-vf", "scale=384:-2", out])
        with open(out, "rb") as f:
            return f.read()
    except (RuntimeError, OSError):
        return None


def direct(models: list[dict], speech: dict | None, tmp: str, media: list[dict], voice_words: dict | None, total: float | None,
           cut: float, reference: str | None, direction: str) -> dict:
    """Ask the account's own models for an edit plan."""
    images = []
    if reference:
        dur = min(probe(reference)["duration"], MAX_SEC)
        images += [_frame(os.path.abspath(reference), dur * (i + 0.5) / 6, os.path.join(tmp, f"ref{i}.jpg"))
                   for i in range(6)]
    images += [_frame(m["path"], 0 if m["image"] else m["duration"] / 2, os.path.join(tmp, f"clip{i}.jpg"))
               for i, m in enumerate(media)]
    images = [i for i in images if i]
    said = []
    for m in media:  # without a voice track the model picks moments by what is said in them
        heard = transcribe(m["path"], tmp, speech)["words"] if speech and voice_words is None and m["audio"] else []
        said.append(" ".join(f"[{w['start']:.1f}] {w['word'].strip()}" for w in heard))
    text = agent.brief(media, said, (voice_words or {}).get("text", ""), total if voice_words is not None else None,
                       cut, direction, bool(reference), len(images))
    reply = llm.complete(models, agent.SYSTEM, text, images)
    return agent.parse_plan(reply, media, total if voice_words is not None else MAX_SEC)


def render(work_dir: str, clips: list[str], voice: str | None = None, script: str = "",
           reference: str | None = None, title: str = "", background: str = "#181818",
           models: list[dict] | None = None, speech: dict | None = None, direction: str = "",
           notes: list[str] | None = None) -> str:
    """Build work_dir/reel.mp4 and return its path. `models` and `speech` are the account's own keys:
    without models the edit is the plain fixed-pace one, without speech there are no captions.
    Messages for the user are appended to `notes`."""
    notes = [] if notes is None else notes
    work_dir = os.path.abspath(work_dir)
    tmp = os.path.join(work_dir, "tmp")
    os.makedirs(tmp, exist_ok=True)
    try:
        media = [probe(p) for p in clips]
        if any(not m["video"] or m["duration"] < 0.5 for m in media):
            raise ValueError("Each clip must be a picture or a video at least half a second long.")
        if not voice and script:
            voice = os.path.join(tmp, "tts.mp3")
            speak(script, voice)
        if voice:
            v = probe(voice)
            if not v["audio"]:
                raise ValueError("The voice file has no sound.")
            voice, total = v["path"], min(v["duration"], MAX_SEC)
        elif media:
            total = min(sum(5.0 if m["image"] else m["duration"] for m in media), MAX_SEC)
        else:
            raise ValueError("Add at least one clip, a voice recording or a script.")

        cut = cut_length(reference) if reference else DEFAULT_CUT
        voice_words = transcribe(voice, tmp, speech) if voice and speech else None
        if not models and (reference or direction):
            notes.append("The AI editor was skipped: add a scoring key under Settings.")
        plan = direct(models, speech, tmp, media, voice_words, total if voice else None, cut, reference,
                      direction) if models and media else None
        if not media:
            shots = [(None, 0.0, total, 1.0)]
        else:
            # an image in footage-only mode gets 5 seconds
            usable = media if voice else [{**m, "duration": 5.0} if m["image"] else m for m in media]
            shots = plan["shots"] if plan else []
            if not shots:
                shots = [(c, s, n, 1.08 if i % 2 else 1.0)
                         for i, (c, s, n) in enumerate(plan_cuts(usable, cut, total, not voice))]
            elif voice:  # top up so the picture lasts as long as the voice
                short = total - sum(s[2] for s in shots)
                shots += [(c, s, n, 1.0) for c, s, n in plan_cuts(media, cut, short, False)]
            else:
                total = sum(s[2] for s in shots)
        with open(os.path.join(tmp, "list.txt"), "w", encoding="utf-8") as f:
            for i, (clip, start, length, zoom) in enumerate(shots):
                _shot(clip, start, length, os.path.join(tmp, f"{i}.mov"), zoom, background)
                f.write(f"file '{i}.mov'\n")
        _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "cut.mov"], cwd=tmp)

        words = voice_words
        if words is None:
            has_sound = voice or any(m["audio"] for m in media)
            if has_sound and not speech:
                notes.append("No captions: add a speech key under Settings.")
            words = transcribe(os.path.join(tmp, "cut.mov"), tmp, speech) if has_sound and speech else {"words": []}

        title = title.replace("{", "").replace("}", "").replace("\n", " ")
        cards = list(plan["overlays"]) if plan else []
        if title and not any(o["type"] == "title" for o in cards):
            cards.insert(0, {"type": "title", "text": title, "start": 0.0, "duration": min(3.0, total)})
        layer = None
        if cards:
            try:
                layer = overlays.render_overlays(tmp, cards, plan["accent"] if plan else "#FFD400")
            except (RuntimeError, OSError, subprocess.SubprocessError) as e:
                log.warning("hyperframes failed: %s", str(e)[:800])
                notes.append("Animated titles couldn't be rendered on this server, so they were left out.")

        caps = plan["captions"] if plan else {"color": "#FFD400", "words": 4, "position": "bottom"}
        build_ass(words, 0.0, total, os.path.join(tmp, "captions.ass"), primary=caps["color"],
                  per_line=caps["words"], margin_v=800 if caps["position"] == "middle" else 280,
                  credit=None if layer else title or None)
        if plan and plan["style"]:
            notes.insert(0, plan["style"])

        inputs, graph, last = ["-i", "cut.mov"], ["[0:v]ass=captions.ass[v]"], "v"
        if voice:
            inputs += ["-i", voice]
        if layer:
            graph.append(f"[v][{2 if voice else 1}:v]overlay=eof_action=pass[o]")
            inputs, last = inputs + ["-i", layer], "o"
        _run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(graph),
              "-map", f"[{last}]", "-map", "1:a" if voice else "0:a", "-t", str(total),
              "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "../reel.mp4"], cwd=tmp)
        return os.path.join(work_dir, "reel.mp4")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
