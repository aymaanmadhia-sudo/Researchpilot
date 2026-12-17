"""Edit thane.mp4: cut waiting/blank segments, add voiceover, output MP4.

Segments were identified by detecting the active sidebar nav highlight
(dark band position) plus frame-motion analysis for static/waiting parts.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(r"C:\Users\Aymaan Madhia\Downloads\thane.mp4")
OUT_DIR = ROOT / "demo_assets" / "thane_edit"
AUDIO_DIR = OUT_DIR / "audio"
OUT = Path(r"C:\Users\Aymaan Madhia\Downloads\thane_edited.mp4")
FFMPEG = ROOT / ".venv" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v9.0.2.exe"

# (start, end) in SOURCE seconds — keep ranges
SEGMENTS = [
    (0, 12),     # dashboard intro
    (14, 18),    # discover: typing query
    (28, 50),    # discover: results (cut ~10s search wait)
    (54, 66),    # library
    (78, 104),   # reader: ask + answer
    (112, 122),  # reader: citations / page jump
    (122, 140),  # compare
    (190, 206),  # gaps explorer (cut redundant loop + blanks)
    (220, 232),  # feasibility
    (234, 248),  # profile / outro
]

# narration id -> (text, segment_index_it_belongs_to)
NARRATION = {
    "intro": (
        "Welcome to ResearchPilot — an AI-powered research workbench that helps "
        "students discover relevant papers, understand complex literature, compare "
        "methodologies, explore research gaps, and check whether a research idea is feasible.",
        0,
    ),
    "discover": (
        "Here the student searches for lightweight object detection. ResearchPilot "
        "queries OpenAlex, arXiv, and Semantic Scholar together, then ranks results "
        "by fit to the student's profile — not just keywords.",
        1,
    ),
    "library": (
        "In the library, every paper goes through a full ingestion pipeline: page-by-page "
        "text extraction, OCR fallback for scans, section detection, semantic chunking, "
        "and hybrid FAISS plus BM25 indexing.",
        3,
    ),
    "reader": (
        "The AI Paper Reader pairs the PDF with a chat assistant. Answers are grounded "
        "in the paper's own chunks with page-level citations — each verified by a "
        "natural language inference model, so the page reference can be trusted.",
        4,
    ),
    "compare": (
        "Compare Papers builds an eight-dimension matrix across multiple papers — "
        "architecture, datasets, metrics, and acknowledged limitations — with claims "
        "validated against the source text.",
        6,
    ),
    "gaps": (
        "The Gap Explorer clusters the limitations that authors themselves acknowledge, "
        "builds a knowledge graph, and generates candidate research questions checked "
        "against live literature to filter out already-solved ideas.",
        7,
    ),
    "feasibility": (
        "Finally, Feasibility scores an idea transparently — knowledge fit, weekly "
        "hours, and compute resources — then writes a tailored learning roadmap.",
        8,
    ),
    "profile": (
        "Everything is personalized to the researcher's profile. ResearchPilot — "
        "from literature discovery all the way to a validated research plan. Thanks for watching.",
        9,
    ),
}

VOICE = "en-US-GuyNeural"


def mp3_duration(path: Path) -> float:
    out = subprocess.run([str(FFMPEG), "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out.stderr)
    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return h * 3600 + mn * 60 + s


async def make_audio() -> dict[str, float]:
    import edge_tts

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    durs = {}
    for nid, (text, _seg) in NARRATION.items():
        out = AUDIO_DIR / f"{nid}.mp3"
        await edge_tts.Communicate(text, voice=VOICE).save(str(out))
        durs[nid] = mp3_duration(out)
        print(f"audio {nid}: {durs[nid]:.1f}s")
    return durs


def build_cmd(durs: dict[str, float]) -> list[str]:
    # output-timeline offset for each segment = sum of previous durations
    seg_durs = [e - s for s, e in SEGMENTS]
    offsets = []
    acc = 0.0
    for d in seg_durs:
        offsets.append(acc)
        acc += d

    cmd = [str(FFMPEG), "-y", "-i", str(SRC)]
    narr_ids = list(NARRATION.keys())
    for nid in narr_ids:
        cmd += ["-i", str(AUDIO_DIR / f"{nid}.mp3")]

    fc = []
    vlabels = []
    for i, (s, e) in enumerate(SEGMENTS):
        fc.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}]")
        vlabels.append(f"[v{i}]")
    fc.append("".join(vlabels) + f"concat=n={len(SEGMENTS)}:v=1:a=0[vc]")

    alabels = []
    for j, nid in enumerate(narr_ids, start=1):
        seg_idx = NARRATION[nid][1]
        ms = int(offsets[seg_idx] * 1000) + 300
        fc.append(f"[{j}:a]adelay=delays={ms}:all=1[a{j}]")
        alabels.append(f"[a{j}]")
    fc.append(
        "".join(alabels)
        + f"amix=inputs={len(narr_ids)}:normalize=0:duration=longest[aout]"
    )

    cmd += [
        "-filter_complex", ";".join(fc),
        "-map", "[vc]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k",
        str(OUT),
    ]
    return cmd


def main() -> None:
    durs = asyncio.run(make_audio())
    (OUT_DIR / "durations.json").write_text(json.dumps(durs, indent=2))
    cmd = build_cmd(durs)
    print("segments:", SEGMENTS)
    print("running ffmpeg...")
    subprocess.run(cmd, check=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
