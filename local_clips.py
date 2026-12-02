"""Render unfunded beats locally and publish validated clips in timeline order."""
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from agent import HF, ROOT, validate
from flow_worker import verify


def render_remaining(run, first, count):
    if not 1 <= first <= count <= 4:
        raise ValueError("Invalid local clip range")
    story = json.loads((run / "script.json").read_text(encoding="utf8"))
    beats = validate(story["beats"], count)
    clips = run / "agent-output" / "video-output"
    clips.mkdir(parents=True, exist_ok=True)
    for index in range(1, first):
        verify(clips / f"{index}.mp4", 8)
    remaining = beats[first - 1:]
    duration = len(remaining) * 8
    with tempfile.TemporaryDirectory(dir=run) as scratch:
        work = Path(scratch)
        composition = work / "composition"
        composition.mkdir()
        sections = []
        for beat in remaining:
            sections.append(f"<article><p>{html.escape(story['topic'])}</p>"
                            f"<h1>{html.escape(beat['title'])}</h1></article>")
        template = (ROOT / "template.html").read_text(encoding="utf8")
        template = template.replace('data-duration="32"', f'data-duration="{duration}"')
        template = template.replace("duration:32,", f"duration:{duration},")
        (composition / "index.html").write_text(template.replace("<!--BEATS-->", "\n".join(sections)), encoding="utf8")
        shutil.copy(ROOT / "node_modules/gsap/dist/gsap.min.js", composition)
        env = os.environ.copy()
        chrome = Path(env.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
        if chrome.exists():
            env.setdefault("HYPERFRAMES_BROWSER_PATH", str(chrome))
        render = work / "render.mp4"
        subprocess.run(["node", str(HF), "render", str(composition), "--fps", "24",
                        "--output", str(render)], env=env, check=True)
        for index in range(first, count + 1):
            output = clips / f"{index}.mp4"
            if output.exists():
                verify(output, 8)
                continue
            staged = work / f"{index}.mp4"
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(8 * (index-first)),
                            "-i", str(render), "-t", "8", "-an", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(staged)], check=True)
            verify(staged, 8)
            staged.rename(output)
