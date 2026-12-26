"""Animated text overlays rendered by HyperFrames from our own template (never model-written code)."""
import html
import os
import shutil
import subprocess

HYPERFRAMES = "hyperframes@0.10.71"

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="UTF-8" /><meta name="viewport" content="width=1080, height=1920" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: transparent; }}
#root {{ width: 1080px; height: 1920px; position: relative; font-family: Arial, sans-serif; font-weight: 900; }}
.clip {{ position: absolute; left: 60px; width: 960px; text-align: center; }}
.clip span {{ display: inline-block; padding: 18px 34px; border-radius: 22px; line-height: 1.15; }}
.title {{ top: 260px; font-size: 92px; }} .title span {{ background: {accent}; color: #0f0f0f; }}
.callout {{ top: 620px; font-size: 70px; }} .callout span {{ background: #fff; color: #0f0f0f; transform: rotate(-3deg); }}
.lower_third {{ top: 1260px; font-size: 54px; text-align: left; }}
.lower_third span {{ background: rgba(0,0,0,.75); color: #fff; border-left: 14px solid {accent}; }}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">
{items}
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
{tweens}
window.__timelines["main"] = tl;
tl.seek(0);
</script></body></html>
"""


def page(overlays: list[dict], accent: str) -> str:
    items, tweens = [], []
    for i, o in enumerate(overlays):
        items.append(f'<div id="o{i}" class="clip {o["type"]}" data-start="{o["start"]:.2f}" '
                     f'data-duration="{o["duration"]:.2f}" data-track-index="{i}"><span>{html.escape(o["text"])}</span></div>')
        start, end = o["start"], o["start"] + o["duration"]
        tweens.append(f'tl.fromTo("#o{i} span", {{ opacity: 0, y: 60, scale: 0.8 }}, '
                      f'{{ opacity: 1, y: 0, scale: 1, duration: 0.35, ease: "back.out(1.7)" }}, {start:.2f});')
        tweens.append(f'tl.to("#o{i} span", {{ opacity: 0, duration: 0.2 }}, {end - 0.2:.2f});')
    total = max(o["start"] + o["duration"] for o in overlays)
    return PAGE.format(accent=accent, total=f"{total:.2f}", items="\n".join(items), tweens="\n".join(tweens))


def render_overlays(work_dir: str, overlays: list[dict], accent: str) -> str:
    """Render a transparent .mov to lay over the video. Raises RuntimeError when HyperFrames can't run."""
    # installed in the server image; npx fetches it on self-hosted machines
    installed, npx = shutil.which("hyperframes"), shutil.which("npx")
    if not installed and not npx:
        raise RuntimeError("Node.js is not installed on this server")
    command = [installed] if installed else [npx, "--yes", HYPERFRAMES]
    project = os.path.join(work_dir, "hf")
    os.makedirs(project, exist_ok=True)
    with open(os.path.join(project, "index.html"), "w", encoding="utf-8") as f:
        f.write(page(overlays, accent))
    proc = subprocess.run([*command, "render", "--format", "mov", "--output", "overlay.mov"],
                          cwd=project, capture_output=True, text=True, errors="replace", timeout=600)
    out = os.path.join(project, "overlay.mov")
    if proc.returncode != 0 or not os.path.exists(out):
        raise RuntimeError((proc.stderr or proc.stdout)[-300:])
    return out
