"""Prepare real Flow prompts from retrieved research and the local writer."""
import argparse
import json
from pathlib import Path
import uuid

from buddy_paths import BASE
from agent import research, write_story


def prepare(topic):
    run = BASE / uuid.uuid4().hex
    run.mkdir(parents=True)
    (run / "clips").mkdir()
    prompts = run / "prompts"
    prompts.mkdir()
    print(run, flush=True)
    facts = research(topic, run)
    beats, model = write_story(topic, facts, run)
    previous = "Open on the subject in its natural setting."
    for index, beat in enumerate(beats, 1):
        ending = f"Hold on the central subject after showing {beat['title']}."
        prompt = {
            "task": "Generate exactly one eight-second vertical video clip.",
            "shot_id": index, "duration_seconds": 8, "aspect_ratio": "9:16",
            "topic": topic, "scene": beat["title"], "action": beat["caption"],
            "style_ref": "Stylized scientific macro animation with soft rim lighting.",
            "palette": ["#102B34", "#F5BA53", "#97D6BB"],
            "camera": "Slow push toward the centered subject.",
            "continuity_from_previous": previous, "ends_with": ending,
            "negative": ["on-screen text", "logos", "watermarks"]
        }
        (prompts / f"{index}.json").write_text(json.dumps(prompt, indent=2), encoding="utf8")
        previous = ending
    (run / "script.json").write_text(json.dumps({"topic": topic, "model": model, "beats": beats}, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", required=True)
    prepare(parser.parse_args().topic)

