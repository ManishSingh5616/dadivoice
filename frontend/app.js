(() => {
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = s => { s = Math.max(0, Math.round(Number(s) || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const apiBase = () => (localStorage.getItem('dadi_api') || (window.DADI_CONFIG || {}).API_BASE || '').replace(/\/$/, '');
const TYPES = {
  vague_quantity: 'A vague amount', gesture: 'A hand gesture', unit_ambiguous: 'Which spoon or bowl?',
  vague_time: 'A vague time', visual_endpoint: 'Until it looks right', low_confidence: 'Check this word',
};
const EXT = { mp4: 'video/mp4', m4a: 'audio/mp4', mp3: 'audio/mpeg', wav: 'audio/wav', webm: 'video/webm', ogg: 'audio/ogg', flac: 'audio/flac' };
const MAX_MB = 300;
const S = { recipe: null, demo: false, poll: null, file: null, localVideo: null, localFor: null, localFrames: {},
            draft: {}, tab: 'verify', capturing: '', capturedOnce: {}, checks: {}, timers: {} };

/* ------------------------------------------------------------ helpers */
function toast(msg, ms = 4500) {
  const t = $('#toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('show'), ms);
}
async function api(path, method = 'GET', body) {
  const base = apiBase();
  if (!base) throw new Error('Set the API address first (top right).');
  let r;
  try {
    r = await fetch(base + path, { method, headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined });
  } catch (e) { throw new Error('Could not reach the API. Check the address and your connection.'); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
  return data;
}
function show(id) {
  for (const v of ['home', 'processing', 'recipe']) $('#view-' + v).classList.toggle('hidden', v !== id);
  window.scrollTo(0, 0);
}
const ready = () => S.recipe && S.recipe.status === 'READY';
const answers = () => (S.recipe && S.recipe.answers) || {};

/* ------------------------------------------------------------ routing */
function route() {
  clearTimeout(S.poll);
  const h = location.hash; let m;
  if (h === '#/demo') return openDemo();
  if ((m = h.match(/^#\/recipe\/([\w-]+)/))) return openRecipe(m[1]);
  return openHome();
}
window.addEventListener('hashchange', route);

/* ------------------------------------------------------------ home */
async function openHome() {
  S.recipe = null; show('home');
  $('#setup').classList.toggle('hidden', !!apiBase());
  if (!apiBase()) return;
  try {
    const { recipes } = await api('/recipes');
    const list = (recipes || []).filter(r => r.status === 'READY');
    $('#recent').classList.toggle('hidden', !list.length);
    $('#recent-list').innerHTML = list.map(r =>
      `<li><a href="#/recipe/${esc(r.recipeId)}"><span>${esc(r.title)}</span><span class="pill-tag">${r.stats ? r.stats.flags + ' cues' : ''}</span></a></li>`).join('');
  } catch (e) { /* the list is a nicety */ }
}

function pickFile(file) {
  if (!file) return;
  const ext = (file.name.split('.').pop() || '').toLowerCase();
  if (!EXT[ext]) return toast('Please use MP4, M4A, MP3, WAV, WebM, OGG or FLAC. Convert .mov files to MP4 first.');
  if (file.size > MAX_MB * 1024 * 1024) return toast(`That file is over ${MAX_MB} MB. Trim it or export a smaller MP4.`);
  S.file = file;
  $('#drop').classList.add('has');
  $('#drop-title').textContent = file.name;
  $('#drop-sub').textContent = `${(file.size / 1048576).toFixed(1)} MB, ready to upload`;
  $('#btn-start').disabled = false;
  if (!$('#title').value) $('#title').value = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
}

function put(url, blob, type, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('PUT', url); x.setRequestHeader('Content-Type', type);
    if (onProgress) x.upload.onprogress = e => e.lengthComputable && onProgress(e.loaded / e.total);
    x.onload = () => (x.status < 300 ? resolve() : reject(new Error(`Upload failed (${x.status}). Check the bucket CORS settings.`)));
    x.onerror = () => reject(new Error('Upload failed. Check your connection and the bucket CORS settings.'));
    x.send(blob);
  });
}

function setStage(stage, error) {
  const order = ['upload', 'transcribe', 'analyze', 'ready'];
  const at = order.indexOf(stage);
  document.querySelectorAll('#stages li').forEach(li => {
    const i = order.indexOf(li.dataset.s);
    li.className = i < at ? 'done' : i === at ? (stage === 'ready' ? 'done' : 'now') : '';
  });
  $('#proc-error').classList.toggle('hidden', !error);
  $('#proc-error').textContent = error || '';
  $('#proc-title').textContent = error ? 'Something went wrong' : 'Working on it';
}

async function startUpload(e) {
  e.preventDefault();
  if (!S.file) return;
  if (!apiBase()) return $('#setup').classList.remove('hidden'), toast('Paste your API address first.');
  const file = S.file, ext = file.name.split('.').pop().toLowerCase(), type = EXT[ext];
  show('processing'); setStage('upload');
  const bar = $('#upload-bar'), fill = $('#upload-fill'); bar.classList.remove('hidden'); fill.style.width = '0';
  try {
    const created = await api('/recipes', 'POST', { title: $('#title').value.trim(), language: $('#language').value, filename: file.name, contentType: type });
    await put(created.uploadUrl, file, created.contentType || type, p => { fill.style.width = Math.round(p * 100) + '%'; });
    await api(`/recipes/${created.recipeId}/start`, 'POST');
    S.localVideo = URL.createObjectURL(file); S.localFor = created.recipeId;
    bar.classList.add('hidden');
    location.hash = `#/recipe/${created.recipeId}`;
  } catch (err) { bar.classList.add('hidden'); setStage('upload', err.message); }
}

/* ------------------------------------------------------------ open recipe */
async function openRecipe(id) {
  S.demo = false; S.draft = {}; S.checks = JSON.parse(localStorage.getItem('dadi_checks_' + id) || '{}');
  show('processing'); setStage('transcribe'); $('#upload-bar').classList.add('hidden');
  const tick = async () => {
    try {
      const r = await api(`/recipes/${id}`);
      S.recipe = r;
      if (r.status === 'READY') { show('recipe'); renderRecipe(); return ensureFrames(); }
      if (r.status === 'FAILED') return setStage('transcribe', r.errorMessage || 'Processing failed.');
      setStage(r.status === 'ANALYZING' ? 'analyze' : 'transcribe');
      S.poll = setTimeout(tick, 4000);
    } catch (err) { setStage('transcribe', err.message); }
  };
  tick();
}
async function openDemo() {
  S.demo = true; S.draft = {}; S.checks = {};
  try { S.recipe = await (await fetch('demo.json')).json(); } catch (e) { return toast('Could not load the sample.'); }
  show('recipe'); renderRecipe();
}

/* ------------------------------------------------------------ rendering */
function frameSrc(f) {
  if (S.localFrames[f.id]) return S.localFrames[f.id];
  if (f.frameUrl) return f.frameUrl;
  return null;
}
function placeholder(f) {
  const t = fmt(f.frameAt ?? f.startSec);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><rect width="400" height="300" fill="#CBD7DC"/>` +
    `<ellipse cx="200" cy="175" rx="120" ry="62" fill="#5B6B78"/><ellipse cx="200" cy="165" rx="104" ry="48" fill="#E7B23A"/>` +
    `<rect x="318" y="160" width="70" height="12" rx="6" fill="#5B6B78"/><text x="16" y="30" font-family="sans-serif" font-size="18" fill="#1B2A3A">Frame at ${t}</text>` +
    `<text x="16" y="284" font-family="sans-serif" font-size="14" fill="#1B2A3A">Sample illustration. Real runs show your video.</text></svg>`;
  return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
}
function frameHtml(f, interactive) {
  if (f.needsFrame === false) return '';
  const src = frameSrc(f) || (S.demo ? placeholder(f) : null);
  const at = f.frameAt ?? f.startSec;
  const canNudge = interactive && !S.demo;
  const nudge = canNudge ? `<span class="nudge"><button type="button" data-act="nudge" data-id="${f.id}" data-d="-1" aria-label="One second earlier">-1s</button><button type="button" data-act="nudge" data-id="${f.id}" data-d="1" aria-label="One second later">+1s</button></span>` : '';
  const body = src ? `<img src="${esc(src)}" alt="Video frame at ${fmt(at)} for the cue ${esc(f.phrase)}" loading="lazy">` : `<div class="ph" role="img" aria-label="Frame not captured yet"></div>`;
  return `<figure class="frame">${body}<figcaption><span>${src ? '' : 'Capturing, '}at ${fmt(at)}</span>${nudge}</figcaption></figure>`;
}
function progress() {
  const flags = S.recipe.flags || [], done = flags.filter(f => answers()[f.id]).length;
  return { done, total: flags.length, pct: flags.length ? Math.round(done / flags.length * 100) : 100 };
}
function stepHtml(step, withFrames) {
  const flags = (S.recipe.flags || []).filter(f => f.stepN === step.n);
  const text = step.instruction && step.instruction !== step.text ? step.instruction : step.text;
  // Mark the cue phrases inside the original transcript line.
  const marks = flags.map(f => ({ f, i: step.text.indexOf(f.phrase) })).filter(x => x.i >= 0).sort((a, b) => a.i - b.i);
  let out = '', pos = 0;
  for (const { f, i } of marks) {
    if (i < pos) continue;
    out += esc(step.text.slice(pos, i));
    const a = answers()[f.id];
    out += a ? `<span class="resolved">${esc(f.phrase)}<small>= ${esc(a)}</small></span>` : `<span class="pending">${esc(f.phrase)}</span>`;
    pos = i + f.phrase.length;
  }
  out += esc(step.text.slice(pos));
  const eng = text !== step.text ? `<p class="meta">${esc(text)}</p>` : '';
  return { html: out, eng, flags };
}

function renderRecipe() {
  const r = S.recipe, p = progress(), root = $('#view-recipe');
  const flags = r.flags || [];
  root.dataset.tab = S.tab;
  root.innerHTML = `
    <div class="recipe-head">
      <div><h1>${esc(r.title || r.suggestedTitle || 'Your recipe')}</h1>
        <p class="lede">${S.demo ? 'This is a sample made from a made-up Hindi transcript. Upload your own video for the real thing.' : 'Check each cue below, then switch to the cooking checklist.'}</p></div>
      <div class="progress"><div class="ring" style="--p:${p.pct}"><b>${p.pct}%</b></div><div><strong>${p.done} of ${p.total} cues verified</strong><br><span class="pill-tag">${r.stats ? r.stats.steps : (r.steps || []).length} steps found</span></div></div>
    </div>
    <div class="tabs" role="tablist">
      <button role="tab" data-act="tab" data-t="verify" aria-selected="${S.tab === 'verify'}">Verify the cues (${p.total})</button>
      <button role="tab" data-act="tab" data-t="cook" aria-selected="${S.tab === 'cook'}">Cooking checklist</button>
    </div>
    <div class="panel-verify">${S.capturing ? `<p class="cap-status" role="status">${esc(S.capturing)}</p>` : ''}${flags.length ? flags.map(cueHtml).join('') : '<p>No vague cues found. This cook measured everything.</p>'}</div>
    <div class="panel-cook">${cookHtml()}</div>
    <details class="transcript"><summary>Full transcript</summary><p lang="hi">${esc(r.transcript)}</p></details>`;
  updateTimers();
}

function cueHtml(f) {
  const a = answers()[f.id], draft = S.draft[f.id] ?? '';
  const frame = f.needsFrame === false ? '<div class="noframe">No video frame needed for this one.</div>' : frameHtml(f, true);
  const body = a
    ? `<div class="answered"><span>${esc(a)}</span><button class="ghost" data-act="edit" data-id="${f.id}" type="button">Change</button></div>`
    : `<div class="chips" role="group" aria-label="Suggested answers">${(f.options || []).map(o => `<button type="button" class="chip${draft === o ? ' on' : ''}" data-act="chip" data-id="${f.id}" data-v="${esc(o)}">${esc(o)}</button>`).join('')}</div>
       <div class="answer-row"><input type="text" maxlength="200" data-draft="${f.id}" value="${esc(draft)}" placeholder="${f.type === 'low_confidence' ? 'Type the correct word' : 'Or type what the cook says'}" aria-label="Your answer"><button class="primary" data-act="save" data-id="${f.id}" type="button">Save</button></div>
       ${f.hint ? `<p class="hint">${esc(f.hint)}</p>` : ''}`;
  return `<article class="cue${a ? ' done' : ''}" id="cue-${f.id}"><div class="rail"></div><div>
    <p class="cue-kind">${TYPES[f.type] || 'Check this'}${a ? ', verified' : ''}</p>
    <p class="said" lang="hi">${esc(f.phrase)}<small>step ${f.stepN}, ${fmt(f.startSec)}</small></p>
    <p class="q">${esc(f.question)}</p>${body}</div>${frame}</article>`;
}

function cookHtml() {
  const r = S.recipe, p = progress(), steps = r.steps || [];
  const ings = [...new Set(steps.flatMap(s => s.ingredients || []))];
  const open = p.total - p.done;
  const safety = (r.safety || []).length ? `<div class="alert-box"><strong>Before you start</strong><ul>${r.safety.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div>` : '';
  const warn = open ? `<div class="alert-box warn"><strong>${open} cue${open > 1 ? 's' : ''} still unverified.</strong> Those amounts are underlined in red below. Ask the cook, or check the Verify tab.</div>` : '';
  const list = steps.map(s => {
    const { html, eng, flags } = stepHtml(s, true);
    const thumbs = flags.filter(f => f.needsFrame !== false && (answers()[f.id] || s.cues.length === 0)).map(f => `<div class="frame">${frameHtml(f, false)}<div class="meta">${esc(f.type === 'visual_endpoint' ? 'Look for this' : 'This much')}: ${esc(answers()[f.id] || 'not verified')}</div></div>`).join('');
    const checked = !!S.checks[s.n];
    const dur = s.durationMin ? `<button class="timer" type="button" data-act="timer" data-n="${s.n}" data-m="${s.durationMin}" data-timer="${s.n}">Start ${s.durationMin} min timer</button>` : '';
    const cues = (s.cues || []).length ? `<span>Look for: ${esc(s.cues.join(', '))}</span>` : '';
    const amounts = (s.quantities || []).length ? `<span>Amounts: ${esc(s.quantities.join(', '))}</span>` : '';
    return `<div class="step${checked ? ' checked' : ''}"><input type="checkbox" id="chk-${s.n}" data-act="check" data-n="${s.n}" ${checked ? 'checked' : ''} aria-label="Step ${s.n} done">
      <div><h3><label for="chk-${s.n}">${esc(s.title)}</label></h3><p class="instr" lang="hi">${html}</p>${eng}<div class="meta">${amounts}${cues}${dur}</div>${thumbs ? `<div class="thumbs">${thumbs}</div>` : ''}</div></div>`;
  }).join('');
  return `${warn}${safety}<p><strong>You will need:</strong> ${esc(ings.join(', ') || 'see the steps')}</p>${list}
    <div class="actions"><button class="primary" data-act="print" type="button">Print or save as PDF</button><button class="ghost" data-act="copy" type="button">Copy as text</button></div>`;
}

/* ------------------------------------------------------------ interactions */
document.addEventListener('input', e => { const id = e.target.dataset && e.target.dataset.draft; if (id) S.draft[id] = e.target.value; });
document.addEventListener('keydown', e => {
  const id = e.target.dataset && e.target.dataset.draft;
  if (id && e.key === 'Enter') { e.preventDefault(); saveAnswer(id); }
});
document.addEventListener('click', e => {
  const b = e.target.closest('[data-act]'); if (!b) return;
  const act = b.dataset.act, id = b.dataset.id;
  if (act === 'tab') { S.tab = b.dataset.t; renderRecipe(); }
  else if (act === 'chip') { S.draft[id] = b.dataset.v; renderRecipe(); const el = $(`#cue-${id} input`); if (el) el.focus(); }
  else if (act === 'save') saveAnswer(id);
  else if (act === 'edit') { S.draft[id] = answers()[id]; delete S.recipe.answers[id]; saveAnswer(id, '', true); }
  else if (act === 'nudge') nudge(id, Number(b.dataset.d));
  else if (act === 'timer') startTimer(Number(b.dataset.n), Number(b.dataset.m));
  else if (act === 'print') { S.tab = 'cook'; renderRecipe(); window.print(); }
  else if (act === 'copy') copyText();
});
document.addEventListener('change', e => {
  if (e.target.dataset && e.target.dataset.act === 'check') {
    S.checks[e.target.dataset.n] = e.target.checked;
    if (!S.demo && S.recipe) localStorage.setItem('dadi_checks_' + S.recipe.recipeId, JSON.stringify(S.checks));
    e.target.closest('.step').classList.toggle('checked', e.target.checked);
  }
});

async function saveAnswer(id, value, clearing) {
  const v = clearing ? '' : String((value ?? S.draft[id] ?? '')).trim();
  if (!clearing && !v) return toast('Pick an option or type an answer first.');
  if (!S.recipe.answers) S.recipe.answers = {};
  if (v) { S.recipe.answers[id] = v; delete S.draft[id]; } else delete S.recipe.answers[id];
  renderRecipe();
  if (S.demo) return;
  try { await api(`/recipes/${S.recipe.recipeId}/answers`, 'POST', { flagId: id, answer: v }); }
  catch (err) { toast(err.message); }
}

/* ------------------------------------------------------------ frame capture */
function loadVideo() {
  const local = S.localFor === S.recipe.recipeId && S.localVideo;
  const src = local || S.recipe.videoUrl;
  if (!src) return Promise.reject(new Error('No video available.'));
  return new Promise((resolve, reject) => {
    const v = document.createElement('video');
    v.muted = true; v.playsInline = true; v.preload = 'auto';
    if (!local) v.crossOrigin = 'anonymous';
    v.onloadedmetadata = () => resolve(v);
    v.onerror = () => reject(new Error('This browser could not decode the video, so frames were skipped. Try Chrome with an H.264 MP4.'));
    v.src = src;
  });
}
function grab(v, t) {
  return new Promise((resolve, reject) => {
    const target = Math.max(0, Math.min(t, (v.duration || t) - 0.1));
    const done = () => {
      try {
        const sc = Math.min(1, 640 / v.videoWidth), c = document.createElement('canvas');
        c.width = Math.round(v.videoWidth * sc); c.height = Math.round(v.videoHeight * sc);
        c.getContext('2d').drawImage(v, 0, 0, c.width, c.height);
        c.toBlob(b => (b ? resolve(b) : reject(new Error('Could not read the frame.'))), 'image/jpeg', 0.82);
      } catch (e) { reject(new Error('Frame capture was blocked (bucket CORS).')); }
    };
    if (Math.abs(v.currentTime - target) < 0.02) return done();
    const timer = setTimeout(() => reject(new Error('Seeking the video timed out.')), 10000);
    v.addEventListener('seeked', () => { clearTimeout(timer); done(); }, { once: true });
    v.currentTime = target;
  });
}
async function captureAndUpload(v, f, t) {
  const blob = await grab(v, t);
  S.localFrames[f.id] = URL.createObjectURL(blob);
  f.frameAt = t;
  const up = await api(`/recipes/${S.recipe.recipeId}/flags/${f.id}/frame`, 'POST', { frameAt: t });
  await put(up.uploadUrl, blob, 'image/jpeg');
}
async function ensureFrames() {
  if (S.demo || !ready()) return;
  const need = S.recipe.flags.filter(f => f.needsFrame !== false && !f.frameUrl && !S.localFrames[f.id] && !S.capturedOnce[S.recipe.recipeId + f.id]);
  if (!need.length) return;
  try {
    const v = await loadVideo();
    for (let i = 0; i < need.length; i++) {
      S.capturedOnce[S.recipe.recipeId + need[i].id] = true;
      S.capturing = `Capturing frames from the video (${i + 1} of ${need.length})`; renderRecipe();
      await captureAndUpload(v, need[i], need[i].frameAt ?? need[i].startSec);
    }
  } catch (err) { toast(err.message, 8000); }
  S.capturing = ''; renderRecipe();
}
async function nudge(id, d) {
  const f = S.recipe.flags.find(x => x.id === id); if (!f) return;
  try {
    const v = await loadVideo();
    S.capturing = 'Capturing a new frame'; renderRecipe();
    await captureAndUpload(v, f, Math.max(0, (f.frameAt ?? f.startSec) + d));
  } catch (err) { toast(err.message, 8000); }
  S.capturing = ''; renderRecipe();
}

/* ------------------------------------------------------------ timers, copy */
function beep() {
  try { const c = new (window.AudioContext || window.webkitAudioContext)(), o = c.createOscillator(); o.frequency.value = 880; o.connect(c.destination); o.start(); setTimeout(() => { o.stop(); c.close(); }, 500); } catch (e) { /* no audio */ }
}
function startTimer(n, minutes) {
  const t = S.timers[n]; if (t && t.int) { clearInterval(t.int); delete S.timers[n]; return updateTimers(); }
  S.timers[n] = { end: Date.now() + minutes * 60000, minutes };
  S.timers[n].int = setInterval(() => {
    if (Date.now() >= S.timers[n].end) { clearInterval(S.timers[n].int); delete S.timers[n]; beep(); toast(`Timer for step ${n} is done. Check the cue before moving on.`, 10000); }
    updateTimers();
  }, 1000);
  updateTimers();
}
function updateTimers() {
  document.querySelectorAll('[data-timer]').forEach(el => {
    const n = el.dataset.timer, t = S.timers[n];
    if (!t) return void (el.textContent = `Start ${el.dataset.m} min timer`);
    const left = Math.max(0, Math.round((t.end - Date.now()) / 1000));
    el.textContent = `${fmt(left)} left, tap to stop`;
  });
}
function copyText() {
  const r = S.recipe, lines = [r.title || 'Recipe', ''];
  (r.steps || []).forEach(s => {
    let text = s.text;
    (r.flags || []).filter(f => f.stepN === s.n && answers()[f.id]).forEach(f => { text = text.replace(f.phrase, `${f.phrase} (${answers()[f.id]})`); });
    lines.push(`${s.n}. ${text}`);
    if (s.durationMin) lines.push(`   Time: about ${s.durationMin} min`);
  });
  if ((r.safety || []).length) lines.push('', 'Safety:', ...r.safety.map(x => '- ' + x));
  navigator.clipboard.writeText(lines.join('\n')).then(() => toast('Copied.'), () => toast('Could not copy. Select the text and copy it manually.'));
}

/* ------------------------------------------------------------ boot */
function boot() {
  const drop = $('#drop');
  $('#file').addEventListener('change', e => pickFile(e.target.files[0]));
  ['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', e => pickFile(e.dataTransfer.files[0]));
  $('#upload-form').addEventListener('submit', startUpload);
  $('#setup-form').addEventListener('submit', e => {
    e.preventDefault(); localStorage.setItem('dadi_api', $('#api-input').value.trim()); toast('API address saved.'); openHome();
  });
  $('#btn-api').addEventListener('click', () => {
    const v = prompt('Paste your API address (the ApiUrl output)', apiBase());
    if (v !== null) { localStorage.setItem('dadi_api', v.trim()); route(); }
  });
  route();
}
boot();
})();