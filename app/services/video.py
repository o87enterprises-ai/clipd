import os
import subprocess

from app.services.captions import build_ass


def generate_short(input_path: str, output_path: str, start_sec: float, end_sec: float,
                   transcript: dict, punch_in: bool = True) -> str:
    """Cut, center-crop to 9:16, optional slow punch-in, burn ASS captions."""
    out_dir = os.path.dirname(os.path.abspath(output_path))
    ass_name = os.path.splitext(os.path.basename(output_path))[0] + ".ass"
    build_ass(transcript, start_sec, end_sec, os.path.join(out_dir, ass_name))

    vf = ["crop=ih*9/16:ih", "scale=1080:1920"]
    if punch_in:
        # gentle continuous zoom: scale up over time, re-crop to 1080x1920
        # 4% zoom over the first 5s: time-varying scale, then fixed-size center crop
        z = "(1+0.04*min(t,5)/5)"
        vf = ["crop=ih*9/16:ih", "scale=1080:1920",
              f"scale=w='trunc(1080*{z}/2)*2':h='trunc(1920*{z}/2)*2':eval=frame",
              "crop=1080:1920"]
    # run with cwd=out_dir so the ass filename needs no Windows path escaping
    vf.append(f"ass={ass_name}")

    cmd = ["ffmpeg", "-y", "-ss", str(start_sec), "-t", str(end_sec - start_sec),
           "-i", os.path.abspath(input_path), "-vf", ",".join(vf),
           "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
           os.path.abspath(output_path)]
    proc = subprocess.run(cmd, cwd=out_dir, stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True, errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-400:]}")
    return output_path
