(() => {
const D = JSON.parse(document.getElementById('data').textContent);
const N = D.nodes, E = D.edges, S = D.stats;
const NS = 'http://www.w3.org/2000/svg';
const svg = document.getElementById('graph'), stage = document.getElementById('stage');
const gE = document.getElementById('edges'), gN = document.getElementById('nodes'), gL = document.getElementById('labels');
const panel = document.getElementById('panelBody');
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const isAi = e => e.kind === 'inferred' || e.kind === 'ambiguous';
const isMention = e => e.kind === 'mention';
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

document.title = D.title;
document.getElementById('title').textContent = D.title;
let statText = `${plural(S.notes, 'note')} · ${plural(S.links, 'link')}`;
if (S.ai_links) statText += ` · ${S.ai_links} AI-found`;
if (S.mentions) statText += ` · ${plural(S.mentions, 'unlinked mention')}`;
if (S.files) statText += ` · ${plural(S.files, 'linked file')}`;
if (S.unresolved_links) statText += ` · ${S.unresolved_links} unresolved`;
document.getElementById('stats').textContent = statText;

const MODES = ['folder', 'cluster', 'type'].filter(m => D.legend[m]);
const MODE_INDEX = {folder: 0, cluster: 1, type: 2};
let colorMode = 0, selected = -1, hlFirst = -1, panelTab = 'note', minConf = 0.5;
let hlSet = new Set(), matchSet = new Set();
const hiddenGroups = [new Set(), new Set(), new Set()];
const kindOn = {note: true, file: true, missing: true, tag: true, heading: true, ai: true, mention: true, alone: true};
let path = null;      // {from, to, nodes: [...], edges: Set} while a path is shown
let pathFrom = -1;    // set by "Path from here"; the next note picked ends the path
let changesSeen = false;
const out = N.map(() => []), inc = N.map(() => []);
E.forEach((e, k) => { out[e.source].push(k); inc[e.target].push(k); });
const alone = N.map((n, i) => n.kind === 'note' && !out[i].length && !inc[i].length);   // notes with no links at all
const aloneCount = alone.filter(Boolean).length;

// Wikilinks in the reader find notes by title, file name or path.
const byName = new Map();
N.forEach((n, i) => {
  if (n.kind !== 'note' && n.kind !== 'file') return;
  const stem = n.path.split('/').pop().replace(/\.(md|markdown|mdx|qmd)$/i, '');
  [n.label, stem, n.path, n.path.replace(/\.(md|markdown|mdx|qmd)$/i, '')].forEach(k => { const key = k.toLowerCase(); if (!byName.has(key)) byName.set(key, i); });
});

// ---- draw
const nodeEl = [], labelEl = [], edgeEl = [];
E.forEach(e => {
  const line = document.createElementNS(NS, 'line');
  line.setAttribute('class', 'edge' + (isAi(e) ? ' ai' : isMention(e) ? ' mention' : e.kind === 'tag' || e.kind === 'heading' || N[e.target].kind === 'missing' ? ' soft' : ''));
  if (isMention(e)) line.appendChild(Object.assign(document.createElementNS(NS, 'title'), {textContent: `${N[e.source].label} names ${N[e.target].label} without a link`}));
  if (isAi(e)) { line.style.strokeOpacity = (0.35 + 0.65 * e.confidence).toFixed(2); line.appendChild(Object.assign(document.createElementNS(NS, 'title'), {textContent: `AI: ${e.relationship} (${e.confidence.toFixed(2)})`})); }
  gE.appendChild(line); edgeEl.push(line);
});
N.forEach((n, i) => {
  const el = document.createElementNS(NS, n.kind === 'file' || n.kind === 'tag' ? 'rect' : 'circle');
  if (el.tagName === 'rect') el.setAttribute('rx', 1.5);
  el.setAttribute('class', 'node ' + n.kind);
  el.dataset.i = i;
  const tip = document.createElementNS(NS, 'title');
  tip.textContent = n.label + (n.path ? ' — ' + n.path : '');
  el.appendChild(tip);
  gN.appendChild(el); nodeEl.push(el);
  const text = document.createElementNS(NS, 'text');
  text.setAttribute('class', 'label'); text.setAttribute('dx', '0.45em'); text.setAttribute('dy', '0.35em');
  text.textContent = n.label.length > 48 ? n.label.slice(0, 46) + '…' : n.label;
  gL.appendChild(text); labelEl.push(text);
});
function place(i) {
  const n = N[i], el = nodeEl[i];
  if (el.tagName === 'rect') { el.setAttribute('x', n.x - n.r); el.setAttribute('y', n.y - n.r); el.setAttribute('width', 2 * n.r); el.setAttribute('height', 2 * n.r); }
  else { el.setAttribute('cx', n.x); el.setAttribute('cy', n.y); el.setAttribute('r', n.r); }
  labelEl[i].setAttribute('x', n.x + n.r); labelEl[i].setAttribute('y', n.y);
}
function placeEdge(k) {
  const e = E[k], a = N[e.source], b = N[e.target], line = edgeEl[k];
  line.setAttribute('x1', a.x); line.setAttribute('y1', a.y); line.setAttribute('x2', b.x); line.setAttribute('y2', b.y);
}
N.forEach((_, i) => place(i));
E.forEach((_, k) => placeEdge(k));
// A written link between two notes of the same group takes the group's colour; links across groups stay grey,
// so you can see which folders (or clusters) link among themselves and where they reach across.
const tintable = e => !isAi(e) && !isMention(e) && e.kind !== 'tag' && e.kind !== 'heading'
  && N[e.source].kind !== 'missing' && N[e.target].kind !== 'missing';
function paint() {
  N.forEach((n, i) => { if (n.kind === 'missing') nodeEl[i].style.stroke = n.color[colorMode]; else nodeEl[i].setAttribute('fill', n.color[colorMode]); });
  E.forEach((e, k) => {
    const same = tintable(e) && N[e.source].group[colorMode] === N[e.target].group[colorMode];
    edgeEl[k].classList.toggle('tinted', same);
    if (same) edgeEl[k].style.setProperty('--c', N[e.source].color[colorMode]); else edgeEl[k].style.removeProperty('--c');
  });
}
paint();

// ---- visibility
const visible = i => kindOn[N[i].kind] && (kindOn.alone || !alone[i]) && !hiddenGroups[colorMode].has(N[i].group[colorMode]);
const edgeOn = e => visible(e.source) && visible(e.target) && (!isAi(e) || (kindOn.ai && e.confidence >= minConf))
  && (!isMention(e) || kindOn.mention);
function applyVisibility() {
  N.forEach((_, i) => { const v = visible(i); nodeEl[i].classList.toggle('hidden', !v); labelEl[i].classList.toggle('hidden', !v); });
  E.forEach((e, k) => edgeEl[k].classList.toggle('hidden', !edgeOn(e)));
  updateLabels();
}

// ---- view box, pan and zoom
// Fit frames the notes that are shown, so hiding the unconnected ring zooms in on the rest.
function shownBounds() {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  N.forEach((n, i) => { if (!visible(i)) return; x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y); });
  return x0 === Infinity ? {x0: 0, y0: 0, x1: 100, y1: 100} : {x0: x0 - 40, y0: y0 - 40, x1: x1 + 160, y1: y1 + 40};
}
// `want` is the area asked for (fit, zoom, pan); `view` is that area padded out to the stage's shape.
// Resizing re-pads `want`, so the graph never drifts further out with each resize.
let view = {x: 0, y: 0, w: 100, h: 100}, want = {...view}, fitW = 1;
const pxPerUnit = () => { const r = svg.getBoundingClientRect(); return Math.min(r.width / view.w, r.height / view.h) || 1; };
function setView(v) {
  want = {...v};
  const r = svg.getBoundingClientRect(), aspect = (r.width || 1) / (r.height || 1);
  if (v.w / v.h > aspect) { const h = v.w / aspect; v.y -= (h - v.h) / 2; v.h = h; }
  else { const w = v.h * aspect; v.x -= (w - v.w) / 2; v.w = w; }
  view = v;
  svg.setAttribute('viewBox', `${v.x} ${v.y} ${v.w} ${v.h}`);
  updateLabels();
}
function fit() { const b = shownBounds(); setView({x: b.x0, y: b.y0, w: b.x1 - b.x0, h: b.y1 - b.y0}); fitW = view.w; }
function zoomAt(f, cx, cy) {
  const w = Math.min(Math.max(view.w / f, 20), fitW * 4), k = w / view.w;
  setView({x: cx - (cx - view.x) * k, y: cy - (cy - view.y) * k, w, h: view.h * k});
}

// Labels go from the most linked note down; one that would overlap a label already
// shown is skipped. While a note is highlighted or a search runs, only those compete.
const ORDER = N.map((_, i) => i).sort((a, b) => N[b].degree - N[a].degree || N[a].label_zoom - N[b].label_zoom);
// The ten most linked notes get a bigger, darker label, so the graph has landmarks.
const hub = new Set(ORDER.filter(i => N[i].kind === 'note' && N[i].degree > 1).slice(0, 10));
hub.forEach(i => labelEl[i].classList.add('hub'));
let labelRaf = 0;
function updateLabels() {
  cancelAnimationFrame(labelRaf);
  labelRaf = requestAnimationFrame(() => {
    const ppu = pxPerUnit(), r = svg.getBoundingClientRect(), z = fitW / view.w;
    svg.style.setProperty('--inv', 1 / ppu);
    const cell = 60, grid = new Map(), boxes = [];
    const cells = (b, fn) => { for (let gx = Math.floor(b[0] / cell); gx <= Math.floor(b[2] / cell); gx++)
      for (let gy = Math.floor(b[1] / cell); gy <= Math.floor(b[3] / cell); gy++) if (fn(gx + ',' + gy)) return true; return false; };
    const hits = b => cells(b, key => (grid.get(key) || []).some(j => { const o = boxes[j]; return b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]; }));
    const add = b => { const j = boxes.push(b) - 1; cells(b, key => { if (!grid.has(key)) grid.set(key, []); grid.get(key).push(j); }); };
    const only = hlSet.size ? hlSet : matchSet.size ? matchSet : null;
    const order = only ? [...only].sort((a, b) => (b === hlFirst) - (a === hlFirst) || N[b].degree - N[a].degree) : ORDER;
    if (only) N.forEach((_, i) => { if (!only.has(i)) labelEl[i].classList.remove('on'); });
    for (const i of order) {
      const n = N[i];
      let on = (only || n.label_zoom <= z) && visible(i);
      if (on) {
        const sx = (n.x + n.r - view.x) * ppu, sy = (n.y - view.y) * ppu;
        const big = hub.has(i) ? 1.15 : 1, b = [sx, sy - 8 * big, sx + Math.min(n.label.length, 47) * 6.6 * big + 8, sy + 8 * big];
        if (b[0] < 0 || b[2] > r.width || b[1] < 0 || b[3] > r.height || hits(b)) on = false; else add(b);  // only labels that fit
      }
      labelEl[i].classList.toggle('on', on);
    }
  });
}

// ---- motion: nodes settle like springs, and pulling one moves its neighbours.
// Positions start from the Python layout; each node is held loosely to its home spot.
const linked = N.map((_, i) => out[i].length + inc[i].length > 0);
// Springs count per note, so a note with 100 links is not yanked 100 times harder than a leaf
// (that overshoots and flings it off screen). Each spring is split between its ends by these counts.
const springs = new Float64Array(N.length);
E.forEach(e => { if (!isMention(e)) { springs[e.source]++; springs[e.target]++; } });
const MAX_STEP = 40;  // no note moves further than this in one frame
const home = N.map(n => ({x: n.x, y: n.y}));
const vx = new Float64Array(N.length), vy = new Float64Array(N.length);
let motionOn = !reduceMotion && N.length <= 2500, alpha = 0, simRaf = 0, pinned = -1;
function heat(a) { if (!motionOn) return; alpha = Math.max(alpha, a); if (!simRaf) simRaf = requestAnimationFrame(tick); }
function tick() {
  simRaf = 0;
  const cut = 220, cell = cut, grid = new Map();
  N.forEach((n, i) => { if (!linked[i] || !visible(i)) return; const key = Math.floor(n.x / cell) + ',' + Math.floor(n.y / cell); (grid.get(key) || grid.set(key, []).get(key)).push(i); });
  for (const [key, list] of grid) {                                   // repulsion between nearby nodes
    const [gx, gy] = key.split(',').map(Number);
    for (let ox = -1; ox <= 1; ox++) for (let oy = -1; oy <= 1; oy++) {
      const other = grid.get((gx + ox) + ',' + (gy + oy)); if (!other) continue;
      for (const i of list) for (const j of other) {
        if (j <= i) continue;
        let dx = N[j].x - N[i].x, dy = N[j].y - N[i].y, d2 = dx * dx + dy * dy;
        if (d2 > cut * cut) continue;
        if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1; }
        const f = 900 * alpha / d2;
        vx[i] -= dx * f; vy[i] -= dy * f; vx[j] += dx * f; vy[j] += dy * f;
      }
    }
  }
  E.forEach(e => {                                                     // springs along visible links
    if (!edgeOn(e) || isMention(e)) return;
    const a = N[e.source], b = N[e.target];
    const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
    const ns = springs[e.source], nt = springs[e.target];
    const f = (d - 64) / d * alpha * (isAi(e) ? 0.3 : 0.7) / Math.min(ns, nt);
    const toTarget = ns / (ns + nt);                                   // the less linked end does most of the moving
    vx[e.source] += dx * f * (1 - toTarget); vy[e.source] += dy * f * (1 - toTarget);
    vx[e.target] -= dx * f * toTarget; vy[e.target] -= dy * f * toTarget;
  });
  let moved = 0;
  N.forEach((n, i) => {
    if (!linked[i] || i === pinned) { vx[i] = vy[i] = 0; return; }
    vx[i] += (home[i].x - n.x) * 0.006 * alpha; vy[i] += (home[i].y - n.y) * 0.006 * alpha;
    vx[i] *= 0.6; vy[i] *= 0.6;
    const speed = Math.hypot(vx[i], vy[i]);
    if (!(speed < MAX_STEP)) { const k = speed > 0 ? MAX_STEP / speed : 0; vx[i] *= k; vy[i] *= k; }  // also clears NaN
    if (Math.abs(vx[i]) + Math.abs(vy[i]) < 0.01) return;
    n.x += vx[i]; n.y += vy[i]; place(i); moved++;
  });
  if (moved) { E.forEach((_, k) => placeEdge(k)); updateLabels(); }
  alpha *= 0.97;
  if (alpha > 0.01 && motionOn) simRaf = requestAnimationFrame(tick); else alpha = 0;
}

const toWorld = ev => { const r = svg.getBoundingClientRect();
  return {x: view.x + (ev.clientX - r.left) / r.width * view.w, y: view.y + (ev.clientY - r.top) / r.height * view.h}; };
svg.addEventListener('wheel', ev => { ev.preventDefault(); const p = toWorld(ev); zoomAt(Math.exp(-ev.deltaY * 0.0015), p.x, p.y); }, {passive: false});
document.getElementById('zoomIn').onclick = () => zoomAt(1.4, view.x + view.w / 2, view.y + view.h / 2);
document.getElementById('zoomOut').onclick = () => zoomAt(1 / 1.4, view.x + view.w / 2, view.y + view.h / 2);
document.getElementById('fit').onclick = fit;

let drag = null;
const pointers = new Map();
svg.addEventListener('pointerdown', ev => {
  pointers.set(ev.pointerId, {x: ev.clientX, y: ev.clientY});
  svg.setPointerCapture(ev.pointerId);
  const i = ev.target.dataset && ev.target.dataset.i !== undefined ? +ev.target.dataset.i : -1;
  drag = {i, sx: ev.clientX, sy: ev.clientY, vx: view.x, vy: view.y, moved: false};
  if (i < 0) stage.classList.add('panning');
});
svg.addEventListener('pointermove', ev => {
  if (pointers.size === 2 && pointers.has(ev.pointerId)) {          // pinch zoom
    const [a, b] = [...pointers.values()], before = Math.hypot(a.x - b.x, a.y - b.y);
    pointers.set(ev.pointerId, {x: ev.clientX, y: ev.clientY});
    const [c, d] = [...pointers.values()], after = Math.hypot(c.x - d.x, c.y - d.y);
    const mid = toWorld({clientX: (c.x + d.x) / 2, clientY: (c.y + d.y) / 2});
    if (before > 0) zoomAt(after / before, mid.x, mid.y);
    drag = null;
    return;
  }
  if (!drag) return;
  if (Math.hypot(ev.clientX - drag.sx, ev.clientY - drag.sy) > 3) drag.moved = true;
  if (!drag.moved) return;
  if (drag.i >= 0) {                                                  // move a node; its neighbours follow
    const p = toWorld(ev), n = N[drag.i];
    n.x = p.x; n.y = p.y; home[drag.i] = {x: p.x, y: p.y}; pinned = drag.i;
    place(drag.i);
    out[drag.i].concat(inc[drag.i]).forEach(placeEdge);
    heat(0.3);
  } else {                                                            // pan
    const r = svg.getBoundingClientRect();
    setView({x: drag.vx - (ev.clientX - drag.sx) / r.width * view.w, y: drag.vy - (ev.clientY - drag.sy) / r.height * view.h, w: view.w, h: view.h});
  }
});
svg.addEventListener('pointerup', ev => {
  pointers.delete(ev.pointerId); stage.classList.remove('panning');
  if (drag && !drag.moved) select(drag.i);
  pinned = -1;
  drag = null;
});
svg.addEventListener('pointercancel', ev => { pointers.delete(ev.pointerId); drag = null; pinned = -1; stage.classList.remove('panning'); });

// ---- highlight and selection
function highlight(i) {
  svg.querySelectorAll('.hl').forEach(el => el.classList.remove('hl'));
  hlSet = new Set(); hlFirst = i;
  const mark = j => { nodeEl[j].classList.add('hl'); labelEl[j].classList.add('hl'); hlSet.add(j); };
  // A lit link takes the colour of the note it leads to, so a selection shows which groups its links reach.
  const light = (k, from) => { const e = E[k], to = e.source === from ? e.target : e.source;
    edgeEl[k].classList.add('hl'); edgeEl[k].style.setProperty('--hc', N[to].color[colorMode]); };
  if (path && path.nodes.length && (i < 0 || path.nodes.includes(i))) {   // a shown path stays lit
    path.nodes.forEach(mark);
    path.steps.forEach((k, s) => light(k, path.nodes[s]));
    hlFirst = path.from;
    svg.classList.add('focus');
    updateLabels();
    return;
  }
  if (i >= 0) {
    mark(i);
    out[i].concat(inc[i]).forEach(k => { if (!edgeOn(E[k])) return; light(k, i); mark(E[k].source); mark(E[k].target); });
  }
  svg.classList.toggle('focus', i >= 0);
  updateLabels();
}

// ---- path between two notes: the shortest chain of written (and shown AI) links, either direction
function findPath(a, b) {
  const prev = new Map([[a, null]]), queue = [a];
  while (queue.length) {
    const i = queue.shift();
    if (i === b) break;
    for (const k of out[i].concat(inc[i])) {
      const e = E[k];
      if (!edgeOn(e) || isMention(e) || e.kind === 'tag' || e.kind === 'heading') continue;
      const j = e.source === i ? e.target : e.source;
      if (!prev.has(j)) { prev.set(j, k); queue.push(j); }
    }
  }
  const result = {from: a, to: b, nodes: [], edges: new Set(), steps: []};
  if (!prev.has(b)) return result;
  for (let i = b; i !== a;) { const k = prev.get(i); result.nodes.unshift(i); result.edges.add(k); result.steps.unshift(k); i = E[k].source === i ? E[k].target : E[k].source; }
  result.nodes.unshift(a);
  return result;
}
function clearPath() { path = null; pathFrom = -1; }
gN.addEventListener('pointerover', ev => { if (ev.target.dataset.i !== undefined && !drag) highlight(+ev.target.dataset.i); });
gN.addEventListener('pointerout', () => highlight(selected));

function center(i) {
  const n = N[i], w = Math.min(view.w, Math.max(fitW / 2.2, 900)), h = view.h * w / view.w;  // never closer than ~900 units
  setView({x: n.x - w / 2, y: n.y - h / 2, w, h});
}
function select(i, recenter) {
  if (pathFrom >= 0 && i >= 0 && i !== pathFrom) { path = findPath(pathFrom, i); pathFrom = -1; recenter = false; }
  else if (i < 0 || (path && !path.nodes.includes(i))) clearPath();
  if (selected >= 0) nodeEl[selected].classList.remove('sel');
  selected = i;
  if (i >= 0) { nodeEl[i].classList.add('sel'); if (recenter) center(i); }
  highlight(i);
  renderPanel();
  panel.parentElement.scrollTop = 0;
}

// ---- Markdown reader (everything is escaped first; only http(s)/mailto links become anchors)
function inline(text) {
  let s = esc(text);
  const codes = [];
  s = s.replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(`<code>${c}</code>`) - 1}\u0000`);
  s = s.replace(/!\[\[([^\]]+)\]\]/g, (_, t) => `<span class="img">[${t}]</span>`);
  s = s.replace(/!\[([^\]]*)\]\(([^)]*)\)/g, (_, alt) => `<span class="img">[image${alt ? ': ' + alt : ''}]</span>`);
  s = s.replace(/\[\[([^\]|#^]*)(?:[#^][^\]|]*)?(?:\|([^\]]*))?\]\]/g, (_, target, alias) => {
    const name = target.replace(/&amp;/g, '&').replace(/&#39;/g, "'").replace(/&quot;/g, '"').trim();
    const j = byName.get(name.toLowerCase());
    return `<button type="button" class="wl${j === undefined ? ' gone' : ''}"${j === undefined ? ' title="No note with this name"' : ` data-go="${j}" style="--c:${N[j].color[colorMode]}"`}>${alias || target}</button>`;
  });
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)/g, (m, label, href) => {
    const raw = href.replace(/&amp;/g, '&');
    if (/^(https?:|mailto:)/i.test(raw)) return `<a href="${href}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    if (raw.startsWith('#')) return label;
    const parts = (N[selected] ? N[selected].path.split('/').slice(0, -1) : []);
    decodeURIComponent(raw.split('#')[0]).split('/').forEach(p => { if (p === '..') parts.pop(); else if (p && p !== '.') parts.push(p); });
    const j = byName.get(parts.join('/').toLowerCase()) ?? byName.get(parts.join('/').replace(/\.(md|markdown|mdx|qmd)$/i, '').toLowerCase());
    return j === undefined ? label : `<button type="button" class="wl" data-go="${j}" style="--c:${N[j].color[colorMode]}">${label}</button>`;
  });
  s = s.replace(/\*\*(.+?)\*\*|__(.+?)__/g, (_, a, b) => `<strong>${a || b}</strong>`);
  s = s.replace(/(^|[^\w*])\*(?!\s)(.+?)\*(?!\w)/g, '$1<em>$2</em>').replace(/(^|\W)_(?!\s)(.+?)_(?!\w)/g, '$1<em>$2</em>');
  s = s.replace(/~~(.+?)~~/g, '<del>$1</del>').replace(/==(.+?)==/g, '<mark>$1</mark>');
  return s.replace(/\u0000(\d+)\u0000/g, (_, n) => codes[+n]);
}
function markdown(src) {
  const lines = src.replace(/\r\n?/g, '\n').split('\n'), html = [];
  let para = [], list = null, quote = [];
  const flushPara = () => { if (para.length) html.push(`<p>${inline(para.join(' '))}</p>`); para = []; };
  const flushList = () => { if (list) html.push(`<${list.tag}>${list.items.map(t => `<li>${inline(t)}</li>`).join('')}</${list.tag}>`); list = null; };
  const flushQuote = () => { if (quote.length) html.push(`<blockquote>${markdown(quote.join('\n'))}</blockquote>`); quote = []; };
  const flush = () => { flushPara(); flushList(); flushQuote(); };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const fence = line.match(/^\s{0,3}(```|~~~)/);
    if (fence) {
      flush();
      const body = [];
      while (++i < lines.length && !lines[i].trimStart().startsWith(fence[1])) body.push(lines[i]);
      html.push(`<pre><code>${esc(body.join('\n'))}</code></pre>`);
      continue;
    }
    if (/^\s*>/.test(line)) { flushPara(); flushList(); quote.push(line.replace(/^\s*>\s?/, '')); continue; }
    flushQuote();
    const h = line.match(/^(#{1,6})\s+(.*?)\s*#*\s*$/);
    if (h) { flush(); html.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue; }
    if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); html.push('<hr>'); continue; }
    if (/^\s*\|/.test(line) && i + 1 < lines.length && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1])) {
      flush();
      const cells = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim()));
      const head = cells(line); i++;
      const rows = [];
      while (i + 1 < lines.length && /^\s*\|/.test(lines[i + 1])) rows.push(cells(lines[++i]));
      html.push(`<table><thead><tr>${head.map(c => `<th>${c}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`);
      continue;
    }
    const item = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
    if (item) {
      flushPara();
      const tag = /\d/.test(item[1]) ? 'ol' : 'ul';
      if (!list || list.tag !== tag) { flushList(); list = {tag, items: []}; }
      list.items.push(item[2].replace(/^\[( |x|X)\]\s+/, (_, c) => c === ' ' ? '☐ ' : '☑ '));
      continue;
    }
    if (!line.trim()) { flush(); continue; }
    if (list && /^\s{2,}\S/.test(line)) { list.items[list.items.length - 1] += ' ' + line.trim(); continue; }
    flushList();
    para.push(line.trim());
  }
  flush();
  return html.join('');
}

// ---- side panel
const dot = n => `<span class="dot${n.kind === 'missing' ? ' hollow' : ''}" style="background:${n.color[colorMode]}"></span>`;
function rows(items) {
  if (!items.length) return '<p class="empty">None</p>';
  const seen = new Map();
  items.forEach(it => { if (!seen.has(it.j) || (it.e && !isAi(it.e))) seen.set(it.j, it); });
  return '<ul class="rows">' + [...seen.values()].sort((a, b) => N[a.j].label.localeCompare(N[b.j].label)).map(({j, e}) => {
    const n = N[j];
    const note = e && isAi(e) ? `<span class="count">${e.confidence.toFixed(2)}</span>` : n.kind === 'missing' ? '<span class="count">no note</span>' : n.kind === 'file' ? '<span class="count">file</span>' : '';
    const why = e && isAi(e) && e.relationship ? `<span class="why">${esc(e.relationship)}</span>` : '';
    return `<li><button type="button" data-go="${j}">${dot(n)}<span>${esc(n.label)}${why}</span>${note}</button></li>`;
  }).join('') + '</ul>';
}
function legend() {
  const items = D.legend[MODES[colorMode]];
  return '<ul class="rows">' + items.map(it => `<li><button type="button" data-group="${esc(it.name)}" aria-pressed="${!hiddenGroups[colorMode].has(it.name)}">`
    + `<span class="dot${it.name === 'Unresolved' ? ' hollow' : ''}" style="background:${it.color}"></span><span>${esc(it.name)}</span><span class="count">${it.count}</span></button></li>`).join('') + '</ul>';
}
function mentionRows(keys, outgoing) {
  if (!keys.length) return '';
  return '<ul class="rows">' + keys.map(k => {
    const e = E[k], other = outgoing ? e.target : e.source, linkTo = N[e.target].label;
    const ctx = esc(e.relationship).replace(new RegExp(esc(N[e.target].label).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), m => `<strong>${m}</strong>`);
    return `<li class="mention-row"><button type="button" data-go="${other}">${dot(N[other])}<span>${esc(N[other].label)}<span class="why">${ctx}</span></span></button>`
      + `<button type="button" class="btn small" data-copy="[[${esc(linkTo)}]]" title="Copy [[${esc(linkTo)}]] to paste into ${esc(N[e.source].label)}">Copy link</button></li>`;
  }).join('') + '</ul>';
}
function changesHTML() {
  const c = D.changes;
  if (!c || changesSeen || !(c.new_nodes.length || c.new_edges.length || c.removed.length)) return '';
  const links = c.new_edges.filter(k => !isMention(E[k])).length;
  let h = `<h3>Since ${esc(c.since)} · ${plural(c.new_nodes.length, 'new note')}, ${plural(links, 'new link')}</h3>`;
  if (c.new_nodes.length) h += '<ul class="rows">' + c.new_nodes.map(i => `<li><button type="button" data-go="${i}">${dot(N[i])}<span>${esc(N[i].label)}</span><span class="count new-label">new</span></button></li>`).join('') + '</ul>';
  if (c.removed.length) h += `<p>Removed: ${c.removed.map(esc).join(', ')}</p>`;
  return h + '<p><button type="button" class="btn" data-seen>Clear the green marks</button></p>';
}
function pathHTML() {
  const a = N[path.from].label, b = N[path.to].label;
  let h = `<h2>${esc(a)} → ${esc(b)}</h2>`;
  if (!path.nodes.length) return h + '<p>No chain of links joins these two notes.</p><p><button type="button" class="btn" data-clearpath>Clear path</button></p>';
  h += `<p>${plural(path.steps.length, 'step')} along links${S.ai_links && kindOn.ai ? ' (AI-found links count too)' : ''}.</p><ul class="rows">`;
  path.nodes.forEach((j, s) => {
    h += `<li><button type="button" data-go="${j}">${dot(N[j])}<span>${s + 1}. ${esc(N[j].label)}`;
    const k = path.steps[s];
    if (k !== undefined) { const e = E[k], how = isAi(e) ? `AI: ${e.relationship}` : e.source === j ? `links to ${N[e.target].label}` : `linked from ${N[e.source].label}`; h += `<span class="why">${esc(how)}</span>`; }
    h += '</span></button></li>';
  });
  return h + '</ul><p><button type="button" class="btn" data-clearpath>Clear path</button></p>';
}
function overview() {
  const top = N.map((n, i) => i).filter(i => N[i].kind === 'note' && N[i].degree > 0).sort((a, b) => N[b].degree - N[a].degree).slice(0, 6);
  let h = `<h2>${esc(D.title)}</h2><p>Click a note to read it and see its links. Drag a note to pull its neighbours; scroll or pinch to zoom.</p>`;
  h += changesHTML();
  if (S.ai_links) h += `<p>Dashed orange lines are links the AI found; the slider hides the ones it was less sure about.</p>`;
  if (S.mentions) h += `<p>Dotted grey lines join notes where one names the other without linking it.</p>`;
  if (aloneCount) h += `<p>${plural(aloneCount, 'note')} ${aloneCount === 1 ? 'has' : 'have'} no links yet; “Unconnected” hides or shows them.</p>`;
  if (top.length) h += '<h3>Most linked</h3><ul class="rows">' + top.map(i => `<li><button type="button" data-go="${i}">${dot(N[i])}<span>${esc(N[i].label)}</span><span class="count">${N[i].degree}</span></button></li>`).join('') + '</ul>';
  return h + `<h3>${{folder: 'Folders', cluster: 'Clusters', type: 'Page types'}[MODES[colorMode]]} · click to hide or show</h3>` + legend();
}
function renderPanel() {
  if (path) { panel.innerHTML = pathHTML(); return; }
  if (selected < 0) { panel.innerHTML = overview(); return; }
  const n = N[selected];
  const to = out[selected].filter(k => edgeOn(E[k]) && !isMention(E[k]) && !['tag', 'heading'].includes(N[E[k].target].kind)).map(k => ({j: E[k].target, e: E[k]}));
  const from = inc[selected].filter(k => edgeOn(E[k]) && !isMention(E[k])).map(k => ({j: E[k].source, e: E[k]}));
  const names = out[selected].filter(k => isMention(E[k]) && edgeOn(E[k]));
  const namedBy = inc[selected].filter(k => isMention(E[k]) && edgeOn(E[k]));
  const headings = out[selected].filter(k => N[E[k].target].kind === 'heading').map(k => ({j: E[k].target}));
  let h = `<h2>${esc(n.label)}</h2>`;
  if (n.path) h += `<div class="path">${esc(n.path)}${n.href ? ` · <a href="${esc(n.href)}" target="_blank" rel="noopener">Open file</a>` : ''}</div>`;
  const props = [];
  if (n.kind === 'note' || n.kind === 'file') props.push(['Folder', `${dot(n)}<span>${esc(n.folder)}</span>`]);
  if (n.type) props.push(['Type', esc(n.type)]);
  if (n.kind === 'note') {
    props.push(['Words', n.words.toLocaleString()]);
    if (n.tags.length) props.push(['Tags', esc(n.tags.map(t => '#' + t).join(', '))]);
  }
  if (n.kind === 'missing') props.push(['Status', 'No note with this name yet']);
  if (props.length) h += '<dl class="props">' + props.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('') + '</dl>';

  const linkCount = new Set(to.map(x => x.j).concat(from.map(x => x.j))).size;
  const hasBody = !!(n.body && n.body.trim());
  const tab = hasBody ? panelTab : 'links';
  if (hasBody) h += `<div class="tabs panel-tabs" role="tablist"><button type="button" role="tab" data-tab="note" aria-selected="${tab === 'note'}">Note</button><button type="button" role="tab" data-tab="links" aria-selected="${tab === 'links'}">Links · ${linkCount}</button></div>`;
  if (tab === 'note') h += `<div class="md">${markdown(n.body)}</div>`;
  else {
    if (!hasBody && n.excerpt) h += `<p>${esc(n.excerpt)}</p>`;
    if (!['missing', 'tag', 'heading'].includes(n.kind)) h += `<h3>Links to · ${new Set(to.map(x => x.j)).size}</h3>` + rows(to);
    h += `<h3>${n.kind === 'tag' ? 'Notes with this tag' : 'Linked from'} · ${new Set(from.map(x => x.j)).size}</h3>` + rows(from);
    if (headings.length) h += `<h3>Headings · ${headings.length}</h3>` + rows(headings);
    if (names.length) h += `<h3>Names without linking · ${names.length}</h3>` + mentionRows(names, true);
    if (namedBy.length) h += `<h3>Named in, but not linked · ${namedBy.length}</h3>` + mentionRows(namedBy, false);
  }
  if (pathFrom === selected) h += '<p class="hint">Now click another note, or search for it, to see how they connect. <button type="button" class="btn" data-clearpath>Cancel</button></p>';
  h += '<p class="actions"><button type="button" class="btn" data-clear>Back to overview</button>';
  if (n.kind !== 'tag' && pathFrom !== selected) h += ' <button type="button" class="btn" data-pathfrom>Path from here</button>';
  panel.innerHTML = h + '</p>';
}
panel.addEventListener('click', ev => {
  const b = ev.target.closest('button');
  if (!b) return;
  if (b.dataset.go !== undefined) select(+b.dataset.go, true);
  else if (b.dataset.tab) { panelTab = b.dataset.tab; renderPanel(); }
  else if (b.dataset.clear !== undefined) select(-1);
  else if (b.dataset.pathfrom !== undefined) { pathFrom = selected; renderPanel(); }
  else if (b.dataset.clearpath !== undefined) { clearPath(); highlight(selected); renderPanel(); }
  else if (b.dataset.seen !== undefined) { changesSeen = true; svg.querySelectorAll('.new').forEach(el => el.classList.remove('new')); renderPanel(); }
  else if (b.dataset.copy) {
    const done = () => { b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy link'; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(b.dataset.copy).then(done, () => { b.textContent = b.dataset.copy; });
    else b.textContent = b.dataset.copy;
  }
  else if (b.dataset.group !== undefined) {
    const set = hiddenGroups[colorMode], g = b.dataset.group;
    set.has(g) ? set.delete(g) : set.add(g);
    applyVisibility(); renderPanel();
  }
});

// panel width: drag its left edge
const resize = document.getElementById('resize');
resize.addEventListener('pointerdown', ev => {
  resize.setPointerCapture(ev.pointerId); resize.classList.add('on');
  const move = e => { const w = Math.min(Math.max(window.innerWidth - e.clientX - 8, 280), window.innerWidth * 0.7); document.documentElement.style.setProperty('--panel-w', w + 'px'); };
  const up = () => { resize.classList.remove('on'); resize.removeEventListener('pointermove', move); resize.removeEventListener('pointerup', up); setView({...want}); };
  resize.addEventListener('pointermove', move); resize.addEventListener('pointerup', up);
});

// ---- toolbar
const colorBy = document.getElementById('colorBy');
colorBy.innerHTML = MODES.map((m, i) => `<button type="button" data-mode="${i}" aria-pressed="${i === 0}">${{folder: 'Folder', cluster: 'Cluster', type: 'Type'}[m]}</button>`).join('');
colorBy.addEventListener('click', ev => {
  const b = ev.target.closest('button');
  if (!b) return;
  colorMode = MODE_INDEX[MODES[+b.dataset.mode]];
  colorBy.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
  paint(); applyVisibility(); highlight(selected); renderPanel();
});
const toggles = document.getElementById('kindToggles');
const TIPS = {motion: 'Let the graph move when you drag a note', alone: `Show or hide the ${plural(aloneCount, 'note')} with no links to or from them`};
[['ai', 'AI links', S.ai_links], ['mention', 'Mentions', S.mentions], ['file', 'Linked files', S.files], ['missing', 'Unresolved', S.missing],
 ['alone', 'Unconnected', aloneCount], ['tag', 'Tags', S.tags], ['heading', 'Headings', S.headings], ['motion', 'Motion', N.length <= 2500 ? 1 : 0]]
  .filter(([, , count]) => count > 0)
  .forEach(([kind, name]) => {
    const b = document.createElement('button');
    const on = () => kind === 'motion' ? motionOn : kindOn[kind];
    b.type = 'button'; b.textContent = name; b.dataset.kind = kind; b.setAttribute('aria-pressed', on()); b.title = TIPS[kind] || `Show or hide ${name.toLowerCase()}`;
    b.onclick = () => {
      if (kind === 'motion') { motionOn = !motionOn; if (motionOn) heat(0.2); }
      else { kindOn[kind] = !kindOn[kind]; applyVisibility(); renderPanel(); if (kind === 'alone') fit(); }
      if (kind === 'ai') document.getElementById('confBox').hidden = !kindOn.ai;
      b.setAttribute('aria-pressed', on());
    };
    toggles.appendChild(b);
  });
if (S.ai_links) {
  const conf = document.getElementById('conf'), confVal = document.getElementById('confVal');
  document.getElementById('confBox').hidden = false;
  conf.addEventListener('input', () => { minConf = conf.value / 100; confVal.textContent = minConf.toFixed(2); applyVisibility(); if (selected >= 0) renderPanel(); });
}

const q = document.getElementById('q'), results = document.getElementById('results');

// ---- search index: an inverted index (word → notes) built once, the first time you search.
// Ranked with BM25 across fields, so a word in the title, tags or a heading counts more than one in the text.
// Every word you type must match; each matches whole words or the start of words ("normal" finds
// "normalises"), and a word with no match at all allows one typo ("normalizes").
const FIELDS = [['title', 6], ['tags', 3], ['headings', 3], ['path', 2], ['text', 1]];
const TITLE = 0, K1 = 1.2, B = 0.75, MAX_PREFIX = 60;
const fold = s => s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const words = s => fold(s).match(/[\p{L}\p{N}]+/gu) || [];
// Built in small pieces while the page is idle after it opens (5 MB of notes take about a second),
// so it is ready before you type and the page never freezes; a search before then finishes it at once.
let index = null;
const building = {post: new Map(), len: FIELDS.map(() => new Float64Array(N.length)), next: 0};
function indexNote(i) {
  const {post, len} = building, n = N[i];
  {
    const text = n.body || n.excerpt || '';
    const headings = text.split('\n').filter(line => /^#{1,6}\s/.test(line)).join(' ');
    [n.label, (n.tags || []).join(' '), headings, n.path, text].forEach((field, f) => {
      const ws = words(field);
      len[f][i] = ws.length;
      ws.forEach(w => {
        let docs = post.get(w);
        if (!docs) post.set(w, docs = new Map());
        let tf = docs.get(i);
        if (!tf) docs.set(i, tf = new Uint16Array(FIELDS.length));
        if (tf[f] < 65535) tf[f]++;
      });
    });
  }
}
function finishIndex() {
  const {post, len} = building;
  const avg = len.map(a => a.reduce((s, x) => s + x, 0) / (N.length || 1) || 1);
  index = {post, len, avg, terms: [...post.keys()].sort()};
}
function ensureIndex() {                                               // finish now (a search came early)
  while (!index && building.next < N.length) indexNote(building.next++);
  if (!index) finishIndex();
}
const idle = window.requestIdleCallback || (fn => setTimeout(() => fn({timeRemaining: () => 8}), 16));
function buildWhileIdle(deadline) {
  if (index) return;
  while (building.next < N.length && deadline.timeRemaining() > 2) indexNote(building.next++);
  if (building.next < N.length) idle(buildWhileIdle); else finishIndex();
}
function oneTypo(a, b) {                                                // edit distance ≤ 1, or two swapped letters
  if (Math.abs(a.length - b.length) > 1 || a === b) return a === b;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  if (a.length === b.length) return a.slice(i + 1) === b.slice(i + 1) || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
  return a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
}
function expand(token) {                                                // [[term, weight]]: exact, word starts, then one typo
  const found = [];
  if (index.post.has(token)) found.push([token, 1]);
  let lo = 0, hi = index.terms.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (index.terms[mid] < token) lo = mid + 1; else hi = mid; }
  for (let k = lo; k < index.terms.length && found.length < MAX_PREFIX && index.terms[k].startsWith(token); k++)
    if (index.terms[k] !== token) found.push([index.terms[k], 0.7 * token.length / index.terms[k].length + 0.1]);
  if (!found.length && token.length >= 4) index.terms.forEach(t => { if (oneTypo(token, t)) found.push([t, 0.4]); });
  return found;
}
function termScore(tf, i, idf) {
  let s = 0;
  FIELDS.forEach(([, weight], f) => {
    if (!tf[f]) return;
    const norm = 1 - B + B * index.len[f][i] / index.avg[f];
    s += weight * tf[f] * (K1 + 1) / (tf[f] + K1 * norm);
  });
  return idf * s;
}
function searchIndex(query) {                                          // [{i, score, terms, inTitle}], best first
  ensureIndex();
  const tokens = [...new Set(words(query))];
  if (!tokens.length) return [];
  let docs = null;                                                     // doc → {score, terms, inTitle}
  for (const token of tokens) {
    const best = new Map();
    for (const [term, weight] of expand(token)) {
      const posting = index.post.get(term), idf = Math.log(1 + (N.length - posting.size + 0.5) / (posting.size + 0.5));
      posting.forEach((tf, i) => {
        const s = weight * termScore(tf, i, idf), had = best.get(i);
        if (!had || s > had.score) best.set(i, {score: s, term, inTitle: tf[TITLE] > 0});
      });
    }
    const next = new Map();                                            // keep only notes that matched every word
    best.forEach((hit, i) => {
      if (docs && !docs.has(i)) return;
      const prev = docs ? docs.get(i) : {score: 0, terms: [], inTitle: true};
      next.set(i, {score: prev.score + hit.score, terms: prev.terms.concat(hit.term), inTitle: prev.inTitle && hit.inTitle});
    });
    docs = next;
    if (!docs.size) return [];
  }
  const whole = fold(query.trim());
  return [...docs].map(([i, d]) => ({i, score: d.score * (fold(N[i].label).startsWith(whole) ? 2 : 1), terms: d.terms, inTitle: d.inTitle}))
    .sort((a, b) => b.score - a.score || N[b.i].degree - N[a.i].degree);
}
function snippet(i, terms) {                                           // the words around the first match, matches in bold
  const text = (N[i].body || N[i].excerpt || '').replace(/\s+/g, ' '), low = text.toLowerCase();
  const find = new RegExp(`(?<![\\p{L}\\p{N}])(${terms.join('|')})`, 'gu');
  const first = find.exec(low);
  if (!first || low.length !== text.length) return '';                // accented match, or lower-casing changed the length
  const from = Math.max(0, first.index - 30), to = Math.min(text.length, first.index + 80);
  let out = '', at = from;
  find.lastIndex = from;
  for (let m; (m = find.exec(low)) && m.index < to;) {
    out += esc(text.slice(at, m.index)) + '<strong>' + esc(text.slice(m.index, m.index + m[1].length)) + '</strong>';
    at = m.index + m[1].length;
  }
  return (from ? '…' : '') + out + esc(text.slice(at, to)) + (to < text.length ? '…' : '');
}
function runSearch() {
  N.forEach((_, i) => nodeEl[i].classList.remove('match'));
  matchSet = new Set();
  if (!q.value.trim()) { svg.classList.remove('searching'); results.hidden = true; updateLabels(); return []; }
  const found = searchIndex(q.value).filter(h => visible(h.i));
  const hits = found.map(h => h.i);
  hits.forEach(i => { nodeEl[i].classList.add('match'); matchSet.add(i); });
  svg.classList.add('searching');
  updateLabels();
  results.innerHTML = found.length
    ? found.slice(0, 10).map(h => {
        const where = N[h.i].path ? `<small>${esc(N[h.i].path)}</small>` : '';
        const text = h.inTitle ? '' : snippet(h.i, h.terms);
        return `<li><button type="button" data-go="${h.i}">${esc(N[h.i].label)}${where}${text ? `<small class="snip">${text}</small>` : ''}</button></li>`;
      }).join('')
      + (found.length > 10 ? `<li class="empty" style="padding:5px 8px">${found.length - 10} more</li>` : '')
    : '<li class="empty" style="padding:5px 8px">No matches</li>';
  results.hidden = false;
  return hits;
}
idle(buildWhileIdle);
function pick(i) { q.value = ''; runSearch(); select(i, true); }
q.addEventListener('input', runSearch);
q.addEventListener('keydown', ev => {
  if (ev.key === 'Enter') { const hits = runSearch(); if (hits.length) pick(hits[0]); }
  if (ev.key === 'Escape') { q.value = ''; runSearch(); q.blur(); }
});
results.addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) pick(+b.dataset.go); });
document.addEventListener('keydown', ev => {
  if (ev.key === '/' && document.activeElement !== q) { ev.preventDefault(); q.focus(); }
  else if (ev.key === 'Escape' && document.activeElement !== q) select(-1);
});
new ResizeObserver(() => setView({...want})).observe(stage);

// ---- what the last rebuild changed (written by `constellations watch`)
if (D.changes) {
  D.changes.new_nodes.forEach(i => nodeEl[i].classList.add('new'));
  D.changes.new_edges.forEach(k => edgeEl[k].classList.add('new'));
}

applyVisibility(); fit(); renderPanel();

// ---- live reload: `watch` bumps <page>.version after each rebuild; keep the view across the reload
const VIEW_KEY = 'constellations-view:' + location.pathname;
try {
  const saved = JSON.parse(sessionStorage.getItem(VIEW_KEY) || 'null');
  if (saved) { sessionStorage.removeItem(VIEW_KEY); fitW = saved.fitW; setView(saved.view); }
} catch (e) { /* storage blocked: start from the fitted view */ }
if (D.live) {
  const versionUrl = location.pathname.replace(/\.html?$/i, '') + '.version';
  let current = null;
  const check = () => fetch(versionUrl, {cache: 'no-store'}).then(r => r.ok ? r.text() : null).then(v => {
    if (v !== null && current !== null && v.trim() !== current) {
      try { sessionStorage.setItem(VIEW_KEY, JSON.stringify({view, fitW})); } catch (e) { /* reload without the view */ }
      location.reload();
      return;
    }
    if (v !== null) current = v.trim();
    setTimeout(check, 1200);
  }, () => setTimeout(check, 5000));
  check();
}
heat(D.changes && D.changes.new_nodes.length ? 0.3 : 0.08);  // settle new notes in; otherwise a short settle on open

// graph.html#note=folder/Note.md opens with that note selected (shareable links to a note)
// graph.html#note=a.md&tab=links opens the Links tab; graph.html#path=a.md|b.md shows the path between two notes
function openFromHash() {
  const find = id => N.findIndex(n => n.id === decodeURIComponent(id));
  const p = location.hash.match(/^#path=([^|]+)\|(.+)$/);
  if (p && find(p[1]) >= 0 && find(p[2]) >= 0) { pathFrom = find(p[1]); select(find(p[2])); return; }
  const m = location.hash.match(/^#note=([^&]+)(?:&tab=(note|links))?$/);
  const i = m ? find(m[1]) : -1;
  if (m && m[2]) panelTab = m[2];
  if (i >= 0) select(i, true);
}
const _select = select;
select = (i, recenter) => {
  _select(i, recenter);
  const hash = path ? `#path=${encodeURIComponent(N[path.from].id)}|${encodeURIComponent(N[path.to].id)}`
    : i >= 0 ? '#note=' + encodeURIComponent(N[i].id) : ' ';
  try { history.replaceState(null, '', hash === ' ' ? location.pathname + location.search : hash); } catch (e) { /* file:// in some browsers */ }
};
addEventListener('hashchange', openFromHash);
openFromHash();
})();
