def _ass_color(hex_color: str, alpha: int = 0) -> str:
    """'#RRGGBB' -> ASS '&HAABBGGRR'."""
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _header(primary: str, secondary: str, outline: str, font: str, margin_v: int) -> str:
    # \k fills SecondaryColour -> PrimaryColour as each word is spoken:
    # words start in the base (secondary) colour and light up in the brand (primary) colour.
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Shorts,{font},72,{_ass_color(primary)},{_ass_color(secondary)},{_ass_color(outline)},&H80000000,1,0,0,0,100,100,0,0,1,4,2,2,40,40,{margin_v},1
Style: Brand,{font},44,{_ass_color(secondary)},{_ass_color(secondary)},{_ass_color(outline)},&H00000000,1,0,0,0,100,100,0,0,1,3,0,8,40,40,150,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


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


def build_ass(transcript: dict, clip_start: float, clip_end: float, output_path: str,
              primary: str = "#FFD400", secondary: str = "#FFFFFF", outline: str = "#000000",
              font: str = "Arial", credit: str | None = None, per_line: int = 4, margin_v: int = 280):
    words = [w for w in transcript.get("words", [])
             if w["start"] >= clip_start - 0.1 and w["end"] <= clip_end + 0.1]
    lines, group = [_header(primary, secondary, outline, font, margin_v)], []
    for w in words:
        group.append(w)
        if len(group) >= per_line or (w["end"] - group[0]["start"]) >= 2.0:
            lines.append(_event(group, clip_start))
            group = []
    if group:
        lines.append(_event(group, clip_start))
    if credit:  # top-of-frame source credit for the first 4 seconds
        lines.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(4)},Brand,,0,0,0,,{credit}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
