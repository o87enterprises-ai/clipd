import os
import subprocess

from app.services.captions import build_ass


def build_command(input_path, output_path, start_sec, end_sec, ass_name, punch_in=True,
                  logo_path=None, music_path=None, music_start=0.0, music_end=None,
                  orig_volume=1.0, music_volume=0.25, duck=True) -> list[str]:
    dur = end_sec - start_sec
    cmd = ["ffmpeg", "-y", "-ss", str(start_sec), "-t", str(dur), "-i", os.path.abspath(input_path)]
    n = 1
    music_idx = logo_idx = None
    if music_path:
        mlen = min(dur, (music_end - music_start)) if music_end else dur
        cmd += ["-ss", str(music_start), "-t", str(mlen), "-i", os.path.abspath(music_path)]
        music_idx, n = n, n + 1
    if logo_path:
        cmd += ["-i", os.path.abspath(logo_path)]
        logo_idx, n = n, n + 1

    # video: center-crop 9:16 -> optional 4% punch-in -> logo -> burned captions
    v = ["crop=ih*9/16:ih", "scale=1080:1920"]
    if punch_in:
        z = "(1+0.04*min(t,5)/5)"
        v += [f"scale=w='trunc(1080*{z}/2)*2':h='trunc(1920*{z}/2)*2':eval=frame", "crop=1080:1920"]
    graph = [f"[0:v]{','.join(v)}[v0]"]
    last = "v0"
    if logo_idx is not None:
        graph.append(f"[{logo_idx}:v]scale=140:-1[logo]")
        graph.append(f"[{last}][logo]overlay=W-w-40:60[v1]")
        last = "v1"
    graph.append(f"[{last}]ass={ass_name}[vout]")

    if music_idx is not None:
        fade_out = max(0.0, min(dur, mlen) - 1.0)
        graph.append(f"[0:a]aresample=44100,volume={orig_volume}[a0]")
        graph.append(f"[{music_idx}:a]aresample=44100,volume={music_volume},"
                     f"afade=t=in:d=0.5,afade=t=out:st={fade_out}:d=1[a1]")
        if duck:  # music dips while the speaker talks
            graph.append("[a0]asplit[a0m][a0s];[a1][a0s]sidechaincompress=threshold=0.04:ratio=8:attack=20:release=300[a1d]")
            graph.append("[a0m][a1d]amix=inputs=2:duration=first:normalize=0[aout]")
        else:
            graph.append("[a0][a1]amix=inputs=2:duration=first:normalize=0[aout]")
        amap = ["-map", "[aout]"]
    else:
        amap = ["-map", "0:a?"]

    cmd += ["-filter_complex", ";".join(graph), "-map", "[vout]", *amap,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.abspath(output_path)]
    return cmd


def generate_short(input_path: str, output_path: str, start_sec: float, end_sec: float,
                   transcript: dict, brand=None, music: dict | None = None,
                   credit: str | None = None, punch_in: bool = True) -> str:
    """Cut, crop 9:16, apply brand colours/font/logo, burn captions, mix background music."""
    out_dir = os.path.dirname(os.path.abspath(output_path))
    ass_name = os.path.splitext(os.path.basename(output_path))[0] + ".ass"
    style = {}
    logo = None
    if brand:
        style = dict(primary=brand.primary or "#FFD400", secondary=brand.secondary or "#FFFFFF",
                     outline=brand.accent if brand.accent and brand.accent.upper() != "#FFFFFF" else "#000000",
                     font=brand.font or "Arial")
        logo = brand.logo_path or (brand.avatar_path if brand.use_avatar_logo else None)
    build_ass(transcript, start_sec, end_sec, os.path.join(out_dir, ass_name), credit=credit, **style)

    cmd = build_command(input_path, output_path, start_sec, end_sec, ass_name, punch_in, logo,
                        **(music or {}))
    # cwd=out_dir so the ass filename needs no Windows path escaping
    proc = subprocess.run(cmd, cwd=out_dir, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          text=True, errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-400:]}")
    return output_path
