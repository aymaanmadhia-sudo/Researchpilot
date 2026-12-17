"""Mux the recorded webm with per-scene voiceover MP3s into a final MP4."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "demo_assets" / "video" / "raw"
AUDIO_DIR = ROOT / "demo_assets" / "audio"
OUT = ROOT / "demo_assets" / "ResearchPilot_Demo.mp4"
FFMPEG = ROOT / ".venv" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v9.0.2.exe"
LEAD_MS = 1200  # narration starts ~1.2s into each scene (after page transition)


def main() -> None:
    timeline = json.loads((ROOT / "demo_assets" / "timeline.json").read_text())
    video = max(RAW_DIR.glob("*.webm"))
    scenes = sorted(timeline.items(), key=lambda kv: kv[1])

    cmd = [str(FFMPEG), "-y", "-i", str(video)]
    fc_parts = []
    labels = []
    for idx, (scene, offset) in enumerate(scenes, start=1):
        mp3 = AUDIO_DIR / f"{scene}.mp3"
        cmd += ["-i", str(mp3)]
        ms = int(offset * 1000) + LEAD_MS
        fc_parts.append(f"[{idx}:a]adelay=delays={ms}:all=1[a{idx}]")
        labels.append(f"[a{idx}]")

    n = len(scenes)
    fc_parts.append(
        "".join(labels) + f"amix=inputs={n}:normalize=0:duration=longest[aout]"
    )
    cmd += [
        "-filter_complex", ";".join(fc_parts),
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k",
        str(OUT),
    ]
    print(" ".join(cmd[:8]), "...")
    subprocess.run(cmd, check=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
