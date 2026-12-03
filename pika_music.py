"""Open the user's Liked Songs collection in ordinary Brave."""
import os
from pathlib import Path
import shutil
import subprocess

URL = "https://open.spotify.com/collection/tracks"


def open_music():
    candidates = [Path(os.environ[key]) / "BraveSoftware/Brave-Browser/Application/brave.exe"
                  for key in ("ProgramFiles","ProgramFiles(x86)","LOCALAPPDATA") if key in os.environ]
    executable = next((str(p) for p in candidates if p.is_file()), None) or shutil.which("brave.exe")
    if not executable:
        raise OSError("Install Brave to open your Spotify Liked Songs.")
    subprocess.Popen([executable, URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result = subprocess.run(["powershell.exe","-NoProfile","-File",str(Path(__file__).with_name("spotify-play.ps1"))],
                            capture_output=True, text=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    return result.stdout.strip() if result.returncode==0 and result.stdout.strip() else "Liked Songs opened in Brave. Use Play in Spotify."
