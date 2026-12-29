#!/usr/bin/env python3
"""
Simple Laptop-Only Blender Cycles GPU Short Generator (zero Colab needed!).

Examples:
  # Grab 1 ray-traced look-dev PNG still from your Modal T4 GPU:
  python blender/render_short_laptop.py --still 108 --samples 64

  # Render full 8-second ray-traced Cycles animation (1080x1920 @ 30fps):
  python blender/render_short_laptop.py --frames 240 --samples 48 --out renders/cats_eye_cycles.mp4
"""
import argparse
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODAL_CFG = ROOT / "data" / "modal.json"


def load_webhook(cli_url: str) -> str:
    if cli_url:
        return cli_url.strip()
    if MODAL_CFG.exists():
        cfg = json.loads(MODAL_CFG.read_text())
        if cfg.get("webhookUrl"):
            return cfg["webhookUrl"].strip()
    raise SystemExit("No Modal webhook URL found. Pass --url or set data/modal.json.")


def main():
    p = argparse.ArgumentParser(description="Render photorealistic Blender Cycles Short via Modal T4 GPU")
    p.add_argument("--url", default="", help="Modal webhook URL (defaults to data/modal.json)")
    p.add_argument("--frames", type=int, default=240)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--res", default="1080x1920")
    p.add_argument("--still", type=int, default=-1, help="If >=0, render single PNG frame")
    p.add_argument("--out", default="", help="Output file path")
    args = p.parse_args()

    url = load_webhook(args.url)
    is_still = args.still >= 0
    out_path = Path(args.out) if args.out else (ROOT / "renders" / ("cycles_still.png" if is_still else "cycles_short.mp4"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    payload = json.dumps({
        "frames": args.frames,
        "samples": args.samples,
        "res": args.res,
        "still": args.still,
        "return_video": True,
    }).encode("utf-8")

    print(f"[Modal T4] Sending render request -> {url}")
    print(f"[Modal T4] Mode={'STILL frame ' + str(args.still) if is_still else f'{args.frames} frames'} · {args.res} · {args.samples} samples")

    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=900) as resp:
        data = resp.read()

    out_path.write_bytes(data)
    print(f"[Done] Saved {len(data) / 1e6:.2f} MB -> {out_path}")


if __name__ == "__main__":
    main()
