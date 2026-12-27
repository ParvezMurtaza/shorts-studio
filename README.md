# Helium Shorts Studio (Pro 3D)

Synced Laptop + Phone PWA built around:
- **[artemnovitckii/claude-animation-skills](https://github.com/artemnovitckii/claude-animation-skills)** (all 16 skill engines in `/home/antigravity/claude-animation-skills`)
- **Master Animated Shorts** (`/home/antigravity/master-animated-shorts`) — procedural PBR textures + bump maps, violet-shadow lighting moods (`DAY`, `DUSK`, `NIGHT`, `FORGE`), and Hold→Anticipation→Snap acting rules.

## Quick Start (Laptop)
```bash
cd shorts-studio
bash scripts/setup-laptop.sh --voice   # installs ffmpeg, skills & optional Kokoro voice
npm start                              # prints your Wi-Fi URL for live phone + laptop sync
```
On Windows:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-laptop.ps1 -Voice
npm start
```

## Key Features
- **3D Studio (`/zach3d.html`)**: Real-time WebGL 3D 5-shot Zack D. Films-style engine with procedural steel/wood/floor PBR textures + bump maps, 4 lighting moods, hitstop/Dutch tilt/FOV whip-zoom camera rig, ejected brass shell casing, dust motes, speed lines, kinetic captions & WebM recording.
- **Live Sync Server (`server/index.js`)**: Zero npm dependencies, SSE real-time sync (`/api/events`), project CRUD, retention scoring, and exact `spec.json` generation.
- **YouTube Shorts Uploader (`server/youtube.js`)**: OAuth 2.0 resumable Shorts upload configured via `.env` (no hardcoded secrets).
