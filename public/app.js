(() => {
  const $ = id => document.getElementById(id);
  let projectsCache = [];

  function renderProjects(list) {
    projectsCache = list;
    $('projectsList').innerHTML = list.length ? list.map(p => `
      <div class="proj">
        <div class="proj-top">
          <strong>${escapeHtml(p.title)}</strong>
          <span class="badge grade">${p.retention ? p.retention.grade : 'A'}</span>
        </div>
        <div style="display:flex; gap:6px; margin:6px 0; flex-wrap:wrap;">
          <span class="badge">${escapeHtml(p.styleId || 'zach-d-films')}</span>
          <span class="badge">${escapeHtml((p.lightingMood || 'day').toUpperCase())}</span>
          <span class="badge">${p.durationSec || 20}s</span>
        </div>
        <p style="font-size:12px; color:#96a0bf; margin:6px 0;">${escapeHtml(p.script || '')}</p>
        <button class="btn" onclick="window.__delProj('${p.id}')" style="padding:5px 9px; font-size:11px;">Delete</button>
      </div>`).join('') : '<p class="status">No projects yet.</p>';
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
  }

  window.__delProj = async id => {
    await fetch(`/api/projects/${id}`, { method: 'DELETE' });
    loadProjects();
  };

  async function loadProjects() {
    const data = await fetch('/api/projects').then(r => r.json());
    renderProjects(data.projects || []);
  }

  async function loadSkills() {
    const s = await fetch('/api/skills').then(r => r.json());
    $('skillsMeta').textContent = `${s.installedCount} GitHub skills · Master Animated Shorts: ${s.masterShortsPresent ? 'Installed' : 'Missing'}`;
    $('skillsList').innerHTML = s.catalog.map(c => `<span class="pill">${escapeHtml(c.id)}</span>`).join('');
    $('styleId').innerHTML = s.catalog.map(c => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join('');
  }

  async function loadYT() {
    const y = await fetch('/api/youtube/status').then(r => r.json());
    $('ytStatus').textContent = y.hint;
  }

  $('createForm').addEventListener('submit', async e => {
    e.preventDefault();
    const payload = {
      title: $('title').value.trim(),
      styleId: $('styleId').value,
      lightingMood: $('lightingMood').value,
      durationSec: Number($('durationSec').value || 20),
      script: $('script').value.trim()
    };
    await fetch('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    e.target.reset();
    loadProjects();
  });

  $('exportAllBtn').addEventListener('click', () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify({ projects: projectsCache }, null, 2)], { type: 'application/json' }));
    a.download = 'shorts-studio-sync.json';
    a.click();
  });

  try {
    const es = new EventSource('/api/events');
    es.addEventListener('hello', () => { $('syncStatus').textContent = 'Live phone ↔ laptop sync connected'; });
    es.addEventListener('projects', () => loadProjects());
    es.onerror = () => { $('syncStatus').textContent = 'Offline / reconnecting…'; };
  } catch {
    $('syncStatus').textContent = 'Sync ready';
  }

  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
  loadSkills();
  loadProjects();
  loadYT();
})();
