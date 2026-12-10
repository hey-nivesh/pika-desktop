# Pika for Windows

A small animated desktop companion with local Qwen chat, browser-aware answers, and a video production worker. Pika stays above your windows, can hide in the notification area, and starts at Windows sign-in.

## Install on another PC

Use Windows 10 or 11 with Python 3.11 or newer (including Tk and the `py` launcher), Node.js 22.18 or newer and npm, Google Chrome, Ollama, and FFmpeg with ffprobe and the subtitles filter. Git is needed to clone the repository. Open PowerShell inside the cloned folder and run:

```powershell
npm.cmd ci
py -m pip install -r requirements-buddy.txt
ollama pull qwen2.5-coder:7b
py -m unittest
.\install-buddy.ps1
```

The installer creates Start menu and Startup shortcuts for the current user. Keep the clone in its installed location. If you move it, rerun the installer. The app accepts the stock 7B model above and prefers the optional local alias `qwen2.5-coder-16k:latest` when installed. To inspect the environment run `py agent.py doctor`; it reports both configured models individually. A missing optional alias does not prevent using the stock model.

## Chat and browser research

Hover over the character and choose **Ask me anything**. Each response has a **Copy** button that copies its Markdown, including lists, code blocks, and source URLs. Select text and press Ctrl+C for a smaller excerpt.

| Mode | Behavior |
| --- | --- |
| Auto | Routes ordinary questions to local chat. Wording such as “latest”, “best”, or “look up” triggers search. “Deep research” requests a broader review. “This page” or “my tab” requests browser context. |
| Local | Answers with Ollama and chat history. Choose this mode for private or offline questions. |
| Web | Searches Google in a separate Chrome session and reads up to three public source pages. If Google returns no readable results, it tries Wikipedia search and linked references. Sources are listed below the answer. |
| Deep | Tries an additional query, reads up to five source domains, and requires at least two. Sources can disagree. Verify important claims against the links. |
| Page | Focus the browser tab you mean, then open Pika and ask about it. Pika requests visible accessibility text from that window. Chrome, Edge, Brave, and Firefox are supported where the page exposes accessible text. Images, video, protected pages and some editors may have little usable text. |

While it works, the chat shows its current phase and the character changes gestures for reading, searching, and thinking. Drag the character to move it. Right-click for Activity or Hide Pika. Click the Pika taskbar button, orange tray icon, or Start menu shortcut to restore it. Approvals remain pending while hidden.

### What stays local

Qwen runs through Ollama on 127.0.0.1. Chat history and active-page excerpts are held in memory. Pika remembers a recent browser window handle, and reads page text only for page-context questions. It excludes editable fields from extraction. It does not copy your browser profile into the repository or send captured page text to search providers. Web and Deep send the current search question to external search services and visit public sites. Flow receives the generation prompts you approve. Offline questions belong in Local mode.

## Produce a video

Choose **Start video** or run `py start`. The terminal prints the run folder. The worker checks live Hacker News trends, retrieves supporting published abstracts, and asks local Qwen to write the script. For first-time Flow setup, manually sign in in the dedicated regular Chrome window, then close that window after reaching the project list.

Flow budgets one eight-second clip per 24 credits, capped at four. Each paid submission asks for approval. The worker downloads each original MP4 before submitting the next. If credit is insufficient it can render motion graphics locally through HyperFrames. Inspect the run checkpoint before retrying an uncertain paid submission.

The default run root is D:/agentic-video/runs on computers with a D: drive. Otherwise it is %LOCALAPPDATA%/LocalVideoAgent/runs. To override it, set the user environment variable AGENT_BUDDY_RUNS to an absolute directory and relaunch Pika. Within a run:

- research.json and topic.json hold the evidence and selected topic.
- script.json and prompts/ hold the story and generation inputs.
- run.log and activity.jsonl track progress.
- agent-output/video-output/ holds the sequentially numbered original clips.
- agent-output/final-output/final.mp4 is the captioned export. final_nocaptions.mp4 is the clean version.

## Troubleshooting

- Check `ollama list`, `node --version`, `ffmpeg -version`, and `ffprobe -version` in the terminal. Restart Pika after changing PATH.
- If Google or a publisher restricts automated access, Pika can use the named fallback or report that sources were unavailable. For a page you can open yourself, use Page mode.
- If page context is empty, bring the browser to the foreground briefly, then switch back. Page mode does not use OCR.
- If a worker is running, a second `py start` reports its log path. A STOP file in the run directory prevents the next submission.
- To disable sign-in startup, remove Pika.lnk from shell:startup. Right-click the companion or tray icon and choose Quit Pika to close it.
- Run `py -m unittest` and `node --test flow-download.test.mjs` to check the local code without paying Flow credits.

The repository contains the software. Install dependencies, models, and the dedicated Flow login separately on each PC.


### Music

Hover over Pika and click **♫ Music**, or select **Music · Liked Songs** in the tray. Pika opens https://open.spotify.com/collection/tracks in your regular Brave browser. If Spotify exposes the collection playback control, Pika requests playback. Otherwise use Play on that page. Spotify sign-in and playback remain in Brave.

## Instagram Reels and account pools

Install the Python dependencies with `py -m pip install -r requirements-buddy.txt`. The video worker also needs Chrome, the project's Node dependencies, FFmpeg, FFprobe and a configured local Ollama model.

For pooled generation, copy `accounts.example.json` to `accounts.json`. Give each entry a unique ID such as `acc1` and exactly one dedicated Chrome profile directory or Playwright storage-state file. Paths are relative to the project. For a profile directory, open Chrome with that directory as its user-data directory, sign in to Flow yourself, and close that browser before running the worker. Keep session material under the ignored `auth_profiles/` folder. Refresh expired sessions manually.

Run `py start`. Research records a ranked audio feed, observed daily growth, available visual-format examples and retrieval time in `trends.json`. For comment analysis, optionally supply `PIKA_IG_TOKEN` and comma-separated `PIKA_IG_MEDIA_IDS` for media the token can read. Without a sample, the brief labels sentiment unavailable. Research uses online sources and local Ollama inference. Generation sends the approved prompts to Google Flow.

Each pooled job lives under `output/<job_id>/`. Inspect `trend_analysis.json` for the hook and narrative, `script.json` for the character bible and beats, and `prompts/` for the exact per-clip JSON. The default pooled storyboard contains four eight-second portrait clips. Pika requests approval before each paid submission.

`pipeline.jsonl` records credit observations, switches, downloads and the final path. A low balance or confirmed quota rejection moves the same clip to the next account. If all accounts are exhausted, replenish an account or append another account and run `py start --resume "output/<job_id>"`. Preserve existing account IDs and order. An ambiguous submission stays associated with its original project so restarting cannot silently spend twice.

Completed clips appear in `clips/` with names such as `clip_003_acc2.mp4`. Once every checkpointed clip passes media validation, the worker assembles the numbered sequence with audio and captions into `final_reel.mp4`. Without an accounts file the existing single-profile workflow remains available.
