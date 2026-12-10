"""Generate sequential Flow clips and assemble a verified vertical MP4."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time


from setup_flow import NEVER, PORTRAIT, ui, wait_line


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)
    ]))["streams"]


def verify(path, seconds):
    streams = probe(path)
    video = next((s for s in streams if s["codec_type"] == "video"), {})
    if not video or video["width"] >= video["height"] or abs(float(video.get("duration", 0)) - seconds) > .5:
        raise ValueError(f"Expected a vertical {seconds}-second video: {path}")
    return streams


def assemble(run, count=None, sources=None):
    output = run / "agent-output"
    clips = output / "video-output"
    if count is None:
        numbers = sorted(int(p.stem) for p in clips.glob("*.mp4") if p.stem.isdecimal())
        if not numbers or numbers != list(range(1, len(numbers) + 1)):
            raise ValueError("Expected consecutive clips starting with 1.mp4")
        count = len(numbers)
    final = output / "final-output"
    final.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=final) as staging:
        stage = Path(staging)
        for i in range(1, count + 1):
            source = sources[i-1] if sources is not None else clips / f"{i}.mp4"
            streams = verify(source, 8)
            cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(source)]
            audio = "0:a:0"
            if not any(s["codec_type"] == "audio" for s in streams):
                cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
                audio = "1:a:0"
            cmd += ["-map", "0:v:0", "-map", audio, "-vf",
                    "fps=24,scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=1",
                    "-af", "aresample=48000,apad", "-ac", "2", "-t", "8", "-c:v", "libx264",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", str(stage / f"{i}.mp4")]
            subprocess.run(cmd, check=True)
        (stage / "list.txt").write_text("".join(f"file '{i}.mp4'\n" for i in range(1, count + 1)), encoding="ascii")
        result = stage / "final.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "concat", "-i", str(stage / "list.txt"),
                        "-c", "copy", "-movflags", "+faststart", str(result)], check=True)
        streams = verify(result, 8 * count)
        if not any(s["codec_type"] == "audio" for s in streams):
            raise ValueError("Missing final audio track")
        script = run / "script.json"
        if script.exists():
            story = json.loads(script.read_text(encoding="utf8"))
            beats = story["beats"] if isinstance(story, dict) else story
            if len(beats) != count:
                raise ValueError("Caption count differs from the number of clips")
            def stamp(seconds):
                return f"00:00:{seconds:02},000"
            captions = []
            for index, beat in enumerate(beats):
                line = " ".join(beat["caption"].split())
                captions.append(f"{index+1}\n{stamp(index*8)} --> {stamp((index+1)*8)}\n{line}\n")
            (stage / "captions.srt").write_text("\n".join(captions), encoding="utf8")
            style = "FontName=Arial,FontSize=14,Bold=1,Outline=2,Alignment=2,MarginV=58"
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", "final.mp4",
                            "-vf", f"subtitles=captions.srt:force_style='{style}'", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart",
                            "captioned.mp4"], cwd=stage, check=True)
            verify(stage / "captioned.mp4", 8 * count)
            result.replace(final / "final_nocaptions.mp4")
            result = stage / "captioned.mp4"
        result.replace(final / "final.mp4")
    print(final / "final.mp4")


def project():
    address = ui("Project").strip()
    if not address.startswith("https://"):
        address = "https://" + address
    if not re.fullmatch(r"https://flow\.google\.com/project/[a-fA-F0-9-]+/?", address):
        raise ValueError("Open the intended Flow project in Your Chrome")
    return address.rstrip("/")


def download_rows(query, params=()):
    # Chrome holds an exclusive SQLite lock. Read only between rollback-journal
    # transactions and discard reads spanning a database change.
    history = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data/Default/History"
    journal = history.with_name("History-journal")
    wal = history.with_name("History-wal")

    def version():
        if wal.exists() and wal.stat().st_size:
            return None
        if journal.exists():
            with journal.open("rb") as handle:
                if any(handle.read(8)):
                    return None
        with history.open("rb") as stream:
            return (stream.read(100), history.stat().st_mtime_ns)

    for _ in range(20):
        initial = version()
        if initial is not None:
            with closing(sqlite3.connect(history.as_uri() + "?immutable=1&mode=ro", uri=True)) as db:
                rows = db.execute(query, params).fetchall()
            if initial == version():
                return rows
        time.sleep(.25)
    raise RuntimeError("Chrome download database is busy or uses a write-ahead log")


def downloads(after, project_url):
    rows = download_rows("SELECT id,target_path,tab_url FROM downloads WHERE id > ? AND state=1", (after,))
    return [(i, Path(p)) for i,p,tab in rows if tab and
            tab.split("?")[0].split("#")[0].rstrip("/") == project_url and Path(p).suffix.lower() == ".mp4"]


def download_marker():
    return download_rows("SELECT coalesce(max(id),0) FROM downloads")[0][0]

def save(path, data):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data, indent=2), encoding="utf8")
    pending.replace(path)


def guard(remaining):
    ui("Select", "Agent settings")
    try:
        panel = ui()
        if f"ControlType.Button {PORTRAIT}" not in panel.splitlines():
            raise ValueError("Expected portrait, Omni 1.2 Flash, and one output")
        ui("Select", NEVER)
    finally:
        ui("Select", "Back")
    ui("Select", "Account details")
    try:
        account = ui()
        match = re.search(r"ControlType.Hyperlink ([\d,]+) Google Flow credits", account)
        needed = 24 * remaining + 24
        if not match or int(match[1].replace(",", "")) < needed:
            raise ValueError(f"Insufficient or unreadable Flow balance; {needed} credits required")
    finally:
        ui("Select", "Account details")
    prices = set(re.findall(r"\b(\d+) (?:Google Flow )?credits per (?:generation|video|clip)\b", panel+"\n"+account+"\n"+ui(), re.I))
    if len(prices) != 1 or int(next(iter(prices))) > 24:
        raise ValueError("A unique on-screen per-video price at or below 24 credits could not be verified")


def wait_for(run, check, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if (run / "STOP").exists():
            raise ValueError("Run stopped")
        value = check()
        if value:
            return value
        time.sleep(1)
    raise TimeoutError("Flow timed out; checkpoint retained")


def generate(run):
    run = run.resolve(strict=True)
    prompts = [run / "prompts" / f"{i}.json" for i in range(1, 5)]
    contents = [json.loads(p.read_text(encoding="utf8")) for p in prompts]
    for i, prompt in enumerate(contents, 1):
        if (prompt["shot_id"],prompt["duration_seconds"],prompt["aspect_ratio"]) != (i,8,"9:16"):
            raise ValueError(f"Invalid clip {i}")
    clips = run / "agent-output/video-output"
    clips.mkdir(parents=True, exist_ok=True)
    checkpoint = clips.parent / "flow-state.json"
    url = project()
    state = json.loads(checkpoint.read_text()) if checkpoint.exists() else {"project":url, "prompts":contents,"shots":{}}
    if state["project"] != url or state["prompts"] != contents:
        raise ValueError("Project or prompts changed since checkpoint")
    for i, path in enumerate(prompts, 1):
        shot = state["shots"].get(str(i))
        target = clips / f"{i}.mp4"
        if target.exists():
            if not shot or "download" not in shot:
                raise ValueError(f"Untracked clip: {target}")
            verify(target, 8)
            continue

        def check_project():
            if project() != url or (run / "STOP").exists():
                raise ValueError("Project changed or STOP requested")

        check_project()
        if shot is None:
            guard(5-i)
            download_marker()
            before = json.loads(ui("Cards"))
            if len(before) != i-1:
                raise ValueError("Unexpected number of videos in this project")
            shot = {"before":before}
            ui("Fill", str(path))
            check_project()
            state["shots"][str(i)] = shot
            save(checkpoint,state)  # Persist intent before the only credit-spending action.
            ui("Select","Start generation")

        def new_card():
            check_project()
            current = json.loads(ui("Cards"))
            delta = Counter(current) - Counter(shot["before"])
            if not delta:
                return None
            if len(delta)!=1 or sum(delta.values())!=1 or Counter(shot["before"])-Counter(current):
                raise ValueError("Ambiguous change to generated videos")
            return next(iter(delta))

        if "marker" not in shot:
            title = wait_for(run, new_card, 600)
            ui("More",title)
            wait_line(r"^ControlType.(?:MenuItem|Button) Download$")
            shot["marker"] = download_marker()
            save(checkpoint,state)
            ui("Select","Download")

        def completed():
            matches = downloads(shot["marker"],url)
            if len(matches)>1:
                raise ValueError("Multiple completed downloads for the project")
            return matches[0][1] if matches else None

        source = wait_for(run, completed, 180)
        partial = target.with_suffix(".partial.mp4")
        shutil.copyfile(source, partial)
        verify(partial,8)
        shot["download"] = str(source)
        save(checkpoint,state)
        partial.replace(target)
    assemble(run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run",type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live",action="store_true")
    mode.add_argument("--assemble-only",action="store_true")
    args = parser.parse_args()
    # A process-scoped lock prevents two invocations racing one run.
    import msvcrt
    with (args.run / ".flow-worker.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        if args.live:
            generate(args.run)
        else:
            assemble(args.run)
