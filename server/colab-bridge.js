// Optional remote Google Colab A100 GPU worker bridge
const fs = require('fs');
const path = require('path');

const CONFIG_FILE = path.resolve(__dirname, '../data/colab.json');

function getColabUrl() {
  if (process.env.COLAB_RENDER_URL) return process.env.COLAB_RENDER_URL.replace(/\/+$/, '');
  try {
    const data = JSON.parse(fs.readFileSync(CONFIG_FILE, 'utf8'));
    return (data.url || '').replace(/\/+$/, '');
  } catch {
    return '';
  }
}

function setColabUrl(url) {
  const clean = String(url || '').trim().replace(/\/+$/, '');
  fs.mkdirSync(path.dirname(CONFIG_FILE), { recursive: true });
  fs.writeFileSync(CONFIG_FILE, JSON.stringify({ url: clean, updatedAt: new Date().toISOString() }, null, 2));
  return clean;
}

async function checkColab() {
  const url = getColabUrl();
  if (!url) return { configured: false, online: false, url: '', gpu: null };
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3500);
    const res = await fetch(`${url}/health`, { signal: ctrl.signal });
    clearTimeout(timer);
    if (!res.ok) return { configured: true, online: false, url, gpu: null };
    const info = await res.json();
    return { configured: true, online: !!info.ok, url, gpu: info.gpu || 'GPU', driveOut: info.driveOut || '' };
  } catch (e) {
    return { configured: true, online: false, url, gpu: null, error: String(e.message || e) };
  }
}

async function startColabRender(topic, opts = {}) {
  const url = getColabUrl();
  if (!url) throw new Error('Colab GPU URL not configured');
  const res = await fetch(`${url}/render`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ topic, voice: opts.voice || 'am_michael', fps: opts.fps || 60, looping: true })
  });
  if (!res.ok) throw new Error(`Colab worker HTTP ${res.status}`);
  const data = await res.json();
  return { ...data, remoteBaseUrl: url };
}

module.exports = { getColabUrl, setColabUrl, checkColab, startColabRender };
