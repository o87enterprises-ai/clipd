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


def find_highlights(transcript: dict, chunk_sec: int = 180, max_clips: int = 5) -> list[dict]:
    words = transcript.get("words", [])
    if not words:
        return []
    client = OpenAI(api_key=settings.openai_api_key)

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
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": CLIP_PROMPT + _render(chunk)}],
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            data = json.loads(resp.choices[0].message.content)
            start = max(lo, min(float(data["start"]), hi - 5))
            end = min(hi, max(float(data["end"]), start + 5))
            end = min(end, start + 60)
            candidates.append({
                "start_sec": start, "end_sec": end,
                "score": float(data.get("score", 0)), "reason": data.get("reason", ""),
            })
        except Exception:
            continue

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:max_clips]
