"""Create a fresh project and verify its configuration in the active Flow tab."""
import re
import subprocess
import time
from pathlib import Path

UI = Path(__file__).with_name("flow-ui.ps1")
NEVER = "Never Agent will generate media and spend credits automatically."
PORTRAIT = "Video defaults Omni 1.2 Flash, 9:16, 1 output"


def ui(action="Inspect", label=None):
    cmd = ["pwsh.exe", "-NoProfile", "-File", str(UI), action]
    if label:
        cmd.append(label)
    return subprocess.check_output(cmd, encoding="utf8", errors="replace")


def wait_line(pattern):
    limit = time.monotonic() + 30
    while time.monotonic() < limit:
        match = re.search(pattern, ui(), re.MULTILINE)
        if match:
            return match
        time.sleep(.3)
    raise RuntimeError(f"Flow did not expose the expected control: {pattern}")


def setup():
    if "ControlType.Button Home" in ui().splitlines():
        ui("Select", "Home")
    wait_line(r"^ControlType.Button New project$")
    ui("Select", "New project")
    wait_line(r"^ControlType.Button Agent settings$")
    ui("Select", "Agent settings")
    wait_line(r"^ControlType.RadioButton Never ")
    ui("Select", NEVER)
    current = wait_line(r"^ControlType.Button (Video defaults Omni 1\.2 Flash, (?:16:9|9:16), 1 output)$")
    ui("Select", current[1])
    ui("Select", "9:16")
    ui("Select", "x1")
    ui("Select", "Back")
    wait_line("^ControlType.Button " + re.escape(PORTRAIT) + "$")
    ui("Select", "Back")
    wait_line(r"^ControlType.Edit What do you want to create\?$")
    ui("Select", "Account details")
    try:
        balance = int(wait_line(r"^ControlType.Hyperlink ([\d,]+) Google Flow credits$")[1].replace(",", ""))
    finally:
        ui("Select", "Account details")
    if balance < 120:
        raise SystemExit(f"Project ready. Balance {balance}; required 120. No prompts sent.")
    print(f"Project ready. Balance {balance}. Verify the displayed per-clip price before submission.")


if __name__ == "__main__":
    setup()

