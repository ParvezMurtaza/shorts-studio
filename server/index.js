const http = require('http');
const fs = require('fs');
const path = require('path');
const os = require('os');
const crypto = require('crypto');
const { execFile, spawn } = require('child_process');
const bridge = require('./render-bridge');
const youtube = require('./youtube');
const colab = require('./colab-bridge');

const PORT = Number(process.env.PORT || 4170);
const PUBLIC_DIR = path.resolve(__dirname, '../public');
const DATA_FILE = path.resolve(__dirname, '../data/projects.json');
const JOBS_DIR = path.resolve(__dirname, '../data/jobs');
const TTS_SCRIPT = path.resolve(__dirname, '../scripts/tts_gen.py');
const AUTO_RENDER_SCRIPT = path.resolve(__dirname, '../scripts/auto_render_job.py');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.fbx': 'application/octet-stream',
  '.glb': 'model/gltf-binary',
  '.mp3': 'audio/mpeg',
  '.mp4': 'video/mp4',
  '.wav': 'audio/wav',
  '.webmanifest': 'application/manifest+json'
};

function readProjects() {
  try { return JSON.parse(fs.readFileSync(DATA_FILE, 'utf8')); }
  catch { return []; }
}

function writeProjects(list) {
  fs.mkdirSync(path.dirname(DATA_FILE), { recursive: true });
  fs.writeFileSync(DATA_FILE, JSON.stringify(list, null, 2));
}

const clients = new Set();
function broadcast(event, payload) {
  const msg = `event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`;
  for (const res of clients) {
    try { res.write(msg); } catch { clients.delete(res); }
  }
}

function sendJson(res, code, data) {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*' });
  res.end(JSON.stringify(data));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let raw = '';
    req.on('data', chunk => raw += chunk);
    req.on('end', () => {
      try { resolve(raw ? JSON.parse(raw) : {}); }
      catch (e) { reject(e); }
    });
    req.on('error', reject);
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  const p = url.pathname;

  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE,OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type'
    });
    return res.end();
  }

  if (p === '/api/health') {
    return sendJson(res, 200, { ok: true, app: 'helium-shorts-studio', version: '2.0.0', time: new Date().toISOString() });
  }

  if (p === '/api/events') {
    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Connection': 'keep-alive',
      'Access-Control-Allow-Origin': '*'
    });
    res.write(`event: hello\ndata: {"ok":true}\n\n`);
    clients.add(res);
    req.on('close', () => clients.delete(res));
    return;
  }

  if (p === '/api/skills') {
    const installed = bridge.listInstalledSkills();
    return sendJson(res, 200, {
      repoPresent: fs.existsSync(bridge.REPO_DIR),
      masterShortsPresent: fs.existsSync(bridge.MASTER_DIR),
      installedCount: installed.length,
      installed,
      catalog: bridge.CATALOG,
      lightingPresets: bridge.LIGHTING_PRESETS
    });
  }

  if (p === '/api/tts' && req.method === 'POST') {
    try {
      const body = await readBody(req);
      const text = String(body.text || '').trim();
      const voice = String(body.voice || 'zach').trim();
      if (!text) return sendJson(res, 400, { error: 'text required' });
      const hash = crypto.createHash('sha1').update(`${voice}:${text}`).digest('hex').slice(0, 10);
      const audioDir = path.join(PUBLIC_DIR, 'audio');
      fs.mkdirSync(audioDir, { recursive: true });
      const outMp3 = path.join(audioDir, `vo_${hash}.mp3`);
      const outJson = path.join(audioDir, `vo_${hash}.json`);
      if (fs.existsSync(outMp3) && fs.existsSync(outJson)) {
        const meta = JSON.parse(fs.readFileSync(outJson, 'utf8'));
        return sendJson(res, 200, { ...meta, audioUrl: `/audio/vo_${hash}.mp3`, cached: true });
      }
      await new Promise((resolve, reject) => {
        execFile('python3', [TTS_SCRIPT, '--voice', voice, '--text', text, '--out-mp3', outMp3, '--out-json', outJson], { timeout: 30000 }, (err, stdout, stderr) => {
          if (err) return reject(new Error(stderr || err.message));
          resolve(stdout);
        });
      });
      const meta = JSON.parse(fs.readFileSync(outJson, 'utf8'));
      return sendJson(res, 200, { ...meta, audioUrl: `/audio/vo_${hash}.mp3`, cached: false });
    } catch (e) {
      return sendJson(res, 500, { error: String(e.message || e) });
    }
  }

  if (p === '/api/generate' && req.method === 'POST') {
    try {
      const body = await readBody(req);
      const topic = String(body.topic || '').trim() || 'Could ancient armor stop a bullet?';
      const isSpace = /space|black hole|planet|sun|star|gravity|moon|mars|galaxy|universe|nasa/i.test(topic);
      const isOcean = /ocean|sub|submarine|deep|sea|water|pressure|shark|whale|titanic/i.test(topic);
      const isCrowd = /crowd|mob|war|battle|army|riot|protest|fight|people|history|empire|angry|brain|mind/i.test(topic);
      const isArmor = /armor|bullet|gun|sword|shield|mace|arrow|knight|metal|steel|medieval|weapon/i.test(topic);

      const q = encodeURIComponent(topic);
      let title, script, tags, world, mood, cap, voice, driveModel, webModels, scenes;
      const cleanT = topic.replace(/\?$/, '');

      if (isSpace) {
        title = `${cleanT}? The Physics Will Blow Your Mind`;
        script = `What really happens with ${cleanT.toLowerCase()}? Most people picture a quiet float through empty darkness. But once you cross the danger zone, gravity stops playing fair. Space bends unevenly, pulling your feet thousands of times harder than your head. Nearby debris whips around a glowing ring at near light speed. Time itself slows to a crawl from the outside. So physics turns one simple mistake into pure stretched light.`;
        tags = '#shorts #space #blackhole #physics #3danimation #science #universe #viral #facts';
        world = 'space'; mood = 'night'; cap = 'neon'; voice = 'guy';
        driveModel = 'MikeAlger.fbx + CC3_Base_Plus PBR';
        webModels = [
          { name: 'Sketchfab: Rigged Astronaut', url: 'https://sketchfab.com/search?features=downloadable+rigged&q=astronaut&type=models' },
          { name: 'Poly Haven: Night HDRIs', url: 'https://polyhaven.com/hdris' }
        ];
        scenes = ['establish', 'myth', 'twist', 'particles', 'compare', 'finale'];
      } else if (isOcean) {
        title = `${cleanT}? What Deep Pressure Actually Does`;
        script = `Most people think steel can handle anything underwater. But dive deep enough and every single inch gets squeezed by tons of ocean weight. A tiny dent doesn't stay small for long. The instant hull geometry slips, outside pressure crushes inward faster than your brain can even blink. Air pockets heat up like a flash furnace in milliseconds. So one microscopic flaw destroys the entire vessel in a single frame.`;
        tags = '#shorts #ocean #submarine #physics #3danimation #science #engineering #viral #facts';
        world = 'ocean'; mood = 'night'; cap = 'hormozi'; voice = 'steffan';
        driveModel = 'MikeAlger.fbx + CC3_Base_Plus PBR';
        webModels = [
          { name: 'Sketchfab: Submarine 3D', url: 'https://sketchfab.com/search?features=downloadable&q=submarine&type=models' },
          { name: 'Mixamo: Free Animated Humans', url: 'https://www.mixamo.com/' }
        ];
        scenes = ['establish', 'myth', 'twist', 'particles', 'compare', 'finale'];
      } else if (isCrowd) {
        title = `Why ${cleanT} (3D Breakdown)`;
        script = `Look closely at this crowd — it looks completely chaotic at first. People assume everyone is making independent choices. But the second density passes a tipping point, physics takes over psychology. One small push ripples through dozens of bodies faster than anyone can react. Arms lock, footing vanishes, and momentum multiplies with every step. That is why engineers design wide curved exits. So one spark never turns into an unstoppable wave.`;
        tags = '#shorts #psychology #history #3danimation #crowd #science #viral #explained';
        world = 'crowd'; mood = 'dusk'; cap = 'cinema'; voice = 'ava';
        driveModel = 'Angry Mob posed.fbx + Black_man_grey_vest PBR';
        webModels = [
          { name: 'Sketchfab: Rigged Crowd', url: 'https://sketchfab.com/search?features=downloadable+rigged&q=human+crowd&type=models' },
          { name: 'Mixamo: Animated People', url: 'https://www.mixamo.com/' }
        ];
        scenes = ['establish', 'myth', 'twist', 'particles', 'compare', 'finale'];
      } else if (isArmor) {
        title = 'Could Ancient Steel Armor Actually Stop a Bullet?';
        script = `If you shot a bullet at ancient armor, most people think solid steel stops it cold. Against a heavy mace, that's actually true — the plate spreads blunt force across your whole chest. But a tiny arrow focuses all its energy into one razor-sharp point. Now crank that speed up ten times with a modern copper round. Steel can't bend fast enough to absorb the shock. So the bullet punches cleanly through both plates.`;
        tags = '#shorts #3danimation #history #science #physics #armor #bullet #viral #facts';
        world = 'armor'; mood = 'day'; cap = 'pop'; voice = 'zach';
        driveModel = 'MikeAlger.fbx + CC3_Base_Plus PBR';
        webModels = [
          { name: 'Sketchfab: Knight (Rigged)', url: 'https://sketchfab.com/search?features=downloadable+rigged&q=knight+armor&type=models' },
          { name: 'Mixamo: Combat Animations', url: 'https://www.mixamo.com/' }
        ];
        scenes = ['establish', 'myth', 'twist', 'particles', 'compare', 'finale'];
      } else {
        title = `The Hidden Truth Behind ${cleanT}`;
        script = `Everyone assumes ${cleanT.toLowerCase()} is just random design. At first glance, sharp shapes look stronger and cleaner. But hidden stress never spreads evenly across a flat corner. Every cycle of pressure piles up in one microscopic spot until a tiny crack forms. Once that crack opens, energy rockets straight across the whole structure. That is why engineers curve every critical edge. So the force glides smoothly around instead of snapping.`;
        tags = '#shorts #explained #3danimation #science #viral #engineering #physics #facts';
        world = 'engineering'; mood = 'day'; cap = 'hormozi'; voice = 'brian';
        driveModel = 'MikeAlger.fbx + CC3_Base_Plus PBR';
        webModels = [
          { name: `Sketchfab: "${topic}"`, url: `https://sketchfab.com/search?features=downloadable&q=${q}&type=models` },
          { name: 'Mixamo: Free Rigged Humans', url: 'https://www.mixamo.com/' }
        ];
        scenes = ['establish', 'myth', 'twist', 'particles', 'compare', 'finale'];
      }

      const hash = crypto.createHash('sha1').update(`${voice}:${script}`).digest('hex').slice(0, 10);
      const audioDir = path.join(PUBLIC_DIR, 'audio');
      fs.mkdirSync(audioDir, { recursive: true });
      const outMp3 = path.join(audioDir, `vo_${hash}.mp3`);
      const outJson = path.join(audioDir, `vo_${hash}.json`);
      if (!fs.existsSync(outMp3) || !fs.existsSync(outJson)) {
        await new Promise((resolve, reject) => {
          execFile('python3', [TTS_SCRIPT, '--voice', voice, '--text', script, '--out-mp3', outMp3, '--out-json', outJson], { timeout: 30000 }, (err, stdout, stderr) => {
            if (err) return reject(new Error(stderr || err.message));
            resolve(stdout);
          });
        });
      }
      const meta = JSON.parse(fs.readFileSync(outJson, 'utf8'));
      return sendJson(res, 200, {
        topic, title, script, tags, world, mood, cap, voice, driveModel, webModels,
        audioUrl: `/audio/vo_${hash}.mp3`,
        duration: meta.duration,
        chunks: meta.chunks,
        words: meta.words,
        voiceName: meta.voice
      });
    } catch (e) {
      return sendJson(res, 500, { error: String(e.message || e) });
    }
  }

  if (p === '/api/youtube/status') {
    return sendJson(res, 200, { ...youtube.getStatus(), authUrl: youtube.getAuthUrl() });
  }

  if (p === '/api/projects' && req.method === 'GET') {
    return sendJson(res, 200, { projects: readProjects() });
  }

  if (p === '/api/projects' && req.method === 'POST') {
    try {
      const body = await readBody(req);
      const id = body.id || crypto.randomUUID().slice(0, 8);
      const proj = {
        id,
        title: body.title || 'Untitled Short',
        styleId: body.styleId || 'zach-d-films',
        lightingMood: body.lightingMood || 'day',
        durationSec: Number(body.durationSec || 20),
        hook: body.hook || '',
        script: body.script || '',
        updatedAt: new Date().toISOString()
      };
      proj.retention = bridge.scoreRetention(proj.script, proj.durationSec);
      proj.plan = bridge.buildPlan(proj);
      const list = readProjects();
      list.unshift(proj);
      writeProjects(list);
      broadcast('projects', { action: 'create', project: proj });
      return sendJson(res, 201, proj);
    } catch (e) {
      return sendJson(res, 400, { error: String(e.message || e) });
    }
  }

  if (p.startsWith('/api/projects/') && req.method === 'DELETE') {
    const id = p.split('/').pop();
    const list = readProjects();
    const next = list.filter(x => x.id !== id);
    if (next.length === list.length) return sendJson(res, 404, { error: 'Not found' });
    writeProjects(next);
    broadcast('projects', { action: 'delete', id });
    return sendJson(res, 200, { ok: true, id });
  }

  // Local Three.js modules (zero CDN dependency!)
  if (p.startsWith('/vendor/three/')) {
    const sub = path.normalize(p.slice('/vendor/three/'.length)).replace(/^(\.\.(\/|\\|$))+/, '');
    const tPath = path.join(__dirname, '../node_modules/three', sub);
    if (fs.existsSync(tPath) && fs.statSync(tPath).isFile()) {
      const ext = path.extname(tPath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      return fs.createReadStream(tPath).pipe(res);
    }
    return sendJson(res, 404, { error: 'Not found' });
  }

  // Google Colab A100 GPU worker status & config
  if (p === '/api/colab/status' && req.method === 'GET') {
    const st = await colab.checkColab();
    return sendJson(res, 200, st);
  }

  if (p === '/api/colab/config' && req.method === 'POST') {
    try {
      const body = await readBody(req);
      const url = colab.setColabUrl(body.url || '');
      const st = await colab.checkColab();
      return sendJson(res, 200, { ok: true, url, ...st });
    } catch (e) {
      return sendJson(res, 400, { error: String(e.message || e) });
    }
  }

  // Reference style library (Zack D. Films / Ricks Clips / Zelva Studios) + rea-video workflow
  if (p === '/api/references' && req.method === 'GET') {
    const refFile = path.resolve(__dirname, '../data/references.json');
    const data = fs.existsSync(refFile) ? JSON.parse(fs.readFileSync(refFile, 'utf8')) : { profiles: [] };
    return sendJson(res, 200, { ...data, reaVideoPresent: fs.existsSync('/home/antigravity/rea-video/rea_video/cli.py') });
  }

  // Live status of all integrated engines (comic-print-short, rea-video, sculta, ballistic-3d, Colab A100)
  if (p === '/api/system/status' && req.method === 'GET') {
    const colabSt = await colab.checkColab();
    return sendJson(res, 200, {
      ok: true,
      engines: {
        comicPrintShort: fs.existsSync('/home/antigravity/comic-print-short/engine/film.js'),
        reaVideo: fs.existsSync('/home/antigravity/rea-video/rea_video/cli.py'),
        scultaWasm: fs.existsSync('/home/antigravity/sculta/bin/sculta.mjs'),
        mikeAlgerFbx: fs.existsSync(path.join(PUBLIC_DIR, 'models/MikeAlger.fbx')),
        colabA100: colabSt.online
      },
      colab: colabSt
    });
  }

  // End-to-end 10-stage audio-first render pipeline
  if (p === '/api/auto-render' && req.method === 'POST') {
    try {
      const body = await readBody(req);
      const topic = String(body.topic || '').trim();
      const style = String(body.style || 'auto').trim();
      if (!topic) return sendJson(res, 400, { error: 'topic required' });

      if (body.preferColab !== false) {
        const st = await colab.checkColab();
        if (st.online) {
          const remote = await colab.startColabRender(topic, { voice: body.voice || 'am_michael', fps: 60 });
          return sendJson(res, 202, {
            ok: true,
            mode: 'colab-a100',
            gpu: st.gpu,
            jobId: remote.jobId,
            statusUrl: `${remote.remoteBaseUrl}${remote.statusUrl}`
          });
        }
      }

      const jobId = 'short_' + crypto.randomUUID().slice(0, 8);
      const jobDir = path.join(JOBS_DIR, jobId);
      fs.mkdirSync(jobDir, { recursive: true });
      fs.writeFileSync(path.join(jobDir, 'status.json'), JSON.stringify({ step: 'topic', pct: 5, message: 'Starting 10-stage pipeline...' }));
      const child = spawn('python3', [AUTO_RENDER_SCRIPT, '--job-id', jobId, '--topic', topic, '--style', style], {
        detached: true,
        stdio: 'ignore'
      });
      child.unref();
      return sendJson(res, 202, { ok: true, mode: 'local-cpu', jobId, statusUrl: `/api/auto-render/${jobId}` });
    } catch (e) {
      return sendJson(res, 500, { error: String(e.message || e) });
    }
  }

  if (p.startsWith('/api/auto-render/') && req.method === 'GET') {
    const jobId = path.basename(p);
    const statusFile = path.join(JOBS_DIR, jobId, 'status.json');
    if (!fs.existsSync(statusFile)) return sendJson(res, 404, { error: 'Job not found' });
    return sendJson(res, 200, JSON.parse(fs.readFileSync(statusFile, 'utf8')));
  }

  // Static files
  const rel = p === '/' ? 'index.html' : p.replace(/^\/+/, '');
  const filePath = path.join(PUBLIC_DIR, path.normalize(rel).replace(/^(\.\.(\/|\\|$))+/, ''));
  if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
    const ext = path.extname(filePath).toLowerCase();
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    return fs.createReadStream(filePath).pipe(res);
  }
  sendJson(res, 404, { error: 'Not found' });
});

server.listen(PORT, '0.0.0.0', () => {
  const ifaces = os.networkInterfaces();
  const ips = [];
  for (const name of Object.keys(ifaces)) {
    for (const i of ifaces[name] || []) {
      if (i.family === 'IPv4' && !i.internal) ips.push(i.address);
    }
  }
  console.log(`Helium Shorts Studio running: http://localhost:${PORT}`);
  if (ips.length) console.log(`Phone sync on Wi-Fi: http://${ips[0]}:${PORT}`);
});
