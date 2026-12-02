"""Shared, run-scoped desktop notifications and approval requests."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
from buddy_paths import BASE


def event(run, message):
    with (run / "activity.jsonl").open("a", encoding="utf8") as stream:
        stream.write(json.dumps({"time": datetime.now().strftime("%H:%M:%S"), "message": message}) + "\n")


def publish(path, data):
    temp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temp.write_text(json.dumps(data), encoding="utf8")
    temp.replace(path)


def launch():
    subprocess.Popen([str(Path(sys.executable).with_name("pythonw.exe")), str(ROOT/"buddy.pyw")],
                     cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)


def approve(run, index, count):
    token = uuid4().hex
    request = run / "approval.json"
    response = run / f"decision-{token}.json"
    shot = json.loads((run/"prompts"/f"{index}.json").read_text(encoding="utf8"))
    question = f"Generate clip {index} of {count} for 24 Flow credits?"
    publish(request, {"id": token, "question": question, "detail": shot["action"]})
    try:
        event(run, question)
        launch()
        while not (run/"STOP").exists():
            if response.exists():
                accepted = json.loads(response.read_text()) is True
                event(run, "Generation approved." if accepted else "Generation declined.")
                return accepted
            time.sleep(.4)
        return False
    finally:
        request.unlink(missing_ok=True)
        response.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(0 if approve(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])) else 2)

