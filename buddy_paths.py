import os
from pathlib import Path

BASE = Path(os.environ.get("AGENT_BUDDY_RUNS") or (
    Path("D:/agentic-video/runs") if Path("D:/").is_dir() else
    Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LocalVideoAgent" / "runs"
))
