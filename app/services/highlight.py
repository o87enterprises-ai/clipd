import json

from openai import OpenAI

from app.config import settings

CLIP_PROMPT = """You are a viral YouTube Shorts editor. Given a transcript chunk, identify the single most clippable 20-60 second segment. Score it 1-10 on hook strength (first 3 seconds), emotional/controversial/insightful payload, and standalone coherence.
Return JSON only: {"start": <sec>, "end": <sec>, "score": <1-10>, "reason": "<one sentence>"}.
The transcript has inline timestamps like [123.4] before every ~10th word.
Transcript chunk:
"""


def _render(chunk: list[dict]) -> str:
    parts = []
    for i, w in enumerate(chunk):
        if i % 10 == 0:
            parts.append(f"[{w['start']:.1f}]")
        parts.append(w["word"].strip())
    return " ".join(parts)


def heat_between(heatmap: list[dict], start: float, end: float) -> float:
    """Mean 'most replayed' intensity (0-1) over [start, end]."""
    vals = [h["value"] for h in heatmap if h["end_time"] > start and h["start_time"] < end]
    return sum(vals) / len(vals) if vals else 0.0


def heat_peaks(heatmap: list[dict], n: int = 2, window: float = 30.0) -> list[tuple[float, float, float]]:
    """Top non-overlapping 'most replayed' windows -> (start, end, heat)."""
    peaks, taken = [], []
    for h in sorted(heatmap, key=lambda x: x["value"], reverse=True):
        mid = (h["start_time"] + h["end_time"]) / 2
        s, e = max(0.0, mid - window / 2), mid + window / 2
        if any(s < te and e > ts for ts, te in taken):
            continue
        taken.append((s, e))
        peaks.append((s, e, h["value"]))
        if len(peaks) >= n:
            break
    return peaks


def find_highlights(transcript: dict, chunk_sec: int = 180, max_clips: int = 6,
                    heatmap: list[dict] | None = None) -> list[dict]:
    """LLM clippability score blended with YouTube's 'most replayed' curve when we have it."""
    words = transcript.get("words", [])
    if not words:
        return []
    client = OpenAI(api_key=settings.openai_api_key, base_url=settings.llm_base_url or None)

    chunks, current, chunk_start = [], [], words[0]["start"]
    for w in words:
        current.append(w)
        if w["end"] - chunk_start >= chunk_sec:
            chunks.append(current)
            current, chunk_start = [], w["end"]
    if current:
        chunks.append(current)

    candidates = []
    for chunk in chunks:
        lo, hi = chunk[0]["start"], chunk[-1]["end"]
        try:
            resp = client.chat.completions.create(
                model=settings.llm_model,
                messages=[{"role": "user", "content": CLIP_PROMPT + _render(chunk)}],
                temperature=0.2, response_format={"type": "json_object"},
            )
            data = json.loads(resp.choices[0].message.content)
            start = max(lo, min(float(data["start"]), hi - 5))
            end = min(hi, max(float(data["end"]), start + 5), start + 60)
            llm = float(data.get("score", 0))
            reason = data.get("reason", "")
            if heatmap:
                heat = heat_between(heatmap, start, end)
                score = round(0.6 * llm + 0.4 * heat * 10, 2)
                reason += f" (replay intensity {heat:.0%})"
            else:
                score = llm
            candidates.append({"start_sec": start, "end_sec": end, "score": score, "reason": reason})
        except Exception:
            continue

    if heatmap:  # also surface the most-replayed windows the LLM pass didn't pick
        for s, e, heat in heat_peaks(heatmap):
            if not any(s < c["end_sec"] and e > c["start_sec"] for c in candidates):
                candidates.append({"start_sec": s, "end_sec": e, "score": round(heat * 10, 2),
                                   "reason": f"Most replayed section ({heat:.0%} replay intensity)"})

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:max_clips]
