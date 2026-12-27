#!/usr/bin/env python3
"""Zero-LLM-token autopilot batch runner.
Reads topics from data/queue.txt (one per line) and runs the deterministic
10-stage pipeline (cached narrator + cached sculta GLB + Colab A100 or local CPU).
"""
import argparse
import json
import subprocess
import sys
import uuid
from pathlib import Path

STUDIO = Path(__file__).resolve().parent.parent
QUEUE_FILE = STUDIO / "data" / "queue.txt"
AUTO_SCRIPT = STUDIO / "scripts" / "auto_render_job.py"
LOG_FILE = STUDIO / "data" / "autopilot_log.json"

def load_queue():
    if not QUEUE_FILE.exists():
        return []
    return [line.strip() for line in QUEUE_FILE.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#")]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Plan queue without rendering video")
    ap.add_argument("--style", default="auto")
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()

    topics = load_queue()[: args.limit]
    if not topics:
        print("Queue empty:", QUEUE_FILE)
        return

    sys.path.insert(0, str(STUDIO / "scripts"))
    import auto_render_job as pipeline

    results = []
    for t in topics:
        plan = pipeline.plan_topic(t, args.style)
        ref = plan["reference"]["creator"] if plan.get("reference") else "Zack D. Films"
        entry = {
            "topic": t,
            "reference": ref,
            "voice": plan["voice"],
            "world": plan["comicShort"]["world"],
            "hero": plan["comicShort"]["hero"],
            "tokensUsed": 0,
            "status": "planned" if args.dry_run else "queued",
        }
        if not args.dry_run:
            job_id = "auto_" + uuid.uuid4().hex[:8]
            entry["jobId"] = job_id
            r = subprocess.run(["python3", str(AUTO_SCRIPT), "--job-id", job_id, "--topic", t, "--style", args.style])
            entry["status"] = "done" if r.returncode == 0 else "error"
        results.append(entry)
        print(f"[{entry['status']}] {t} -> {ref} | {entry['world']} | tokens=0")

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.write_text(json.dumps(results, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
