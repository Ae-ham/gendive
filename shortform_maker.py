#!/usr/bin/env python3
"""SRT 기반 자동 숏폼 클립 생성기."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import pathlib
import re
import subprocess
from typing import Iterable, List


EXCITING_WORDS = {
    "대박",
    "충격",
    "미쳤",
    "핵심",
    "꿀팁",
    "반전",
    "레전드",
    "와",
    "진짜",
    "important",
    "must",
    "secret",
    "wow",
}

CTA_WORDS = {
    "구독",
    "좋아요",
    "댓글",
    "저장",
    "share",
    "follow",
    "subscribe",
    "like",
}


@dataclasses.dataclass
class Caption:
    index: int
    start_sec: float
    end_sec: float
    text: str


@dataclasses.dataclass
class CandidateClip:
    start_sec: float
    end_sec: float
    score: float
    reason: str


def parse_timestamp(ts: str) -> float:
    # 00:00:12,500
    hms, ms = ts.split(",")
    h, m, s = hms.split(":")
    delta = dt.timedelta(hours=int(h), minutes=int(m), seconds=int(s), milliseconds=int(ms))
    return delta.total_seconds()


def parse_srt(path: pathlib.Path) -> List[Caption]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\n\s*\n", raw.strip())
    captions: List[Caption] = []

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 3:
            continue

        if "-->" not in lines[1]:
            continue

        try:
            idx = int(lines[0])
        except ValueError:
            idx = len(captions) + 1

        t1, t2 = [t.strip() for t in lines[1].split("-->")]
        text = " ".join(lines[2:])
        captions.append(
            Caption(
                index=idx,
                start_sec=parse_timestamp(t1),
                end_sec=parse_timestamp(t2),
                text=text,
            )
        )

    return captions


def text_score(text: str) -> tuple[float, str]:
    base = min(len(text) / 24.0, 3.0)
    lowered = text.lower()

    exciting_hit = sum(1 for w in EXCITING_WORDS if w in lowered or w in text)
    cta_hit = sum(1 for w in CTA_WORDS if w in lowered or w in text)
    punctuation_bonus = text.count("!") * 0.5 + text.count("?") * 0.2

    score = base + exciting_hit * 2.0 + cta_hit * 1.2 + punctuation_bonus
    reason = f"len={base:.1f}, exciting={exciting_hit}, cta={cta_hit}, punct={punctuation_bonus:.1f}"
    return score, reason


def make_candidates(captions: Iterable[Caption], clip_seconds: int, video_duration: float) -> List[CandidateClip]:
    items: List[CandidateClip] = []
    half = clip_seconds / 2.0

    for cap in captions:
        score, reason = text_score(cap.text)
        center = (cap.start_sec + cap.end_sec) / 2.0
        start = max(0.0, center - half)
        end = min(video_duration, start + clip_seconds)
        start = max(0.0, end - clip_seconds)

        items.append(CandidateClip(start_sec=start, end_sec=end, score=score, reason=reason))

    return sorted(items, key=lambda x: x.score, reverse=True)


def overlaps(a: CandidateClip, b: CandidateClip, min_gap: float = 2.0) -> bool:
    return not (a.end_sec + min_gap <= b.start_sec or b.end_sec + min_gap <= a.start_sec)


def select_top_non_overlapping(candidates: List[CandidateClip], top_n: int) -> List[CandidateClip]:
    selected: List[CandidateClip] = []

    for cand in candidates:
        if any(overlaps(cand, chosen) for chosen in selected):
            continue
        selected.append(cand)
        if len(selected) >= top_n:
            break

    return sorted(selected, key=lambda x: x.start_sec)


def ffprobe_duration(video: pathlib.Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(video),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def render_clip(
    video: pathlib.Path,
    start_sec: float,
    end_sec: float,
    out_path: pathlib.Path,
    width: int,
    height: int,
) -> None:
    duration = max(0.1, end_sec - start_sec)
    vf = (
        "scale='if(gt(a,9/16),-2,{h})':'if(gt(a,9/16),{w},-2)',"
        "crop={w}:{h}"
    ).format(w=width, h=height)

    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_sec:.2f}",
        "-t",
        f"{duration:.2f}",
        "-i",
        str(video),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)


def ensure_ffmpeg_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        try:
            subprocess.run([tool, "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"{tool} not found. Please install FFmpeg first.") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="자동 숏폼 클립 생성기")
    parser.add_argument("--video", type=pathlib.Path, required=True)
    parser.add_argument("--srt", type=pathlib.Path, required=True)
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("outputs"))
    parser.add_argument("--clips", type=int, default=3)
    parser.add_argument("--clip-seconds", type=int, default=30)
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    args = parser.parse_args()

    ensure_ffmpeg_tools()

    if not args.video.exists():
        raise FileNotFoundError(f"Video not found: {args.video}")
    if not args.srt.exists():
        raise FileNotFoundError(f"SRT not found: {args.srt}")

    duration = ffprobe_duration(args.video)
    captions = parse_srt(args.srt)
    if not captions:
        raise ValueError("No captions found in SRT.")

    candidates = make_candidates(captions, args.clip_seconds, duration)
    chosen = select_top_non_overlapping(candidates, args.clips)

    args.out_dir.mkdir(parents=True, exist_ok=True)

    for i, clip in enumerate(chosen, start=1):
        out_file = args.out_dir / f"short_{i:02d}_{int(clip.start_sec)}s.mp4"
        render_clip(
            video=args.video,
            start_sec=clip.start_sec,
            end_sec=clip.end_sec,
            out_path=out_file,
            width=args.width,
            height=args.height,
        )
        print(
            f"[{i}/{len(chosen)}] {out_file.name} | "
            f"{clip.start_sec:.2f}-{clip.end_sec:.2f}s | score={clip.score:.2f} ({clip.reason})"
        )


if __name__ == "__main__":
    main()
