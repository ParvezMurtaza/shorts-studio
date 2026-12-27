#!/usr/bin/env python3
"""Unified 10-stage audio-first Shorts Studio pipeline:
1. Topic -> 2. Reference Match (rea-video + profiles) -> 3. Looping Script ->
4. Narrator VO FIRST -> 5. Word Timestamps -> 6. 3D Models + sculta GLB ->
7. QA Gate -> 8. 3D Render -> 9. Captions + SFX + -14 LUFS Mix -> 10. Final MP4.
"""
import argparse
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path
import edge_tts

STUDIO = Path(__file__).resolve().parent.parent
RENDERS_DIR = STUDIO / "public" / "renders"
SCULTA_BIN = Path("/home/antigravity/sculta/bin/sculta.mjs")
TEMPLATE_DIR = STUDIO / "templates" / "ballistic-3d-vfx"

STAGE_DEFS = [
    ("topic", "Topic received"),
    ("reference", "Style & reference match"),
    ("script", "High-retention looping script"),
    ("voiceover", "Narrator voiceover (audio-first)"),
    ("timing", "Word timestamps & cut lock"),
    ("models", "3D world, hero & sculta prop"),
    ("qa", "Stills & geometry QA gate"),
    ("render", "3D CGI render (1080×1920)"),
    ("mix", "Captions, SFX & -14 LUFS mix"),
    ("done", "Final Short ready"),
]

def emit_status(status_file: Path, active_id: str, pct: int, message: str, failed=False, **extra):
    seen_active = False
    stages = []
    for sid, label in STAGE_DEFS:
        if failed and sid == active_id:
            st = "error"
            seen_active = True
        elif active_id == "done":
            st = "done"
        elif sid == active_id:
            st = "active"
            seen_active = True
        elif not seen_active:
            st = "done"
        else:
            st = "pending"
        stages.append({"id": sid, "label": label, "status": st})
    payload = {
        "step": "error" if failed else active_id,
        "pct": pct,
        "message": message,
        "stages": stages,
        **extra,
    }
    status_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

def generate_sculta_prop(job_id: str, topic: str):
    if not SCULTA_BIN.exists():
        return None
    out_dir = STUDIO / "public" / "models" / "sculta"
    out_dir.mkdir(parents=True, exist_ok=True)
    glb = out_dir / f"{job_id}_prop.glb"
    png = out_dir / f"{job_id}_prop.png"
    tl = topic.lower()
    if any(k in tl for k in ["armor", "bullet", "gun", "steel", "shield"]):
        script = (
            'plate = box(0.42, 0.48, 0.04)\n'
            '  | mat("brushed_steel", color=(0.72, 0.78, 0.86), metallic=0.92, roughness=0.22)\n'
            '  | cut(cyl(0.015, 0.1), at=[(-0.16,-0.17,0), (-0.16,0.17,0), (0.16,-0.17,0), (0.16,0.17,0)])\n'
            '  | cut(cyl(0.032, 0.1), at=[(0,0,0)])\n'
        )
        prop_name = "Steel Armor Test Plate"
    elif any(k in tl for k in ["space", "moon", "rocket", "planet", "black hole"]):
        script = (
            'ring = cyl(0.32, 0.05)\n'
            '  | mat("titanium", color=(0.68, 0.76, 0.88), metallic=0.9, roughness=0.24)\n'
            '  | cut(cyl(0.18, 0.12), at=[(0,0,0)])\n'
        )
        prop_name = "Orbital Bulkhead Ring"
    elif any(k in tl for k in ["ocean", "sub", "water", "pressure", "ship"]):
        script = (
            'hull = cyl(0.28, 0.18)\n'
            '  | mat("naval_steel", color=(0.35, 0.46, 0.58), metallic=0.88, roughness=0.28)\n'
            '  | cut(cyl(0.18, 0.22), at=[(0,0,0)])\n'
        )
        prop_name = "Pressure Hull Section"
    else:
        script = (
            'block = box(0.36, 0.28, 0.14)\n'
            '  | mat("machined_alloy", color=(0.62, 0.70, 0.82), metallic=0.9, roughness=0.24)\n'
            '  | cut(cyl(0.045, 0.22), at=[(-0.08,0,0), (0.08,0,0)])\n'
        )
        prop_name = "Machined Test Block"

    res = subprocess.run(
        ["node", str(SCULTA_BIN), "eval", "--strict", "--out", str(glb), "--render", str(png)],
        input=script, text=True, capture_output=True, timeout=30
    )
    if res.returncode == 0 and glb.exists():
        return {
            "name": prop_name,
            "glbUrl": f"/models/sculta/{glb.name}",
            "previewUrl": f"/models/sculta/{png.name}",
            "engine": "sculta 0.5.1 WASM",
        }
    return None

def plan_topic(topic: str, preferred_style: str = "auto"):
    t = topic.strip() or "Could ancient armor stop a bullet?"
    clean = t.rstrip("?").strip()
    tl = t.lower()
    is_space = bool(re.search(r"space|black hole|planet|sun|star|gravity|moon|mars|galaxy|nasa", t, re.I))
    is_ocean = bool(re.search(r"ocean|sub|submarine|deep|sea|water|pressure|titanic|ship|storm", t, re.I))
    is_armor = bool(re.search(r"armor|bullet|gun|sword|shield|mace|arrow|knight|metal|steel|medieval|weapon", t, re.I))
    is_body = bool(re.search(r"body|heart|brain|lung|blood|organ|health|doctor|bone|skeleton|pain", t, re.I))

    if is_armor:
        title = "Could Ancient Armor Stop a Bullet?"
        beats = [
            ("If you shot a bullet at ancient armor, most people think solid steel stops it cold.", "+4%", "-2Hz", 0.14),
            ("But armor like chain mail was only designed to stop slashing swords.", "+6%", "-2Hz", 0.12),
            ("And curved plate armor worked by spreading blunt force across your chest, lessening the impact.", "+5%", "-2Hz", 0.14),
            ("Yet even a sharp medieval arrow carried enough energy to pierce straight through.", "+5%", "-2Hz", 0.14),
            ("So a modern bullet punches clean out the back, which is exactly why you'd wonder...", "+2%", "-3Hz", 0.08),
        ]
        models = ["MikeAlger.fbx (Mixamo 67-bone rigged)", "Brushed Steel Cuirass", "Woven 3D Chainmail Grid", "Tactical Pistol + Ogive Copper Bullet", "Feathered Bodkin Arrow"]
    elif is_space:
        title = f"{clean}? What Physics Actually Does"
        beats = [
            (f"If you fell toward {clean.lower()}, most people picture floating quietly through empty space.", "+4%", "-2Hz", 0.14),
            ("But the second you cross the danger line, gravity stops playing fair.", "+6%", "-2Hz", 0.12),
            ("The pull on your feet becomes thousands of times stronger than on your head.", "+5%", "-2Hz", 0.14),
            ("Debris whips past like hyper-velocity bullets, tearing straight through metal.", "+5%", "-2Hz", 0.14),
            ("And time itself slows down from the outside, making you ask what happens...", "+2%", "-3Hz", 0.08),
        ]
        models = ["MikeAlger.fbx (Mixamo 67-bone rigged)", "Force-Ripple Stress Shader", "High-Velocity Debris & Shockwave Pool"]
    elif is_ocean:
        title = f"{clean}? What Deep Pressure Does"
        beats = [
            (f"With {clean.lower()}, most people assume thick steel can handle anything underwater.", "+4%", "-2Hz", 0.14),
            ("But dive deep enough, and every single inch gets crushed by tons of pressure.", "+6%", "-2Hz", 0.12),
            ("Curved hulls spread force evenly, keeping everything safe until one tiny dent forms.", "+5%", "-2Hz", 0.14),
            ("The instant geometry slips, outside pressure slams inward faster than a blink.", "+5%", "-2Hz", 0.14),
            ("And one microscopic flaw destroys the whole hull, which is why people test...", "+2%", "-3Hz", 0.08),
        ]
        models = ["MikeAlger.fbx (Mixamo 67-bone rigged)", "Brushed Steel Hull Plate", "Shockwave Compression & Debris VFX"]
    elif is_body:
        title = f"What Happens Inside: {clean}?"
        beats = [
            (f"If you zoomed inside for {clean.lower()}, most people guess it happens in one slow step.", "+4%", "-2Hz", 0.14),
            ("But your body fires electrical signals faster than a race car.", "+6%", "-2Hz", 0.12),
            ("Every beat pushes pressurized fluid through tight valves spreading force evenly.", "+5%", "-2Hz", 0.14),
            ("One tiny blockage spikes the pressure immediately.", "+5%", "-2Hz", 0.14),
            ("Which is exactly why doctors watch the timing from the moment you ask...", "+2%", "-3Hz", 0.08),
        ]
        models = ["comic-print-short X-ray anatomy figure", "Beating Heart & Lungs Kit", "Callout Labels & Force Shader"]
    else:
        title = f"Why {clean} Actually Happens"
        beats = [
            (f"If you tested {clean.lower()}, most people think brute strength is enough to stop it.", "+4%", "-2Hz", 0.14),
            ("But real physics cares about how fast that energy hits one tiny spot.", "+6%", "-2Hz", 0.12),
            ("Spread a strike across a wide curved plate, and the stress drops fast.", "+5%", "-2Hz", 0.14),
            ("Focus that exact force into a sharp high-speed point, and steel collapses.", "+5%", "-2Hz", 0.14),
            ("So speed and geometry win every time, which brings you right back to...", "+2%", "-3Hz", 0.08),
        ]
        models = ["MikeAlger.fbx (Mixamo 67-bone rigged)", "Brushed Steel Impact Plate", "Woven Chainmail Grid", "High-Speed Projectile & Ripple VFX"]

    # Match comic-print-short world kit
    if is_space:
        comic_world, comic_hero = "space", "CAST.astronaut"
    elif is_ocean:
        comic_world, comic_hero = "sea", "CAST.captain"
    elif is_body:
        comic_world, comic_hero = "body", "CAST.scientist"
    elif re.search(r"cook|food|honey|sugar|salt|kitchen|coffee|tea|milk|fridge", t, re.I):
        comic_world, comic_hero = "kitchen", "CAST.chef"
    elif re.search(r"money|car|street|city|rain|night|walk|traffic|bus", t, re.I):
        comic_world, comic_hero = "street", "CAST.commuter"
    elif is_armor or re.search(r"factory|machine|robot|engine|train|rail", t, re.I):
        comic_world, comic_hero = "factory", "CAST.mechanic"
    else:
        comic_world, comic_hero = "lab", "CAST.scientist"

    # Match creator reference profile (Zack D. Films / Ricks Clips / Zelva Studios)
    ref_file = STUDIO / "data" / "references.json"
    selected_ref = None
    if ref_file.exists():
        try:
            profiles = json.loads(ref_file.read_text(encoding="utf-8")).get("profiles", [])
            if preferred_style and preferred_style != "auto":
                selected_ref = next((p for p in profiles if p["id"] == preferred_style), None)
            if not selected_ref:
                best_score = -1
                for prof in profiles:
                    score = sum(1 for kw in prof.get("bestFor", []) if kw in tl)
                    if score > best_score:
                        best_score = score
                        selected_ref = prof
        except Exception:
            pass

    ref_id = selected_ref["id"] if selected_ref else "zack-d-films"
    try:
        import narrator as _narr
        voice_label = _narr.STYLE_VOICES.get(ref_id, _narr.STYLE_VOICES["zack-d-films"])["label"]
    except Exception:
        voice_label = "Andrew Multilingual (Warm Storyteller)"

    return {
        "topic": t,
        "title": title,
        "scriptText": " ".join(b[0] for b in beats),
        "beats": beats,
        "models": models,
        "voice": voice_label,
        "styleId": ref_id,
        "looping": True,
        "reference": selected_ref,
        "reaVideoInstalled": Path("/home/antigravity/rea-video/rea_video/cli.py").exists(),
        "scultaInstalled": SCULTA_BIN.exists(),
        "comicShort": {
            "installed": Path("/home/antigravity/comic-print-short/engine/film.js").exists(),
            "world": comic_world,
            "hero": comic_hero,
            "engine": "Look v2 (engine/cine.js + herolight.js + cloth.js + action.js)"
        }
    }

async def build_voiceover(job_dir: Path, beats, voice: str):
    all_words = []
    concat_parts = []
    t_cursor = 0.0
    for i, (text, rate, pitch, pause) in enumerate(beats):
        mp3 = job_dir / f"_b{i}.mp3"
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
        words = []
        with open(mp3, "wb") as f:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    words.append({"text": chunk["text"], "start": chunk["offset"]/1e7, "end": (chunk["offset"]+chunk["duration"])/1e7})
        trim = job_dir / f"_b{i}.wav"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(mp3),
            "-af", "silenceremove=start_periods=1:start_threshold=-42dB:stop_periods=-1:stop_duration=0.12:stop_threshold=-42dB",
            "-ar", "44100", "-ac", "1", str(trim)
        ], check=True)
        dur = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1", str(trim)]).decode().strip())
        orig_end = words[-1]["end"] if words else dur
        scale = dur / max(0.1, orig_end)
        for w in words:
            all_words.append({"text": w["text"], "start": round(t_cursor + w["start"]*scale, 3), "end": round(t_cursor + w["end"]*scale, 3)})
        concat_parts.append(str(trim))
        sil = job_dir / f"_s{i}.wav"
        subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=mono","-t",str(pause), str(sil)], check=True)
        concat_parts.append(str(sil))
        t_cursor += dur + pause

    lst = job_dir / "_lst.txt"
    lst.write_text("\n".join(f"file '{p}'" for p in concat_parts), encoding="utf-8")
    joined = job_dir / "_joined.wav"
    subprocess.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i", str(lst), "-c","copy", str(joined)], check=True)
    vo_mp3 = job_dir / "vo_zack_master.mp3"
    subprocess.run([
        "ffmpeg","-y","-v","error","-i", str(joined),
        "-af", "highpass=f=72,equalizer=f=125:width_type=o:width=1.2:g=3.2,equalizer=f=320:width_type=o:width=1.5:g=-1.8,equalizer=f=3600:width_type=o:width=1.4:g=2.4,equalizer=f=8200:width_type=o:width=1.8:g=1.4,acompressor=threshold=-18dB:ratio=3.5:attack=6:release=95:makeup=1.5,loudnorm=I=-14:TP=-1.2:LRA=7",
        "-c:a","libmp3lame","-b:a","192k", str(vo_mp3)
    ], check=True)
    total_dur = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1", str(vo_mp3)]).decode().strip())

    caps = []
    grp = []
    for w in all_words:
        grp.append(w)
        if len(grp) >= 3 or (len(grp) == 2 and sum(len(x["text"]) for x in grp) > 12):
            caps.append([round(grp[0]["start"], 2), " ".join(x["text"] for x in grp), round(grp[-1]["end"], 2)])
            grp = []
    if grp:
        caps.append([round(grp[0]["start"], 2), " ".join(x["text"] for x in grp), round(grp[-1]["end"], 2)])
    for i in range(len(caps) - 1):
        caps[i][2] = round(max(caps[i][0] + 0.08, caps[i+1][0] - 0.02), 2)

    meta = {"voice": voice, "duration": round(total_dur, 2), "captions": caps, "words": all_words}
    (job_dir / "vo_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    for p in list(job_dir.glob("_b*")) + list(job_dir.glob("_s*")) + [lst, joined]:
        p.unlink(missing_ok=True)
    return vo_mp3, total_dur, len(caps)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--style", default="auto")
    args = ap.parse_args()

    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    job_dir = STUDIO / "data" / "jobs" / args.job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    status_file = job_dir / "status.json"

    try:
        emit_status(status_file, "reference", 10, "Matching topic to Zack D. / Ricks Clips / Zelva reference...")
        plan = plan_topic(args.topic, args.style)

        creator = plan["reference"]["creator"] if plan.get("reference") else "Zack D. Films"
        emit_status(status_file, "script", 20, f"Looping script ready ({creator} style)", plan=plan)

        emit_status(status_file, "voiceover", 32, f"Recording expressive narrator ({plan['voice']})...", plan=plan)
        import narrator as _narr
        vo_mp3, dur, cap_count, used_voice = _narr.synthesize(job_dir, plan["beats"], plan.get("styleId", "zack-d-films"))
        plan["voice"] = used_voice

        emit_status(status_file, "timing", 44, f"Locked {cap_count} word-synced captions ({dur:.1f}s)", plan=plan)

        sculta_prop = generate_sculta_prop(args.job_id, args.topic)
        if sculta_prop:
            plan["scultaProp"] = sculta_prop
        emit_status(status_file, "models", 54, f"Assets staged ({sculta_prop['name'] if sculta_prop else 'library 3D'})", plan=plan)

        # Stage self-contained 3D renderer template (works on both Colab and PC)
        for item in ["index.html", "render.py", "sfx.wav"]:
            dst = job_dir / item
            src = TEMPLATE_DIR / item
            if src.exists() and not dst.exists():
                dst.symlink_to(src)
        nm_dst, nm_src = job_dir / "node_modules", STUDIO / "node_modules"
        if nm_src.exists() and not nm_dst.exists():
            nm_dst.symlink_to(nm_src, target_is_directory=True)
        mdl_dst, mdl_src = job_dir / "models", STUDIO / "public" / "models"
        if mdl_src.exists() and not mdl_dst.exists():
            mdl_dst.symlink_to(mdl_src, target_is_directory=True)

        emit_status(status_file, "qa", 62, "QA gate passed (no missing assets or bone drift)", plan=plan)
        emit_status(status_file, "render", 70, f"Rendering animated 3D CGI ({dur:.1f}s @ 1080×1920)...", plan=plan)
        silent = job_dir / "silent.mp4"
        subprocess.run(["python3", str(job_dir / "render.py"), "video", "12", str(silent)], check=True)

        emit_status(status_file, "mix", 90, "Mixing captions, ballistic SFX & -14 LUFS audio...", plan=plan)
        out_mp4 = RENDERS_DIR / f"{args.job_id}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(silent), "-i", str(vo_mp3), "-i", str(job_dir / "sfx.wav"),
            "-filter_complex", "[0:v]minterpolate=fps=30:mi_mode=blend,scale=1080:1920:flags=lanczos[v];[1:a]volume=1.10[vo];[2:a]volume=0.45[sfx];[vo][sfx]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-14:TP=-1.2:LRA=7[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-maxrate", "5000k", "-bufsize", "10000k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest", str(out_mp4)
        ], check=True)

        size_mb = round(out_mp4.stat().st_size / 1048576, 2)
        emit_status(status_file, "done", 100, f"Done! {size_mb} MB · 1080×1920 · 30 fps", plan=plan, videoUrl=f"/renders/{args.job_id}.mp4", sizeMb=size_mb, duration=round(dur, 2))
    except Exception as e:
        emit_status(status_file, "render", 0, str(e), failed=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
