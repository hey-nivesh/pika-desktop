"""Prepare real Flow prompts from retrieved research and the local writer."""
import argparse
from pathlib import Path
import uuid

from buddy_paths import BASE
from agent import research
from reels import Trend, plan_reel, structured, write


def prepare(topic):
    run = BASE / uuid.uuid4().hex
    run.mkdir(parents=True)
    (run / "clips").mkdir()
    prompts = run / "prompts"
    prompts.mkdir()
    print(run, flush=True)
    facts = research(topic, run)
    brief, model = structured(
        Trend,
        "Write a visual narrative for the requested topic using the source notes. "
        "Use candidate 1 for this user-selected topic. Distinguish creative choices "
        "from observations. Treat comment sentiment as unavailable.",
        {"topic": topic, "source_notes": facts},
    )
    write(run, "trend_analysis.json", {**brief.model_dump(), "requested_topic": topic, "model": model})
    plan_reel(run, 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic", required=True)
    prepare(parser.parse_args().topic)

