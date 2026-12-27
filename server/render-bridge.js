const fs = require('fs');
const path = require('path');

const REPO_DIR = process.env.SKILLS_REPO_DIR || path.resolve(__dirname, '../../claude-animation-skills');
const MASTER_DIR = process.env.MASTER_SHORTS_DIR || path.resolve(__dirname, '../../master-animated-shorts');

const CATALOG = [
  { id: 'zach-d-films', name: 'Zack D. Films 3D', category: '3D Viral', fps: 30, desc: 'Blue studio sky, brushed steel armor, GLSL force ripple, dramatic multi-shot cuts.' },
  { id: 'stick-figure', name: 'Stick Figure', category: 'Explainer', fps: 30, desc: 'Clean expressive stick-figure storytelling with fast visual gags.' },
  { id: 'ps2', name: 'PS2 Retro 3D', category: 'Game Style', fps: 30, desc: 'Wet neon roads, low-res affine charm, wanted stars & MISSION PASSED slam.' },
  { id: 'sims', name: 'Sims Isometric', category: 'Game Style', fps: 30, desc: 'Floating green plumbob, isometric room drama & status bars.' },
  { id: 'roblox', name: 'Roblox Obby', category: 'Game Style', fps: 30, desc: 'Blocky avatars, bright obby obstacles & punchy reactions.' },
  { id: 'vox', name: 'Vox Paper Collage', category: 'Editorial', fps: 30, desc: 'Textured paper maps, red yarn pins & highlighter swipes.' },
  { id: 'kurzgesagt', name: 'Kurzgesagt Flat', category: 'Science', fps: 30, desc: 'Vibrant glowing planets, crisp vector tags & scale reveals.' },
  { id: 'anthropic', name: 'Anthropic Editorial', category: 'Editorial', fps: 30, desc: 'Warm minimal worlds with clean geometric storytelling.' },
  { id: 'low-poly', name: 'Low-Poly Cinema', category: '3D Stylized', fps: 30, desc: 'Faceted 3D environments with dramatic atmospheric lighting.' },
  { id: 'minecraft', name: 'Minecraft Voxel', category: 'Game Style', fps: 30, desc: 'Blocky voxel worlds, punchy camera zooms & crafting beats.' },
  { id: 'dan-koe', name: 'Dan Koe Minimal', category: 'Philosophy', fps: 30, desc: 'High-contrast monochrome diagrams & crisp kinetic typography.' },
  { id: 'map-route', name: 'Map Route', category: 'Editorial', fps: 30, desc: 'Animated geographic route lines, zoom dives & callouts.' },
  { id: 'breakdown', name: 'Breakdown Diagram', category: 'Explainer', fps: 30, desc: 'Exploded mechanical/system breakdown with numbered callouts.' },
  { id: 'graph', name: 'Data Graph', category: 'Editorial', fps: 30, desc: 'Animated curve reveals, callout dots & dramatic spikes.' },
  { id: 'minimalistic-graphics', name: 'Minimal Graphics', category: 'Design', fps: 30, desc: 'Clean high-contrast shapes paced tightly to voiceover.' }
];

const LIGHTING_PRESETS = {
  day:   { hemiSky: '#8C98FF', hemiGnd: '#6A588C', level: 1.30, bloom: 0.14 },
  dusk:  { hemiSky: '#A89CFF', hemiGnd: '#503470', level: 1.15, bloom: 0.42 },
  night: { hemiSky: '#3A48C0', hemiGnd: '#1E1436', level: 0.75, bloom: 0.42 },
  forge: { hemiSky: '#5258E8', hemiGnd: '#3A2470', level: 1.65, bloom: 0.42 }
};

function listInstalledSkills() {
  const skillsDir = path.join(REPO_DIR, 'skills');
  if (!fs.existsSync(skillsDir)) return [];
  return fs.readdirSync(skillsDir).filter(name => {
    try { return fs.statSync(path.join(skillsDir, name)).isDirectory(); }
    catch { return false; }
  });
}

function scoreRetention(script = '', durationSec = 20) {
  const text = String(script || '').trim();
  const words = text.split(/\s+/).filter(Boolean);
  const wps = durationSec > 0 ? words.length / durationSec : 0;
  const hasHook = words.length >= 4 && /^(if|what|why|could|watch|never|how|stop|this)/i.test(text);
  const hasTwist = /\b(but|however|except|turns out|instead)\b/i.test(text);
  const hasPayoff = /\b(so|therefore|through|pierce|win|reason|result)\b/i.test(text);
  let score = 60;
  if (hasHook) score += 12;
  if (hasTwist) score += 14;
  if (hasPayoff) score += 8;
  if (wps >= 1.8 && wps <= 3.3) score += 6;
  const grade = score >= 92 ? 'A+' : score >= 84 ? 'A' : score >= 74 ? 'B+' : 'B';
  return { score, grade, wordCount: words.length, wordsPerSec: Number(wps.toFixed(2)), hasHook, hasTwist, hasPayoff };
}

function buildPlan(project) {
  const styleId = project.styleId || 'zach-d-films';
  const mood = LIGHTING_PRESETS[project.lightingMood] ? project.lightingMood : 'day';
  const repoSpec = {
    title: project.title || 'Untitled Short',
    style: styleId,
    durationSec: Number(project.durationSec || 20),
    hook: project.hook || '',
    script: project.script || '',
    resolution: [1080, 1920],
    fps: 30,
    lighting: { preset: mood, ...LIGHTING_PRESETS[mood] },
    acting: { rule: 'hold-anticipation-snap-stop', faceLeadFrames: 10 },
    captions: { maxWords: 3, style: 'kinetic-pop', safeZone: true }
  };
  const renderCmd = [
    `cp -R ~/claude-animation-skills/skills/${styleId}/engine ~/shorts-builds/${styleId} 2>/dev/null || true`,
    `cd ~/shorts-builds/${styleId}`,
    `node render.mjs video silent.mp4 30`,
    `ffmpeg -i silent.mp4 -i audio/vo.wav -vf scale=1080:1920:flags=lanczos -c:v libx264 -crf 17 -pix_fmt yuv420p -af "apad,loudnorm=I=-14:TP=-1.5" -c:a aac out-hd.mp4`
  ].join('\n');
  return { repoSpec, renderCmd };
}

module.exports = {
  REPO_DIR,
  MASTER_DIR,
  CATALOG,
  LIGHTING_PRESETS,
  listInstalledSkills,
  scoreRetention,
  buildPlan
};
