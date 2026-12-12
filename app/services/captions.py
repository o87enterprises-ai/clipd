HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Shorts,Montserrat,72,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,4,2,2,40,40,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
# \k fills from SecondaryColour to PrimaryColour as each word is spoken:
# words start white (secondary) and turn yellow (primary).


def _ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h, m, s = int(sec // 3600), int(sec % 3600 // 60), sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _event(words: list[dict], clip_start: float) -> str:
    start = _ass_time(words[0]["start"] - clip_start)
    end = _ass_time(words[-1]["end"] - clip_start)
    text = " ".join(
        f"{{\\k{max(1, int((w['end'] - w['start']) * 100))}}}{w['word'].strip()}" for w in words
    )
    return f"Dialogue: 0,{start},{end},Shorts,,0,0,0,,{text}"


def build_ass(transcript: dict, clip_start: float, clip_end: float, output_path: str):
    words = [w for w in transcript.get("words", [])
             if w["start"] >= clip_start - 0.1 and w["end"] <= clip_end + 0.1]
    lines, group = [HEADER], []
    for w in words:
        group.append(w)
        if len(group) >= 4 or (w["end"] - group[0]["start"]) >= 2.0:
            lines.append(_event(group, clip_start))
            group = []
    if group:
        lines.append(_event(group, clip_start))
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
