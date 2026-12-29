#!/usr/bin/env python3
"""
Laptop-Only Blender 4.2 Cycles Short Generator (zero Colab needed!).

Examples:
  # 1. Grab a quick single look-dev still to check framing:
  python blender/render_short_laptop.py --still 150 --samples 48

  # 2. Render full 10-second multi-shot ray-traced Cycles video (no voice):
  python blender/render_short_laptop.py --frames 300 --samples 32 --out renders/cats_eye_raw.mp4

  # 3. Full Short WITH natural narrator voiceover + minimal bold white captions:
  python blender/render_short_laptop.py --frames 300 --samples 32 --narrate --out renders/cats_eye_final.mp4
"""
import argparse
import asyncio
import json
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODAL_CFG = ROOT / "data" / "modal.json"

DEFAULT_SCRIPT = (
    "Every time a car drives over this road stud, it actually cleans itself. "
    "As the tire pushes the rubber hood down, a steel wiper scrubs both glass lenses clean. "
    "Then the stud springs right back up, flashing bright in the next car's headlights."
)


def load_webhook(cli_url: str) -> str:
    if cli_url:
        return cli_url.strip()
    if MODAL_CFG.exists():
        cfg = json.loads(MODAL_CFG.read_text())
        if cfg.get("webhookUrl"):
            return cfg["webhookUrl"].strip()
    raise SystemExit("No Modal webhook URL found. Pass --url or set data/modal.json.")


async def gen_vo_and_meta(script_text: str, voice: str, out_mp3: Path, out_meta: Path):
    import edge_tts

    comm = edge_tts.Communicate(script_text, voice, rate="+6%", boundary="WordBoundary")
    words = []
    with open(out_mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({
                    "text": ch["text"],
                    "start": round(ch["offset"] / 1e7, 3),
                    "end": round((ch["offset"] + ch["duration"]) / 1e7, 3),
                })

    captions = []
    chunk = []
    for w in words:
        chunk.append(w)
        if len(chunk) >= 3 or (len(chunk) >= 2 and any(p in w["text"] for p in [".", ",", "?", "!"])):
            captions.append([chunk[0]["start"], " ".join(x["text"] for x in chunk), chunk[-1]["end"] + 0.08])
            chunk = []
    if chunk:
        captions.append([chunk[0]["start"], " ".join(x["text"] for x in chunk), chunk[-1]["end"] + 0.10])

    out_meta.write_text(json.dumps({"voice": voice, "captions": captions, "words": words}, indent=2))
    print(f"[VO] Ready: {out_mp3} ({len(captions)} captions)")


def main():
    p = argparse.ArgumentParser(description="Render photorealistic Blender Cycles Short via Modal T4 GPU")
    p.add_argument("--url", default="")
    p.add_argument("--frames", type=int, default=300)
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--res", default="1080x1920")
    p.add_argument("--still", type=int, default=-1)
    p.add_argument("--narrate", action="store_true", help="Add natural voiceover + minimal bold white captions")
    p.add_argument("--script", default=DEFAULT_SCRIPT)
    p.add_argument("--voice", default="en-US-BrianMultilingualNeural")
    p.add_argument("--out", default="")
    args = p.parse_args()

    url = load_webhook(args.url)
    is_still = args.still >= 0
    out_path = Path(args.out) if args.out else (ROOT / "renders" / ("cycles_still.png" if is_still else "cats_eye_cycles.mp4"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path = out_path if (is_still or not args.narrate) else out_path.with_name(out_path.stem + "_raw.mp4")

    payload = json.dumps({
        "frames": args.frames,
        "samples": args.samples,
        "res": args.res,
        "still": args.still,
        "return_video": True,
    }).encode("utf-8")

    print(f"[Modal T4] Calling {url}")
    print(f"[Modal T4] Mode={'STILL ' + str(args.still) if is_still else f'{args.frames} frames @ 30fps'} · {args.res} · {args.samples} samples")

    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=900) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"[Modal HTTP {e.code}] {body}")

    raw_path.write_bytes(data)
    print(f"[Cycles] Saved {len(data) / 1e6:.2f} MB -> {raw_path}")

    if not is_still and args.narrate:
        vo_mp3 = out_path.with_name(out_path.stem + "_vo.mp3")
        vo_meta = out_path.with_name(out_path.stem + "_vo_meta.json")
        asyncio.run(gen_vo_and_meta(args.script, args.voice, vo_mp3, vo_meta))
        subprocess.run([
            "python", str(ROOT / "blender" / "burn_ref_captions.py"),
            str(raw_path), str(vo_mp3), str(vo_meta), str(out_path)
        ], check=True)
        print(f"[Done] Final narrated HD Short -> {out_path}")


if __name__ == "__main__":
    main()
