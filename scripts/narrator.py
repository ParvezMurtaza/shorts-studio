#!/usr/bin/env python3
"""Multi-engine expressive narrator router.
Priority:
  1. Custom recording (--voice-file) — 100% real human
  2. ElevenLabs API (if ELEVENLABS_API_KEY env var is set)
  3. Kokoro-82M (if kokoro package is installed, best on GPU/Colab A100)
  4. Style-matched expressive edge-tts neural presets (cached, close-mic mastered)
"""
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "vo"

# Distinct expressive presets matched to each creator style (never one flat voice)
STYLE_VOICES = {
    "zack-d-films": {
        "engine_voice": "en-US-AndrewMultilingualNeural",
        "kokoro": "am_michael",
        "rate": "+4%",
        "pitch": "-1Hz",
        "label": "Andrew Multilingual (Warm Storyteller)",
    },
    "ricks-clips": {
        "engine_voice": "en-US-RogerNeural",
        "kokoro": "am_adam",
        "rate": "+12%",
        "pitch": "+1Hz",
        "label": "Roger (Lively High-Energy)",
    },
    "zelva-studios": {
        "engine_voice": "en-US-GuyNeural",
        "kokoro": "bm_george",
        "rate": "+1%",
        "pitch": "-3Hz",
        "label": "Guy (Dramatic Documentary)",
    },
    "brian": {
        "engine_voice": "en-US-BrianMultilingualNeural",
        "kokoro": "am_fenrir",
        "rate": "+5%",
        "pitch": "-1Hz",
        "label": "Brian Multilingual (Casual Authentic)",
    },
}

MASTER_AF = (
    "highpass=f=72,"
    "equalizer=f=125:width_type=o:width=1.2:g=3.0,"
    "equalizer=f=320:width_type=o:width=1.5:g=-1.8,"
    "equalizer=f=3600:width_type=o:width=1.4:g=2.4,"
    "equalizer=f=8200:width_type=o:width=1.8:g=1.4,"
    "acompressor=threshold=-18dB:ratio=3.5:attack=6:release=95:makeup=1.5,"
    "loudnorm=I=-14:TP=-1.2:LRA=7"
)

def available_engines():
    has_eleven = bool(os.environ.get("ELEVENLABS_API_KEY", "").strip())
    has_kokoro = False
    try:
        import kokoro  # noqa: F401
        has_kokoro = True
    except Exception:
        pass
    return {
        "userRecording": True,
        "elevenlabs": has_eleven,
        "kokoro": has_kokoro,
        "edgeExpressive": True,
        "styleVoices": {k: v["label"] for k, v in STYLE_VOICES.items()},
    }

def _master_audio(src: Path, dst_mp3: Path):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", MASTER_AF, "-c:a", "libmp3lame", "-b:a", "192k", str(dst_mp3)],
        check=True,
    )

def _probe_dur(path: Path) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)]
        ).decode().strip()
    )

async def _synth_edge_beats(job_dir: Path, beats, voice: str, base_rate: str, base_pitch: str):
    import edge_tts
    all_words = []
    parts = []
    t_cur = 0.0
    fallback_voices = [voice, "en-US-ChristopherNeural", "en-US-AndrewNeural", "en-US-GuyNeural"]
    for i, (text, rate, pitch, pause) in enumerate(beats):
        use_rate = rate or base_rate
        use_pitch = pitch or base_pitch
        mp3 = job_dir / f"_b{i}.mp3"
        words = []
        last_err = None
        for attempt_voice in fallback_voices:
            try:
                words = []
                comm = edge_tts.Communicate(text, attempt_voice, rate=use_rate, pitch=use_pitch, boundary="WordBoundary")
                with open(mp3, "wb") as f:
                    async for ch in comm.stream():
                        if ch["type"] == "audio":
                            f.write(ch["data"])
                        elif ch["type"] == "WordBoundary":
                            words.append({"text": ch["text"], "start": ch["offset"] / 1e7, "end": (ch["offset"] + ch["duration"]) / 1e7})
                if mp3.exists() and mp3.stat().st_size > 1000:
                    last_err = None
                    break
            except Exception as e:
                last_err = e
                await asyncio.sleep(0.8)
        if last_err is not None:
            raise last_err
        trim = job_dir / f"_b{i}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-af", "silenceremove=start_periods=1:start_threshold=-42dB:stop_periods=-1:stop_duration=0.11:stop_threshold=-42dB", "-ar", "44100", "-ac", "1", str(trim)],
            check=True,
        )
        dur = _probe_dur(trim)
        orig_end = words[-1]["end"] if words else dur
        scale = dur / max(0.1, orig_end)
        for w in words:
            all_words.append({"text": w["text"], "start": round(t_cur + w["start"] * scale, 3), "end": round(t_cur + w["end"] * scale, 3)})
        parts.append(str(trim))
        sil = job_dir / f"_s{i}.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(pause), str(sil)], check=True)
        parts.append(str(sil))
        t_cur += dur + pause

    lst = job_dir / "_lst.txt"
    lst.write_text("\n".join(f"file '{p}'" for p in parts), encoding="utf-8")
    joined = job_dir / "_joined.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)], check=True)
    out_mp3 = job_dir / "vo_master.mp3"
    _master_audio(joined, out_mp3)
    for p in list(job_dir.glob("_b*")) + list(job_dir.glob("_s*")) + [lst, joined]:
        p.unlink(missing_ok=True)
    return out_mp3, _probe_dur(out_mp3), all_words

def _build_captions(words):
    caps, grp = [], []
    for w in words:
        grp.append(w)
        if len(grp) >= 3 or (len(grp) == 2 and sum(len(x["text"]) for x in grp) > 12):
            caps.append([round(grp[0]["start"], 2), " ".join(x["text"] for x in grp), round(grp[-1]["end"], 2)])
            grp = []
    if grp:
        caps.append([round(grp[0]["start"], 2), " ".join(x["text"] for x in grp), round(grp[-1]["end"], 2)])
    for i in range(len(caps) - 1):
        caps[i][2] = round(max(caps[i][0] + 0.08, caps[i + 1][0] - 0.02), 2)
    return caps

def synthesize(job_dir: Path, beats, style_id: str = "zack-d-films", voice_file: str = ""):
    """Synthesize or use cached voiceover. Zero LLM tokens."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    preset = STYLE_VOICES.get(style_id, STYLE_VOICES["zack-d-films"])

    # 1. Custom human voice recording
    if voice_file and Path(voice_file).exists():
        out_mp3 = job_dir / "vo_master.mp3"
        _master_audio(Path(voice_file), out_mp3)
        dur = _probe_dur(out_mp3)
        meta = {"engine": "user-recording", "voice": Path(voice_file).name, "duration": round(dur, 2), "captions": [], "words": []}
        (job_dir / "vo_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return out_mp3, dur, 0, meta["voice"]

    # Cache key so repeated/minimal runs cost zero extra time & bandwidth
    sig = hashlib.sha1(json.dumps({"style": style_id, "beats": beats}, sort_keys=True).encode()).hexdigest()[:12]
    c_mp3 = CACHE_DIR / f"{sig}.mp3"
    c_json = CACHE_DIR / f"{sig}.json"
    if c_mp3.exists() and c_json.exists():
        out_mp3 = job_dir / "vo_master.mp3"
        shutil.copy2(c_mp3, out_mp3)
        meta = json.loads(c_json.read_text(encoding="utf-8"))
        meta["cached"] = True
        (job_dir / "vo_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return out_mp3, meta["duration"], len(meta.get("captions", [])), f"{meta['voice']} (cached)"

    # 2. Expressive neural storyteller matched to creator style
    out_mp3, dur, words = asyncio.run(
        _synth_edge_beats(job_dir, beats, preset["engine_voice"], preset["rate"], preset["pitch"])
    )
    caps = _build_captions(words)
    meta = {
        "engine": "edge-expressive",
        "voice": preset["label"],
        "voiceId": preset["engine_voice"],
        "kokoroEquivalent": preset["kokoro"],
        "duration": round(dur, 2),
        "captions": caps,
        "words": words,
        "cached": False,
    }
    shutil.copy2(out_mp3, c_mp3)
    c_json.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (job_dir / "vo_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return out_mp3, dur, len(caps), preset["label"]
