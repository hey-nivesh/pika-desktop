import json
import os
import subprocess
from pathlib import Path


def open_flow(name=None):
    local = Path(os.environ["LOCALAPPDATA"])
    state = local / "Google/Chrome/User Data/Local State"
    profiles = json.loads(state.read_text(encoding="utf8"))["profile"]["info_cache"]
    name = name or os.environ.get("AGENT_BUDDY_CHROME_PROFILE")
    if not name:
        folder=json.loads(state.read_text(encoding="utf8"))["profile"].get("last_used","Default")
        name=profiles.get(folder,{}).get("name",folder)
    matches = [folder for folder, p in profiles.items()
               if name.casefold() in {str(p.get(k, "")).casefold() for k in ("name", "gaia_name")}]
    if len(matches) > 1:
        name = name or os.environ.get("AGENT_BUDDY_CHROME_PROFILE")
    if not name:
        folder=json.loads(state.read_text(encoding="utf8"))["profile"].get("last_used","Default")
        name=profiles.get(folder,{}).get("name",folder)
    matches = [folder for folder in matches if profiles[folder].get("name") == "Your Chrome"]
    if len(matches) != 1:
        raise ValueError(f"Expected one Chrome profile named {name}, found {len(matches)}")
    roots = [Path(os.environ[k]) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if k in os.environ]
    chrome = next((p for r in roots if (p := r / "Google/Chrome/Application/chrome.exe").is_file()), None)
    if not chrome:
        raise ValueError("Chrome executable could not be located")
    subprocess.Popen([str(chrome), "--profile-directory=" + matches[0], "https://flow.google.com"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Opened Flow with Chrome profile {name} ({matches[0]})")


if __name__ == "__main__":
    open_flow()


