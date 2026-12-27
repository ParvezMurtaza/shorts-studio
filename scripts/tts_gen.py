#!/usr/bin/env python3
import argparse
import asyncio
import json
from pathlib import Path
import edge_tts

# 12 expressive, free neural narrator presets tuned with natural rate + pitch
NARRATORS = {
    "zach":        {"voice": "en-US-AndrewMultilingualNeural",  "rate": "+11%", "pitch": "-3Hz",  "label": "Andrew — Zack D. Classic"},
    "brian":       {"voice": "en-US-BrianMultilingualNeural",   "rate": "+9%",  "pitch": "-4Hz",  "label": "Brian — Casual Explainer"},
    "roger":       {"voice": "en-US-RogerNeural",               "rate": "+10%", "pitch": "-5Hz",  "label": "Roger — Lively Host"},
    "steffan":     {"voice": "en-US-SteffanNeural",             "rate": "+8%",  "pitch": "-6Hz",  "label": "Steffan — Sharp Facts"},
    "christopher": {"voice": "en-US-ChristopherNeural",         "rate": "+4%",  "pitch": "-8Hz",  "label": "Christopher — Deep Doc"},
    "deep":        {"voice": "en-US-ChristopherNeural",         "rate": "+4%",  "pitch": "-8Hz",  "label": "Christopher — Deep Doc"},
    "guy":         {"voice": "en-US-GuyNeural",                 "rate": "+13%", "pitch": "-2Hz",  "label": "Guy — Hype Science"},
    "hype":        {"voice": "en-US-GuyNeural",                 "rate": "+13%", "pitch": "-2Hz",  "label": "Guy — Hype Science"},
    "eric":        {"voice": "en-US-EricNeural",                "rate": "+9%",  "pitch": "-4Hz",  "label": "Eric — Mystery Files"},
    "oliver":      {"voice": "en-GB-OliverNeural",              "rate": "+6%",  "pitch": "-4Hz",  "label": "Oliver — British Narrator"},
    "liam":        {"voice": "en-CA-LiamNeural",                "rate": "+8%",  "pitch": "-3Hz",  "label": "Liam — Friendly Curious"},
    "william":     {"voice": "en-AU-WilliamMultilingualNeural", "rate": "+7%",  "pitch": "-3Hz",  "label": "William — Aussie Story"},
    "ava":         {"voice": "en-US-AvaMultilingualNeural",     "rate": "+8%",  "pitch": "+0Hz",  "label": "Ava — Expressive Story"},
    "calm":        {"voice": "en-US-AvaMultilingualNeural",     "rate": "+8%",  "pitch": "+0Hz",  "label": "Ava — Expressive Story"},
    "emma":        {"voice": "en-US-EmmaMultilingualNeural",    "rate": "+10%", "pitch": "+0Hz",  "label": "Emma — Clear Explainer"},
}


async def generate(text: str, voice_key: str, out_mp3: Path, out_json: Path | None):
    preset = NARRATORS.get(voice_key)
    if preset:
        voice, rate, pitch = preset["voice"], preset["rate"], preset["pitch"]
    else:
        voice = voice_key if "Neural" in voice_key else NARRATORS["zach"]["voice"]
        rate, pitch = "+9%", "-3Hz"

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    words = []
    with open(out_mp3, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                words.append({"w": chunk["text"], "a": round(start, 3), "b": round(start + dur, 3)})

    chunks = []
    for i in range(0, len(words), 3):
        grp = words[i:i + 3]
        chunks.append({
            "a": grp[0]["a"],
            "b": grp[-1]["b"],
            "words": [x["w"] for x in grp],
            "text": " ".join(x["w"] for x in grp),
        })

    duration = round(words[-1]["b"] + 0.35, 3) if words else 15.0
    payload = {
        "voice": voice,
        "voiceKey": voice_key,
        "rate": rate,
        "pitch": pitch,
        "duration": duration,
        "audioPath": str(out_mp3),
        "chunks": chunks,
        "words": words,
    }
    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(payload, indent=2))
    print(json.dumps({"ok": True, "voice": voice, "voiceKey": voice_key, "duration": duration, "words": len(words)}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--voice", default="zach")
    p.add_argument("--text", required=True)
    p.add_argument("--out-mp3", required=True)
    p.add_argument("--out-json", default="")
    args = p.parse_args()
    out_json = Path(args.out_json) if args.out_json else None
    asyncio.run(generate(args.text, args.voice, Path(args.out_mp3), out_json))


if __name__ == "__main__":
    main()
