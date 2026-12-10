"""Run-directory entry points for locked Reels jobs."""
import json
import os
from pathlib import Path
import shutil
import subprocess

from flow_worker import assemble, verify
from reels import Clip


def validate_plan(run):
    story=json.loads((run/"script.json").read_text(encoding="utf8"))
    previous=None
    for index,raw in enumerate(story["clips"],1):
        saved=json.loads((run/"prompts"/f"{index}.json").read_text(encoding="utf8"))
        clip=Clip.model_validate(saved)
        if saved!=raw or clip.shot_id!=index or raw["master_context"]!=story["master_context"]:
            raise ValueError(f"Prompt {index} diverges from the locked storyboard")
        if previous and clip.continuity_bridge!=previous:
            raise ValueError(f"Broken continuity at clip {index}")
        previous=clip.end_state
    if not previous or previous!=story["clips"][0]["continuity_bridge"]:
        raise ValueError("Closing pose must match the opening")


def normalized(path):
    video=next(s for s in verify(path,8) if s["codec_type"]=="video")
    from fractions import Fraction
    if (video["width"],video["height"])!=(1080,1920) or Fraction(video["avg_frame_rate"])!=24:
        raise ValueError(f"Expected normalized 1080x1920 24fps clip: {path}")


def ingest(source,target):
    verify(source,8)
    output=target.with_suffix(".normalizing.mp4")
    subprocess.run(["ffmpeg","-y","-nostdin","-loglevel","error","-i",str(source),"-vf",
                    "fps=24,scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1",
                    "-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-ar","48000",str(output)],check=True)
    normalized(output)
    os.replace(output,target)


def merge_job(run):
    state=json.loads((run/"pipeline_state.json").read_text())
    paths=[]
    for i in range(1,state["count"]+1):
        clip=state["clips"][str(i)]
        if clip["status"]!="downloaded":
            raise ValueError(f"Clip {i} is incomplete")
        path=run/"clips"/f"clip_{i:03}_{clip['account']}.mp4"
        normalized(path)
        paths.append(path)
    if set((run/"clips").glob("clip_*.mp4")) != set(paths):
        raise ValueError("Unexpected or duplicate sequence files in clips directory")
    assemble(run,len(paths),sources=paths)
    temp=run/"final_reel.tmp.mp4"
    shutil.copyfile(run/"agent-output/final-output/final.mp4",temp)
    verify(temp,8*len(paths))
    temp.replace(run/"final_reel.mp4")
