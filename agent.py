"""Local four-beat video agent. Run with Python 3.11 or later."""
import argparse
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import uuid
from chrome_profile import open_flow
from research import research

ROOT = Path(__file__).resolve().parent
HF = ROOT / "node_modules/hyperframes/bin/hyperframes.mjs"
MODELS = ["qwen2.5-coder-16k:latest", "qwen2.5-coder:7b"]
OLLAMA = "http://127.0.0.1:11434/api/"


BEAT_SCHEMA = {
    "type": "object", "required": ["beats"],
    "properties": {"beats": {
        "type": "array", "minItems": 4, "maxItems": 4,
        "items": {"type": "object", "required": ["title", "caption"],
                  "properties": {"title": {"type": "string", "maxLength": 55},
                                 "caption": {"type": "string", "maxLength": 130}}}
    }}
}

def validate(beats, count=4):
    if not isinstance(beats, list) or len(beats) != count:
        raise ValueError(f"Expected exactly {count} beats")
    for beat in beats:
        for key, words, chars in [("title", 8, 55), ("caption", 18, 130)]:
            value = beat.get(key) if isinstance(beat, dict) else None
            if not isinstance(value, str) or not value.strip() or len(value.split()) > words or len(value) > chars:
                raise ValueError(f"Each {key} needs 1–{words} words and at most {chars} characters")
    return beats


def ollama(endpoint, data=None, timeout=5):
    payload = json.dumps(data).encode() if data else None
    request = urllib.request.Request(OLLAMA + endpoint, payload, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def write_story(topic, facts, run, count=4):
    import copy
    schema = copy.deepcopy(BEAT_SCHEMA)
    schema["properties"]["beats"].update(minItems=count, maxItems=count)
    instruction = ("Write four explainer beats: hook, mechanism, twist, payoff. Use only supplied facts. "
                   "Return JSON with key beats containing four objects, each with title (1-8 words, max 55 "
                   "characters) and caption (1-18 words, max 130 characters).\n")
    instruction = instruction.replace("four", str(count)) + " Fit the hook and payoff within the available beats. "
    prompt = instruction + json.dumps({"topic": topic, "source_notes": facts})
    installed = {entry["name"] for entry in ollama("tags")["models"]}
    error = "Neither configured model is installed"
    for model, attempts in zip(MODELS, [3, 1]):
        if model not in installed:
            continue
        for attempt in range(attempts):
            response = ollama("generate", {"model": model, "prompt": prompt, "stream": False,
                              "format": schema, "options": {"temperature": 0.3, "num_ctx": 16384, "seed": 42}}, 600)
            (run / f"writer-{MODELS.index(model)}-{attempt}.json").write_text(
                json.dumps({"prompt": prompt, "response": response}), encoding="utf8")
            try:
                return validate(json.loads(response["response"])["beats"], count), model
            except (ValueError, KeyError, TypeError) as exc:
                error = str(exc)
                prompt += f"\nCorrect this validation error: {error}"
    raise ValueError(error)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser("recon", help="Open the real Google Flow workspace in Chrome")
    lookup = commands.add_parser("research-only")
    lookup.add_argument("--topic", required=True)
    run = commands.add_parser("run")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--topic")
    run.add_argument("--notes", type=Path, help="UTF-8 source notes for the local writer")
    args = parser.parse_args()
    if args.command == "recon":
        open_flow()
        return 0
    if args.command == "doctor":
        checks = {name: shutil.which(name) for name in ("node", "ffmpeg", "ffprobe")}
        checks["HyperFrames"] = HF.is_file()
        try:
            names = {m["name"] for m in ollama("tags")["models"]}
            checks.update({model: model in names for model in MODELS})
        except OSError as exc:
            checks["Ollama"] = f"Unavailable ({exc})"
        print(json.dumps(checks, indent=2))
        return int("Ollama" in checks or not all(checks.values()))
    run = ROOT / "runs" / uuid.uuid4().hex
    run.mkdir(parents=True)
    print(f"Run folder: {run}", flush=True)
    if args.command == "research-only":
        research(args.topic, run)
        print(run / "research.json")
        return 0
    if args.demo:
        beats, model = validate(json.loads((ROOT / "sample.json").read_text())), None
    else:
        facts = args.notes.read_text(encoding="utf-8-sig").strip() if args.notes else research(args.topic, run)
        if not facts:
            raise ValueError("Source notes are empty")
        (run / "sources.txt").write_text(facts, encoding="utf8")
        beats, model = write_story(args.topic, facts, run)
    (run / "script.json").write_text(json.dumps(beats, indent=2), encoding="utf8")
    composition = run / "composition"
    composition.mkdir()
    sections = [f"<article><h1>{html.escape(b['title'])}</h1><p>{html.escape(b['caption'])}</p></article>" for b in beats]
    (composition / "index.html").write_text((ROOT / "template.html").read_text().replace("<!--BEATS-->", "\n".join(sections)), encoding="utf8")
    shutil.copy(ROOT / "node_modules/gsap/dist/gsap.min.js", composition)
    draft = run / "render.mp4"
    browser = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
    if browser.is_file():
        os.environ.setdefault("HYPERFRAMES_BROWSER_PATH", str(browser))
    subprocess.run(["node", str(HF), "render", str(composition), "--fps", "24", "--output", str(draft)], check=True)
    final = run / "final.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(draft), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-t", "32", "-movflags", "+faststart", str(final)], check=True)
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(final)]))
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    if (video["width"], video["height"]) != (1080, 1920) or abs(float(video["duration"])-32) > .5 or not any(s["codec_type"] == "audio" for s in probe["streams"]):
        raise ValueError("Output failed stream validation")
    (run / "manifest.json").write_text(json.dumps({"topic": args.topic or "Why is the sky blue?", "model": model, "probe": probe}, indent=2), encoding="utf8")
    print(final)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))






