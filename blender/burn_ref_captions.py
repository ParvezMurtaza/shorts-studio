#!/usr/bin/env python3
"""
Minimalist clean bold white centered captions matching the reference reel style
(no clunky yellow boxes — crisp white bold text with soft dark outline & shadow).
"""
import json
import subprocess
import sys
from pathlib import Path


def build_ass(meta_path: Path, ass_path: Path, width: int = 1080, height: int = 1920):
    meta = json.loads(meta_path.read_text())
    caps = meta.get("captions", [])

    def fmt_ts(t: float) -> str:
        t = max(0.0, t)
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = int(t % 60)
        cs = int(round((t - int(t)) * 100))
        if cs >= 100:
            s += 1; cs -= 100
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RefClean,DejaVu Sans,68,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4.5,3.5,2,60,60,640,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for c in caps:
        start, text, end = float(c[0]), str(c[1]).strip().lower(), float(c[2])
        lines.append(f"Dialogue: 0,{fmt_ts(start)},{fmt_ts(end)},RefClean,,0,0,0,,{text}")
    ass_path.write_text(header + "\n".join(lines) + "\n")


def burn(video_in: Path, vo_mp3: Path, meta_json: Path, out_mp4: Path):
    ass = out_mp4.with_suffix(".ass")
    build_ass(meta_json, ass)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(video_in),
        "-i", str(vo_mp3),
        "-vf", f"ass={ass}",
        "-af", "loudnorm=I=-14:TP=-1.2:LRA=7",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "5000k", "-bufsize", "10000k",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ], check=True)
    print(f"[Captions] Final video ready -> {out_mp4}")


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print("Usage: burn_ref_captions.py <video.mp4> <vo.mp3> <vo_meta.json> <out.mp4>")
        sys.exit(1)
    burn(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
