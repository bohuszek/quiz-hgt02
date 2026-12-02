'use strict';
/* Quiz HGT.02 — pytania z arkuszy CKE, rosnąca blokada po błędnej odpowiedzi, rundy co kilka minut. */

const KEY = 'hgtquiz.v1';
const LETTERS = 'ABCD';
const GAPS = [3, 10, 30, 90, 250, 600];   // po ilu innych pytaniach wraca pytanie z danego "pudełka"
const DEFAULT_CFG = { roundSize: 3, intervalMin: 10, baseLock: 5, maxLock: 120, pin: '' };

const $app = document.getElementById('app');
const $zoom = document.getElementById('zoom');
let DATA = null, BYID = {};
let S = load();
let view = 'quiz';
let ticker = null;

/* ---------- stan ---------- */
function load() {
  let s = {};
  try { s = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { s = {}; }
  s.cfg = Object.assign({}, DEFAULT_CFG, s.cfg || {});
  s.q = s.q || {}; s.days = s.days || {};
  s.seq = s.seq || 0; s.level = s.level || 0; s.lockUntil = s.lockUntil || 0; s.lockLen = s.lockLen || 0;
  s.cur = s.cur || null; s.round = s.round || null; s.nextRoundAt = s.nextRoundAt || 0;
  return s;
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* brak miejsca */ } }
function today() {
  const d = new Date();
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}
function day() {
  const k = today();
  if (!S.days[k]) S.days[k] = { a: 0, f: 0, w: 0, r: 0, lock: 0 };
  return S.days[k];
}
function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
function fmt(sec) { sec = Math.max(0, Math.ceil(sec)); return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'); }
function isCorrect(q, i) { return Array.isArray(q.c) ? q.c.includes(i) : q.c === i; }

/* ---------- wybór pytania (powtórki rozłożone w czasie) ---------- */
function pickQuestion() {
  const failed = [], fresh = [], review = [], rest = [];
  for (const q of DATA.questions) {
    const st = S.q[q.id];
    if (!st) { fresh.push(q); continue; }
    const since = S.seq - st.t;
    if (since < 3) continue;                       // nie powtarzaj od razu
    if (since >= GAPS[Math.min(st.b, GAPS.length - 1)]) (st.b <= 1 ? failed : review).push(q);
    else rest.push(q);
  }
  const r = Math.random();
  let pool;
  if (failed.length && (r < 0.6 || !fresh.length)) pool = failed;
  else if (fresh.length && (r < 0.9 || !review.length)) pool = fresh;
  else if (review.length) pool = review;
  else pool = failed.length ? failed : rest.length ? rest : DATA.questions;
  const q = pool[Math.floor(Math.random() * pool.length)];
  let order = [0, 1, 2, 3];
  // odpowiedzi-etykiety ("1.", "II.") odnoszą się do ilustracji, więc zostają w kolejności
  if (q.a && !q.a.every(a => a.length <= 4)) for (let i = 3; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
  S.cur = { id: q.id, order, wrong: [], done: false };
  save();
}

/* ---------- rundy ---------- */
function roundDue() { return !S.round && Date.now() >= S.nextRoundAt; }
function startRound(practice) {
  S.round = { left: practice ? -1 : S.cfg.roundSize, total: practice ? 0 : S.cfg.roundSize };
  if (!S.cur || S.cur.done) pickQuestion();
  save();
}
function finishRound() {
  day().r++;
  S.round = null; S.cur = null;
  S.nextRoundAt = Date.now() + S.cfg.intervalMin * 60000;
  save();
}

/* ---------- odpowiedź ---------- */
function answer(pos) {
  const cur = S.cur, q = BYID[cur.id];
  if (cur.done || Date.now() < S.lockUntil) return;
  const idx = cur.order[pos];
  if (cur.wrong.includes(idx)) return;
  const d = day();
  if (isCorrect(q, idx)) {
    const first = cur.wrong.length === 0;
    const st = S.q[q.id] || { b: 0, n: 0, w: 0, t: 0 };
    st.n++; st.t = ++S.seq;
    st.b = first ? Math.min(st.b + 1 + (st.n === 1 ? 1 : 0), GAPS.length - 1) : 0;
    S.q[q.id] = st;
    d.a++; if (first) { d.f++; S.level = Math.max(0, S.level - 1); }
    cur.done = true; cur.right = idx;
    if (S.round && S.round.left > 0) S.round.left--;
  } else {
    cur.wrong.push(idx);
    const st = S.q[q.id] || { b: 0, n: 0, w: 0, t: 0 };
    st.w++; S.q[q.id] = st;
    d.w++;
    S.level++;
    const len = Math.min(S.cfg.maxLock, S.cfg.baseLock * Math.pow(2, S.level - 1));
    S.lockLen = len; S.lockUntil = Date.now() + len * 1000;
    d.lock += len;
  }
  save(); render();
}
function next() {
  if (S.round && S.round.left === 0) { finishRound(); render(); return; }
  pickQuestion(); render(); window.scrollTo(0, 0);
}

/* ---------- widoki ---------- */
function render() {
  clearInterval(ticker); ticker = null;
  for (const [id, v] of [['navQuiz', 'quiz'], ['navStats', 'stats'], ['navSettings', 'settings']])
    document.getElementById(id).classList.toggle('on', view === v);
  if (view === 'stats') return renderStats();
  if (view === 'settings') return renderSettings();
  if (!S.round && roundDue()) startRound(false);
  if (S.round) return renderQuestion();
  renderWait();
}

function renderWait() {
  document.getElementById('modeTag').textContent = '';
  const d = day();
  $app.innerHTML = `
    <div class="card hero">
      <h1>Runda zaliczona</h1>
      <p class="muted">Następne pytania za</p>
      <div class="big" id="cd">${fmt((S.nextRoundAt - Date.now()) / 1000)}</div>
      <p class="muted small">Dziś: ${d.r} rund, ${d.a} pytań, ${d.a ? Math.round(100 * d.f / d.a) : 0}% za pierwszym razem</p>
      <button class="btn" id="more">Ucz się dalej</button>
    </div>`;
  document.getElementById('more').onclick = () => { startRound(true); render(); };
  ticker = setInterval(() => {
    const left = (S.nextRoundAt - Date.now()) / 1000;
    const el = document.getElementById('cd');
    if (left <= 0) { beep(); render(); } else if (el) el.textContent = fmt(left);
  }, 500);
}

function renderQuestion() {
  if (!S.cur || !BYID[S.cur.id]) pickQuestion();
  const cur = S.cur, q = BYID[cur.id], sheet = DATA.sheets[q.s];
  const practice = S.round.left < 0;
  document.getElementById('modeTag').textContent = practice ? 'nauka' : 'runda';
  const nr = parseInt(q.id.slice(-2), 10);
  const prog = practice ? 'Nauka dodatkowa'
    : `Pytanie ${Math.min(S.round.total, S.round.total - S.round.left + (cur.done ? 0 : 1))} z ${S.round.total}`;
  const locked = Date.now() < S.lockUntil;
  let h = `<div class="meta"><span>${prog}</span><span>${esc(sheet.label)}, zad. ${nr}</span></div><div class="card">`;
  if (q.q) h += `<p class="qtext">${esc(q.q)}</p>`;
  if (q.img) {
    const wide = q.w > 700 || !q.a;
    h += `<img class="fig${wide ? ' full' : ''}" src="img/${q.img}" width="${Math.round(q.w / 1.4)}" height="${Math.round(q.h / 1.4)}" alt="Ilustracja do pytania" id="fig">`;
    if (wide) h += `<div class="zoomhint">Dotknij ilustracji, aby powiększyć</div>`;
  }
  if (q.q2) h += `<p class="qtext">${esc(q.q2)}</p>`;
  h += `<div class="answers${q.a ? '' : ' letters'}">`;
  for (let pos = 0; pos < 4; pos++) {
    const idx = cur.order[pos];
    let cls = 'ans', dis = false;
    if (cur.wrong.includes(idx)) { cls += ' wrong'; dis = true; }
    else if (cur.done) { cls += isCorrect(q, idx) && idx === cur.right ? ' correct' : ' dim'; dis = true; }
    else if (locked) { cls += ' locked'; dis = true; }
    const let_ = q.a ? LETTERS[pos] : LETTERS[idx];
    h += `<button class="${cls}" data-pos="${pos}" ${dis ? 'disabled' : ''}><span class="let">${let_}</span>${q.a ? `<span class="txt">${esc(q.a[idx])}</span>` : ''}</button>`;
  }
  h += `</div>`;
  if (cur.done) {
    const tries = cur.wrong.length;
    h += `<div class="okbox"><b>Dobrze!</b> ${tries ? `Udało się za ${tries + 1}. razem — to pytanie wkrótce wróci.` : 'Za pierwszym razem.'}</div>`;
    if (!sheet.official_key) h += `<div class="note">Do tego arkusza CKE nie opublikowało klucza. Odpowiedź opracowana samodzielnie.</div>`;
    const last = S.round.left === 0;
    h += `<button class="btn" id="next">${last ? 'Zakończ rundę' : 'Następne pytanie'}</button>`;
  } else if (locked) {
    h += `<div class="lockbox"><b>Zła odpowiedź.</b> Przeczytaj pytanie jeszcze raz. Kolejna próba za
      <div class="count" id="lc">${Math.ceil((S.lockUntil - Date.now()) / 1000)} s</div>
      <div class="bar"><i id="lb"></i></div>
      <div class="small muted" style="margin-top:8px">Każdy kolejny błąd wydłuża blokadę. Dobra odpowiedź za pierwszym razem ją skraca.</div></div>`;
  }
  h += `</div>`;
  if (practice) h += `<button class="btn ghost" id="stop">Zakończ naukę</button>`;
  $app.innerHTML = h;

  $app.querySelectorAll('.ans').forEach(b => b.onclick = () => answer(+b.dataset.pos));
  const fig = document.getElementById('fig');
  if (fig) fig.onclick = () => openZoom(fig.src, q.w);
  const nx = document.getElementById('next'); if (nx) nx.onclick = next;
  const st = document.getElementById('stop');
  if (st) st.onclick = () => { S.round = null; if (S.cur && S.cur.done) S.cur = null; save(); render(); };
  if (locked && !cur.done) {
    ticker = setInterval(() => {
      const left = (S.lockUntil - Date.now()) / 1000;
      if (left <= 0) { render(); return; }
      const lc = document.getElementById('lc'), lb = document.getElementById('lb');
      if (lc) lc.textContent = Math.ceil(left) + ' s';
      if (lb) lb.style.transform = `scaleX(${Math.min(1, left / S.lockLen)})`;
    }, 100);
  }
}

function renderStats() {
  document.getElementById('modeTag').textContent = '';
  const total = DATA.questions.length;
  let seen = 0, mastered = 0, weak = 0;
  for (const q of DATA.questions) { const st = S.q[q.id]; if (!st || !st.n) continue; seen++; if (st.b >= 3) mastered++; if (st.b <= 1) weak++; }
  let A = 0, F = 0, W = 0;
  const keys = Object.keys(S.days).sort().reverse();
  for (const k of keys) { A += S.days[k].a; F += S.days[k].f; W += S.days[k].w; }
  const d = day();
  const pct = (f, a) => a ? Math.round(100 * f / a) + '%' : '–';
  let h = `<div class="grid">
    <div class="stat"><div class="v">${seen} / ${total}</div><div class="l">pytań przerobionych</div></div>
    <div class="stat"><div class="v">${mastered}</div><div class="l">opanowanych (2× dobrze z rzędu)</div></div>
    <div class="stat"><div class="v">${pct(F, A)}</div><div class="l">dobrze za pierwszym razem (łącznie)</div></div>
    <div class="stat"><div class="v">${pct(d.f, d.a)}</div><div class="l">dobrze za pierwszym razem (dziś)</div></div>
    <div class="stat"><div class="v">${weak}</div><div class="l">pytań do powtórki</div></div>
    <div class="stat"><div class="v">${S.level}</div><div class="l">poziom blokady (następna: ${Math.min(S.cfg.maxLock, S.cfg.baseLock * Math.pow(2, S.level))} s)</div></div>
  </div>
  <h2>Ostatnie dni</h2><div class="scroll"><table><tr><th>Dzień</th><th>Rundy</th><th>Pytania</th><th>Za 1. razem</th><th>Błędy</th><th>Blokady</th></tr>`;
  for (const k of keys.slice(0, 14)) {
    const x = S.days[k];
    h += `<tr><td>${k.slice(8)}.${k.slice(5, 7)}</td><td>${x.r}</td><td>${x.a}</td><td>${pct(x.f, x.a)}</td><td>${x.w}</td><td>${fmt(x.lock)}</td></tr>`;
  }
  if (!keys.length) h += `<tr><td colspan="6" class="muted">Brak danych</td></tr>`;
  h += `</table></div><h2>Najtrudniejsze pytania</h2>`;
  const hard = DATA.questions.filter(q => S.q[q.id] && S.q[q.id].w > 0).sort((a, b) => S.q[b.id].w - S.q[a.id].w).slice(0, 12);
  if (hard.length) {
    h += `<ul class="hard">`;
    for (const q of hard) {
      const t = q.q || 'Pytanie z ilustracją';
      h += `<li><span>${esc(t.length > 110 ? t.slice(0, 110) + '…' : t)} <span class="muted small">(${esc(DATA.sheets[q.s].label)})</span></span><span class="n">${S.q[q.id].w} bł.</span></li>`;
    }
    h += `</ul>`;
  } else h += `<p class="muted">Jeszcze żadnych błędów.</p>`;
  $app.innerHTML = h;
}

function renderSettings() {
  document.getElementById('modeTag').textContent = '';
  if (S.cfg.pin && !renderSettings.unlocked) {
    $app.innerHTML = `<div class="card"><p class="qtext">Ustawienia są chronione kodem rodzica</p>
      <label class="row"><span>Kod</span><input type="password" inputmode="numeric" id="pin" autocomplete="off"></label>
      <button class="btn" id="ok">Odblokuj</button><p class="small muted" id="msg"></p></div>`;
    document.getElementById('ok').onclick = () => {
      if (document.getElementById('pin').value === S.cfg.pin) { renderSettings.unlocked = true; render(); }
      else document.getElementById('msg').textContent = 'Nieprawidłowy kod.';
    };
    return;
  }
  const c = S.cfg;
  $app.innerHTML = `<div class="card">
    <label class="row"><span>Pytań w rundzie<small>ile dobrych odpowiedzi kończy rundę</small></span><input type="number" id="roundSize" min="1" max="20" value="${c.roundSize}"></label>
    <label class="row"><span>Przerwa między rundami<small>w minutach</small></span><input type="number" id="intervalMin" min="1" max="240" value="${c.intervalMin}"></label>
    <label class="row"><span>Pierwsza blokada<small>sekundy; każdy błąd ją podwaja</small></span><input type="number" id="baseLock" min="1" max="60" value="${c.baseLock}"></label>
    <label class="row"><span>Najdłuższa blokada<small>sekundy</small></span><input type="number" id="maxLock" min="5" max="900" value="${c.maxLock}"></label>
    <label class="row"><span>Kod rodzica<small>chroni ustawienia; puste = bez kodu</small></span><input type="text" inputmode="numeric" id="pin" autocomplete="off" value="${esc(c.pin)}"></label>
    <button class="btn" id="save">Zapisz</button>
    <p class="small muted" id="msg"></p>
  </div>
  <button class="btn ghost" id="now">Rozpocznij rundę teraz</button>
  <button class="btn danger" id="reset">Wyzeruj postępy i statystyki</button>
  <p class="small muted">Baza: ${DATA.questions.length} pytań z arkuszy CKE (T.06, TG.07 i przykładowy HGT.02). Postępy są zapisane tylko w tym telefonie.</p>`;
  const num = (id, lo, hi) => Math.max(lo, Math.min(hi, parseInt(document.getElementById(id).value, 10) || lo));
  document.getElementById('save').onclick = () => {
    c.roundSize = num('roundSize', 1, 20); c.intervalMin = num('intervalMin', 1, 240);
    c.baseLock = num('baseLock', 1, 60); c.maxLock = Math.max(c.baseLock, num('maxLock', 5, 900));
    c.pin = document.getElementById('pin').value.trim();
    save(); document.getElementById('msg').textContent = 'Zapisano.';
  };
  document.getElementById('now').onclick = () => { S.nextRoundAt = 0; S.round = null; save(); view = 'quiz'; render(); };
  document.getElementById('reset').onclick = () => {
    if (!confirm('Usunąć wszystkie postępy i statystyki? Tego nie da się cofnąć.')) return;
    const cfg = S.cfg; localStorage.removeItem(KEY); S = load(); S.cfg = cfg; save(); view = 'quiz'; render();
  };
}

/* ---------- drobiazgi ---------- */
function openZoom(src, w) {
  const img = $zoom.querySelector('img');
  img.src = src; img.style.width = Math.max(window.innerWidth, Math.round(w * 0.9)) + 'px';
  $zoom.hidden = false;
}
$zoom.onclick = () => { $zoom.hidden = true; };

let actx = null;
function beep() {
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)();
    const o = actx.createOscillator(), g = actx.createGain();
    o.frequency.value = 880; g.gain.value = 0.08; o.connect(g); g.connect(actx.destination);
    o.start(); o.stop(actx.currentTime + 0.25);
  } catch (e) { /* bez dźwięku */ }
  if (navigator.vibrate) navigator.vibrate(200);
}

document.getElementById('navQuiz').onclick = () => { view = 'quiz'; render(); };
document.getElementById('navStats').onclick = () => { view = 'stats'; render(); };
document.getElementById('navSettings').onclick = () => { view = 'settings'; renderSettings.unlocked = false; render(); };
document.addEventListener('visibilitychange', () => { if (!document.hidden && DATA && view === 'quiz') render(); });

async function precacheImages() {
  if (!('caches' in window) || !navigator.onLine) return;
  try {
    const c = await caches.open('hgt-img-v1');
    const have = new Set((await c.keys()).map(r => new URL(r.url).pathname.split('/').pop()));
    const todo = DATA.questions.filter(q => q.img && !have.has(q.img)).map(q => 'img/' + q.img);
    for (let i = 0; i < todo.length; i += 12) await c.addAll(todo.slice(i, i + 12)).catch(() => {});
  } catch (e) { /* offline albo brak miejsca */ }
}

(async function init() {
  try {
    const r = await fetch('questions.json');
    DATA = await r.json();
  } catch (e) {
    $app.innerHTML = '<p class="center">Nie udało się wczytać pytań. Sprawdź połączenie i odśwież stronę.</p>';
    return;
  }
  for (const q of DATA.questions) BYID[q.id] = q;
  if (new URLSearchParams(location.search).has('runda')) { S.nextRoundAt = 0; }
  render();
  if ('serviceWorker' in navigator && location.protocol === 'https:') {
    navigator.serviceWorker.register('sw.js').then(precacheImages).catch(() => {});
  }
})();
