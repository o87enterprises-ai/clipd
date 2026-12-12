def needs_copyright_ack(clip) -> bool:
    """Non-CC music will probably be claimed by Content ID; the user must acknowledge it."""
    return bool(clip.music_video_id) and clip.music_license != "creativeCommon"


def build_credits(clip) -> str:
    s = clip.source
    lines = [f"Source: \"{s.title}\" by {s.channel} - {s.url}"]
    if clip.music_video_id:
        lic = "CC BY (Creative Commons)" if clip.music_license == "creativeCommon" else "Standard YouTube License"
        lines.append(f"Music: \"{clip.music_title}\" by {clip.music_channel} - "
                     f"https://www.youtube.com/watch?v={clip.music_video_id} ({lic})")
    return "\n".join(lines)
