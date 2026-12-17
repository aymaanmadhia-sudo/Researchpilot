"""Generate voiceover MP3s for the demo video using edge-tts."""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NARRATION = ROOT / "scripts" / "demo_narration.json"
AUDIO_DIR = ROOT / "demo_assets" / "audio"
FFMPEG = ROOT / ".venv" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v9.0.2.exe"


def mp3_duration(path: Path) -> float:
    out = subprocess.run(
        [str(FFMPEG), "-i", str(path)], capture_output=True, text=True
    )
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out.stderr)
    if not m:
        raise RuntimeError(f"could not parse duration for {path}")
    h, mnt, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600 + mnt * 60 + s


async def main() -> None:
    cfg = json.loads(NARRATION.read_text(encoding="utf-8"))
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    import edge_tts

    durations = {}
    for scene in cfg["scenes"]:
        out = AUDIO_DIR / f"{scene['id']}.mp3"
        communicate = edge_tts.Communicate(
            scene["text"], voice=cfg["voice"], rate=cfg.get("rate", "+0%")
        )
        await communicate.save(str(out))
        durations[scene["id"]] = round(mp3_duration(out), 2)
        print(f"{scene['id']}: {durations[scene['id']]}s")

    (ROOT / "demo_assets" / "durations.json").write_text(
        json.dumps(durations, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    asyncio.run(main())
