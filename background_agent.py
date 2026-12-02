"""Background research, local writing, and Flow job lifecycle."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

from agent import ROOT, ollama, write_story
from flow_worker import assemble, verify
from research import fetch, research

from buddy_paths import BASE


def discover(run):
    feed = fetch("https://hn.algolia.com/api/v1/search", {"tags":"front_page", "hitsPerPage":60})
    hits = sorted(feed["hits"], key=lambda h: h.get("points") or 0, reverse=True)
    topics = {
        "neural net": "neural networks", "solar": "solar cells", "battery": "battery storage",
        "telescope": "space telescope", "robot": "robotics", "quantum": "quantum computing",
        "volcano": "volcanology", "fusion": "nuclear fusion", "superconduct": "superconductivity",
        "webassembly": "WebAssembly", "semiconductor": "semiconductors", "compiler": "compiler optimization",
        "deepcrossattention": "attention mechanisms", "ocean": "ocean circulation",
    }
    candidates = []
    for hit in hits:
        for keyword, topic in topics.items():
            if keyword in hit["title"].lower():
                candidates.append(dict(topic=topic,title=hit["title"],points=hit.get("points"),
                                       thread="https://news.ycombinator.com/item?id="+hit["objectID"],url=hit.get("url")))
                break
    report = {"retrieved":datetime.now(timezone.utc).isoformat(),"feed":"Hacker News front page","candidates":candidates}
    (run/"trends.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    attempted=set()
    for entry in candidates:
        topic=entry["topic"]
        if topic in attempted:
            continue
        attempted.add(topic)
        try:
            facts=research(topic,run)
        except ValueError:
            continue
        (run/"topic.json").write_text(json.dumps(entry,indent=2),encoding="utf8")
        (run/"sources.txt").write_text(facts,encoding="utf8")
        print("Researched:",topic,flush=True)
        return
    raise RuntimeError("No supported trending topic met the evidence threshold")


def plan(run, count):
    if not 1 <= count <= 4:
        raise ValueError("Expected 1–4 clips")
    topic=json.loads((run/"topic.json").read_text(encoding="utf8"))["topic"]
    facts=(run/"sources.txt").read_text(encoding="utf8")
    beats,model=write_story(topic,facts,run,count)
    (run/"script.json").write_text(json.dumps({"model":model,"topic":topic,"beats":beats},indent=2),encoding="utf8")
    directory=run/"prompts"
    directory.mkdir(exist_ok=True)
    for i,beat in enumerate(beats,1):
        prompt={"task":"Generate one 8-second vertical explainer clip.", "duration_seconds":8,
                "aspect_ratio":"9:16","shot_id":i,"topic":topic,"scene":beat["title"],
                "action":beat["caption"],"narration":beat["caption"],
                "style":"Scientific motion graphics, midnight blue, teal and amber. Center the subject.",
                "continuity_from_previous":beats[i-2]["title"] if i>1 else "Opening shot",
                "negative":["logos","watermarks","on-screen typography"]}
        (directory/f"{i}.json").write_text(json.dumps(prompt,indent=2),encoding="utf8")
    print(f"Wrote {count} clip prompts with {model}",flush=True)


def worker(run=None):
    import errno
    import msvcrt
    from uuid import uuid4

    BASE.mkdir(parents=True, exist_ok=True)
    owner = BASE / ".background-worker.json"
    with (BASE / ".background-worker.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno != errno.EACCES:
                raise
            message = "A video worker is already running."
            try:
                details = json.loads(owner.read_text(encoding="utf8"))
                message += f" Progress: {details['run']}/run.log"
            except (OSError, ValueError, KeyError):
                pass
            print(message, flush=True)
            return
        run = run or BASE / uuid4().hex
        run.mkdir(parents=True, exist_ok=True)
        pending = owner.with_suffix(".tmp")
        pending.write_text(json.dumps({"pid":os.getpid(),"run":str(run)}),encoding="utf8")
        pending.replace(owner)
        with (run / "run.log").open("a", encoding="utf8") as log:
            print(f"Started job {os.getpid()}. Progress: {run / 'run.log'}", flush=True)
            os.dup2(log.fileno(), sys.stdout.fileno())
            os.dup2(log.fileno(), sys.stderr.fileno())
        from buddy_events import event
        event(run, "Researching trending topics and checking sources.")
        discover(run)
        event(run, "Research complete. Checking the Flow workspace.")
        try:
            ollama("tags")
        except OSError:
            import time
            subprocess.Popen([shutil.which("ollama") or "ollama","serve"],creationflags=subprocess.CREATE_NO_WINDOW)
            for _ in range(30):
                try:
                    ollama("tags")
                    break
                except OSError:
                    time.sleep(1)
        subprocess.run(["node","background-flow.mjs",str(run)],cwd=ROOT,check=True, stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=sys.stderr,
                       env={**os.environ,"AGENT_PYTHON":sys.executable})


if __name__=="__main__":
    command,*rest=sys.argv[1:]
    path=Path(rest[0]) if rest else None
    args=rest[1:]
    if command=="worker":
        try:
            worker(path)
        except Exception as exc:
            from buddy_events import event
            owner = BASE / ".background-worker.json"
            if owner.exists():
                details = json.loads(owner.read_text(encoding="utf8"))
                if details["pid"] == os.getpid():
                    event(Path(details["run"]), f"Run stopped: {exc}")
            raise
    elif command=="plan":
        plan(path,int(args[0]))
    elif command=="verify":
        verify(path,8)
    elif command=="local-clips":
        from local_clips import render_remaining
        render_remaining(path,int(args[0]),int(args[1]))
    elif command=="assemble":
        assemble(path,int(args[0]))





