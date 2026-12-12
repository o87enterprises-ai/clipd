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
        vf = ["crop=ih*9/16:ih", "scale=1296:2304",
              "crop=w='1296-t*8':h='2304-t*14.2':x='(in_w-out_w)/2':y='(in_h-out_h)/2'",
              "scale=1080:1920"]
    # run with cwd=out_dir so the ass filename needs no Windows path escaping
    vf.append(f"ass={ass_name}")

    cmd = ["ffmpeg", "-y", "-ss", str(start_sec), "-t", str(end_sec - start_sec),
           "-i", os.path.abspath(input_path), "-vf", ",".join(vf),
           "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
           os.path.abspath(output_path)]
    subprocess.run(cmd, check=True, cwd=out_dir, stdout=subprocess.DEVNULL)
    return output_path
