/* OmniNode tutorial engine. Reads the tutorial data block (the same data the old exhibits used) and walks its stops.
   Motion rule: one animation loop at a time. Each stop is a complete state; changing stop cancels the loop,
   draws the new state, then runs one eased move (frame + message dot). Reduced motion jumps straight to the end state. */
(function () {
  'use strict';
  const D = JSON.parse(document.getElementById('tutorial-data').textContent);
  const NS = 'http://www.w3.org/2000/svg';
  const reduced = () => window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (sel, root) => (root || document).querySelector(sel);
  const W = D.WORLD;
  // The frame's shape follows the diagram box (wide on desktop, taller on phones); MIN_W is the closest zoom, in map units.
  const aspect = () => { const r = svg.clientWidth / svg.clientHeight; return isFinite(r) && r > 0 ? r : 2.4; };
  const minW = () => Math.max(520, Math.min(1560, (svg.clientWidth || 1200) / 0.68));
  // Phones get a different stage: the whole map as a small overview (tap to open it full size and pan),
  // the stop's hops as readable cards, and a fixed Back / Next bar.
  const phoneMQ = window.matchMedia ? window.matchMedia('(max-width: 700px)') : { matches: false };
  const phone = () => phoneMQ.matches;
  const EXPANDED_SCALE = 0.9;   // screen pixels per map unit in the full-size phone map: names read at about 16px
  const LEVELS = { eng: ['title', 'blurb'], plain: ['title_plain', 'blurb_plain'], exec: ['title_exec', 'blurb_exec'] };

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const decoder = document.createElement('textarea');
  const strip = s => { decoder.innerHTML = String(s == null ? '' : s).replace(/<[^>]+>/g, ''); return decoder.value.replace(/\u00a0/g, ' '); };

  /* ---------- steps: cover, each stop, the end ---------- */
  const stages = D.STAGES.slice().sort((a, b) => a.n - b.n);
  const steps = [{ kind: 'cover' }].concat(stages.map(s => ({ kind: 'stop', s })), [{ kind: 'end' }]);
  const nodeById = {}; D.NODES.forEach(n => { nodeById[n.id] = n; });
  const edgeById = {}; D.EDGES.forEach(e => { edgeById[e.id] = e; });
  const zoneIndex = {}; D.ZONES.forEach((z, i) => { zoneIndex[z.label] = i % 6; });

  let level = 'eng';
  try { const v = localStorage.getItem('omninode-tutorial-level'); if (LEVELS[v]) level = v; } catch (e) { /* storage unavailable */ }

  /* ---------- static picture ---------- */
  const svg = $('#scene');
  svg.setAttribute('viewBox', [W.x, W.y, W.w, W.h].join(' '));
  const gZones = el('g', {}, svg), gEdges = el('g', {}, svg), gNodes = el('g', {}, svg), gPkt = el('g', {}, svg);

  D.ZONES.forEach(z => {
    const g = el('g', { class: 'zone z' + zoneIndex[z.label] + (z.dim ? ' dim' : '') }, gZones);
    el('rect', { x: z.x, y: z.y, width: z.w, height: z.h, rx: 30 }, g);
    const t = el('text', { x: z.x + 28, y: z.y + 46, class: 'zlabel' }, g); t.textContent = strip(z.label).toUpperCase();
    t.dataset.text = t.textContent; t.dataset.max = z.w - 56;
  });
  (D.CONTAINERS || []).forEach(c => {
    el('rect', { x: c.x, y: c.y, width: c.w, height: c.h, rx: 22, class: 'container' }, gZones);
    const t = el('text', { x: c.x + 20, y: c.y - 12, class: 'clabel' }, gZones); t.textContent = strip(c.label);
  });
  (D.WALLS || []).forEach(w => {
    el('line', { x1: w.x1, y1: w.y1, x2: w.x2, y2: w.y2, class: 'wall' }, gZones);
    if (w.label) { const t = el('text', { x: w.lx != null ? w.lx : w.x1 + 10, y: w.ly != null ? w.ly : w.y1 + 30, class: 'clabel' }, gZones); t.textContent = strip(w.label); }
  });
  const gateEls = (D.GATES || []).map(gt => {
    const g = el('g', { class: 'gate' }, gZones);
    el('line', { x1: gt.x, y1: gt.top != null ? gt.top : gt.y0, x2: gt.x, y2: gt.bottom != null ? gt.bottom : gt.y1, class: 'gline' }, g);
    if (gt.label) {
      const ly = gt.ly != null ? gt.ly : (gt.y0 + gt.y1) / 2;
      const t = el('text', { x: gt.x, y: ly, class: 'glabel', 'text-anchor': 'middle', transform: 'rotate(-90 ' + gt.x + ' ' + ly + ')' }, g);
      t.textContent = strip(gt.label);
    }
    return g;
  });

  /* ---------- connections, re-routed from the boxes they join ----------
     The old maps stored each line as fixed points, so lines stacked on each other, ran along box borders and through
     labels. Here every connection is routed again: it leaves its box from a side, ports on one side are spread apart,
     the path avoids every other box, zone label and gate label, does not ride a gate line or another connection, and
     a request and its reply share one line. */
  const rects = D.NODES.map(n => ({ id: n.id, x0: n.x, y0: n.y, x1: n.x + n.w, y1: n.y + n.h, cx: n.x + n.w / 2, cy: n.y + n.h / 2, bus: n.type === 'bus' }));
  const rectById = {}; rects.forEach(r => { rectById[r.id] = r; });
  const distTo = (p, r) => Math.hypot(Math.max(r.x0 - p[0], 0, p[0] - r.x1), Math.max(r.y0 - p[1], 0, p[1] - r.y1));
  const nearest = p => { let best = null, bd = Infinity; rects.forEach(r => { const d = distTo(p, r); if (d < bd) { bd = d; best = r; } }); return bd <= 40 ? best : null; };
  const textBoxes = [];
  D.ZONES.forEach(z => textBoxes.push({ x0: z.x + 16, y0: z.y + 18, x1: z.x + z.w - 16, y1: z.y + 56 }));
  (D.GATES || []).forEach(gt => {
    if (!gt.label) return;
    const ly = gt.ly != null ? gt.ly : (gt.y0 + gt.y1) / 2, half = strip(gt.label).length * 7.5 + 18;
    textBoxes.push({ x0: gt.x - 18, y0: ly - half, x1: gt.x + 18, y1: ly + half });
  });
  (D.CONTAINERS || []).forEach(c => textBoxes.push({ x0: c.x + 14, y0: c.y - 36, x1: c.x + 30 + strip(c.label).length * 11, y1: c.y - 2 }));
  const gateXs = (D.GATES || []).map(g => g.x).concat((D.WALLS || []).filter(w => w.x1 === w.x2).map(w => w.x1));

  // Drop repeated points and points in the middle of a straight run, until nothing changes
  // (removing a spike that doubles back can leave two equal points side by side).
  function clean(pts) {
    let out = pts.map(p => [p[0], p[1]]), changed = true;
    while (changed) {
      changed = false;
      const d = [];
      out.forEach(p => { const q = d[d.length - 1]; if (!q || q[0] !== p[0] || q[1] !== p[1]) d.push(p); else changed = true; });
      out = d;
      for (let k = 1; k < out.length - 1; k++) {
        const a = out[k - 1], b = out[k], c = out[k + 1];
        if ((a[0] === b[0] && b[0] === c[0]) || (a[1] === b[1] && b[1] === c[1])) { out.splice(k, 1); changed = true; break; }
      }
    }
    return out;
  }

  const pairs = {}, edgePair = {}, edgeRev = {};
  D.EDGES.forEach(e => {
    const a = nearest(e.pts[0]), b = nearest(e.pts[e.pts.length - 1]);
    if (!a || !b || a === b) { const key = 'raw:' + e.id; pairs[key] = { key, raw: true, pts: clean(e.pts), edges: [e] }; edgePair[e.id] = key; edgeRev[e.id] = false; return; }
    const key = [a.id, b.id].sort().join('|');
    if (!pairs[key]) pairs[key] = { key, a, b, edges: [] };
    pairs[key].edges.push(e); edgePair[e.id] = key; edgeRev[e.id] = pairs[key].a !== a;
  });
  const routed = Object.values(pairs).filter(p => !p.raw);

  routed.forEach(p => {
    const a = p.a, b = p.b;
    const gx = Math.max(b.x0 - a.x1, a.x0 - b.x1), gy = Math.max(b.y0 - a.y1, a.y0 - b.y1);
    if (a.bus || b.bus) {
      // a bus is tapped from above or below, so lines never pile up at its ends
      const bus = a.bus ? a : b, o = a.bus ? b : a, sBus = o.cy < bus.cy ? 't' : 'b';
      const overlapX = o.x1 > bus.x0 + 20 && o.x0 < bus.x1 - 20;
      const sO = overlapX ? (sBus === 't' ? 'b' : 't') : (o.cx > bus.cx ? 'l' : 'r');
      if (a.bus) { p.sa = sBus; p.sb = sO; } else { p.sa = sO; p.sb = sBus; }
    }
    else if (gx >= 20 && (gx >= gy || gy < 20)) { p.sa = b.cx > a.cx ? 'r' : 'l'; p.sb = b.cx > a.cx ? 'l' : 'r'; }
    else if (gy >= 0) { p.sa = b.cy > a.cy ? 'b' : 't'; p.sb = b.cy > a.cy ? 't' : 'b'; }
    else { p.sa = b.cx > a.cx ? 'r' : 'l'; p.sb = b.cx > a.cx ? 'l' : 'r'; }
  });
  const slots = {};
  routed.forEach(p => {
    (slots[p.a.id + ':' + p.sa] = slots[p.a.id + ':' + p.sa] || []).push({ p, end: 'pa', o: p.b });
    (slots[p.b.id + ':' + p.sb] = slots[p.b.id + ':' + p.sb] || []).push({ p, end: 'pb', o: p.a });
  });
  const busTaps = [];
  Object.keys(slots).forEach(k => {
    const id = k.slice(0, k.lastIndexOf(':')), s = k.slice(k.lastIndexOf(':') + 1), r = rectById[id], list = slots[k], vert = s === 'l' || s === 'r';
    list.sort((u, v) => vert ? u.o.cy - v.o.cy : u.o.cx - v.o.cx);
    list.forEach((it, j) => {
      const f = (j + 1) / (list.length + 1);
      if (vert) it.p[it.end] = [s === 'r' ? r.x1 : r.x0, r.bus ? r.cy : Math.round(r.y0 + (r.y1 - r.y0) * f)];
      else if (r.bus) busTaps.push(it);
      else it.p[it.end] = [Math.round(r.x0 + (r.x1 - r.x0) * f), s === 'b' ? r.y1 : r.y0];
    });
  });
  // A tap on a bus sits straight above or below the box it serves, so the line drops without a jog.
  const tapsBySide = {};
  busTaps.forEach(it => {
    const r = rectById[it.end === 'pa' ? it.p.a.id : it.p.b.id], s = it.end === 'pa' ? it.p.sa : it.p.sb;
    (tapsBySide[r.id + ':' + s] = tapsBySide[r.id + ':' + s] || []).push(it);
  });
  Object.keys(tapsBySide).forEach(k => {
    const list = tapsBySide[k];
    const r = rectById[list[0].end === 'pa' ? list[0].p.a.id : list[0].p.b.id], s = list[0].end === 'pa' ? list[0].p.sa : list[0].p.sb;
    const want = it => { const other = it.p[it.end === 'pa' ? 'pb' : 'pa']; return Math.max(r.x0 + 24, Math.min(r.x1 - 24, other ? other[0] : it.o.cx)); };
    list.sort((u, v) => want(u) - want(v));
    let prev = -Infinity;
    // keep taps at least 30 apart, pushing toward the far end when several crowd one spot
    const xs = list.map(it => { const x = Math.max(want(it), prev + 30); prev = x; return x; });
    const over = xs[xs.length - 1] - (r.x1 - 24);
    list.forEach((it, j) => { it.p[it.end] = [Math.round(over > 0 ? xs[j] - over : xs[j]), s === 'b' ? r.y1 : r.y0]; });
  });

  const segHits = (p, q, r, pad) => Math.max(p[0], q[0]) > r.x0 - pad && Math.min(p[0], q[0]) < r.x1 + pad && Math.max(p[1], q[1]) > r.y0 - pad && Math.min(p[1], q[1]) < r.y1 + pad;
  const placed = [];
  function overlapLen(a0, a1, b0, b1) { return Math.min(Math.max(a0, a1), Math.max(b0, b1)) - Math.max(Math.min(a0, a1), Math.min(b0, b1)); }
  const nudge = (pt, toward, d) => { const L = Math.hypot(toward[0] - pt[0], toward[1] - pt[1]) || 1; return [pt[0] + (toward[0] - pt[0]) / L * d, pt[1] + (toward[1] - pt[1]) / L * d]; };
  function cost(pts, p) {
    let c = (pts.length - 2) * 160;
    for (let k = 0; k < pts.length - 1; k++) {
      let u = pts[k], v = pts[k + 1];
      const vertical = u[0] === v[0], first = k === 0, last = k === pts.length - 2;
      c += Math.abs(v[0] - u[0]) + Math.abs(v[1] - u[1]);
      // the legs that leave and enter a box start on its border; test them from just outside it
      if (first) u = nudge(u, v, 3);
      if (last) v = nudge(v, u, 3);
      if (Math.hypot(v[0] - u[0], v[1] - u[1]) < 0.5) continue;
      rects.forEach(r => {
        const own = r === p.a || r === p.b;
        if (segHits(u, v, r, 0)) c += 100000;              // through a box
        else if (!own && segHits(u, v, r, 16)) c += 15000;  // scraping past one
      });
      textBoxes.forEach(t => { if (segHits(u, v, t, 6)) c += 30000; });
      if (vertical) gateXs.forEach(gx => { if (Math.abs(u[0] - gx) < 14) c += 8000; });
      placed.forEach(o => {
        const ov = o[0][0] === o[1][0];
        if (ov !== vertical) return;
        if (vertical && Math.abs(o[0][0] - u[0]) < 14 && overlapLen(o[0][1], o[1][1], u[1], v[1]) > 4) c += 20000;
        if (!vertical && Math.abs(o[0][1] - u[1]) < 14 && overlapLen(o[0][0], o[1][0], u[0], v[0]) > 4) c += 20000;
      });
    }
    return c;
  }
  const OUT = { r: [1, 0], l: [-1, 0], b: [0, 1], t: [0, -1] };
  // Orthogonal routes from port A (leaving along side sa) to port B (entering from side sb): straight, one bend,
  // or two bends through any channel line across the map.
  function candidates(A, sa, B, sb, step) {
    const out = [], s = 12;
    const ea = [A[0] + OUT[sa][0] * s, A[1] + OUT[sa][1] * s], eb = [B[0] + OUT[sb][0] * s, B[1] + OUT[sb][1] * s];
    if (A[0] === B[0] || A[1] === B[1]) out.push([A, B]);
    out.push([A, ea, [ea[0], eb[1]], eb, B], [A, ea, [eb[0], ea[1]], eb, B]);
    for (let x = W.x + 12; x <= W.x + W.w - 12; x += step) out.push([A, ea, [x, ea[1]], [x, eb[1]], eb, B]);
    for (let y = W.y + 12; y <= W.y + W.h - 12; y += step) out.push([A, ea, [ea[0], y], [eb[0], y], eb, B]);
    return out.map(clean).filter(c => c.length >= 2);
  }
  const sidePort = (r, s) => r.bus && (s === 't' || s === 'b') ? null
    : s === 'r' ? [r.x1, r.cy] : s === 'l' ? [r.x0, r.cy] : s === 'b' ? [r.cx, r.y1] : [r.cx, r.y0];
  const firstStage = p => Math.min(...p.edges.map(e => (D.EDGE_STAGE || {})[e.id] != null ? D.EDGE_STAGE[e.id] : 99));
  routed.slice().sort((u, v) => firstStage(u) - firstStage(v)).forEach(p => {
    let best = null, bc = Infinity;
    candidates(p.pa, p.sa, p.pb, p.sb, 8).forEach(c => { const v = cost(c, p); if (v < bc) { bc = v; best = c; } });
    if (bc >= 20000) {
      // the facing sides are blocked: let the line leave and enter from any side
      ['r', 'l', 't', 'b'].forEach(sa => ['r', 'l', 't', 'b'].forEach(sb => {
        const A = sidePort(p.a, sa), B = sidePort(p.b, sb);
        if (!A || !B) return;
        candidates(A, sa, B, sb, 12).forEach(c => { const v = cost(c, p) + 300; if (v < bc) { bc = v; best = c; } });
      }));
    }
    if (bc >= 20000) {
      // still blocked: allow one more bend, through a vertical and a horizontal channel
      const A = p.pa, B = p.pb, s = 12;
      const ea = [A[0] + OUT[p.sa][0] * s, A[1] + OUT[p.sa][1] * s], eb = [B[0] + OUT[p.sb][0] * s, B[1] + OUT[p.sb][1] * s];
      for (let x = W.x + 16; x <= W.x + W.w - 16; x += 32) for (let y = W.y + 16; y <= W.y + W.h - 16; y += 32) {
        [[A, ea, [x, ea[1]], [x, y], [eb[0], y], eb, B], [A, ea, [ea[0], y], [x, y], [x, eb[1]], eb, B]].forEach(c0 => {
          const c = clean(c0), v = cost(c, p) + 600; if (v < bc) { bc = v; best = c; }
        });
      }
    }
    p.pts = best;
    for (let k = 0; k < best.length - 1; k++) placed.push([best[k], best[k + 1]]);
  });

  function pathD(pts) {
    let d = 'M' + pts[0][0] + ' ' + pts[0][1];
    for (let k = 1; k < pts.length - 1; k++) {
      const a = pts[k - 1], c = pts[k], n = pts[k + 1];
      const l1 = Math.hypot(c[0] - a[0], c[1] - a[1]), l2 = Math.hypot(n[0] - c[0], n[1] - c[1]), r = Math.min(18, l1 / 2, l2 / 2);
      if (!(r > 0)) { d += ' L' + c[0] + ' ' + c[1]; continue; }
      const p1 = [c[0] - (c[0] - a[0]) / l1 * r, c[1] - (c[1] - a[1]) / l1 * r], p2 = [c[0] + (n[0] - c[0]) / l2 * r, c[1] + (n[1] - c[1]) / l2 * r];
      d += ' L' + p1[0].toFixed(1) + ' ' + p1[1].toFixed(1) + ' Q' + c[0] + ' ' + c[1] + ' ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    const z = pts[pts.length - 1];
    return d + ' L' + z[0] + ' ' + z[1];
  }
  window.OmniTutorialRoutes = { pairs, rects, textBoxes, gateXs };   // read by the layout check, not by the page
  const pairEls = {};
  Object.values(pairs).forEach(p => {
    const dashed = p.edges.every(e => e.dashed), dim = p.edges.every(e => e.dim);
    pairEls[p.key] = el('path', { d: pathD(p.pts), class: 'edge' + (dashed ? ' dashed' : '') + (dim ? ' dimmed' : '') }, gEdges);
  });

  const nodeEls = {};
  D.NODES.forEach(n => {
    const zi = zoneIndex[n.zone];
    const g = el('g', { class: 'node ' + (zi == null ? 'zx' : 'z' + zi) + (n.type === 'bus' ? ' bus' : '') + (n.dim ? ' dimmed' : ''), tabindex: 0, role: 'button', 'aria-label': strip(n.name) }, gNodes);
    if (n.type === 'bus') {
      el('rect', { x: n.x, y: n.y, width: n.w, height: n.h, rx: n.h / 2, class: 'box' }, g);
      const t = el('text', { x: n.x + 6, y: n.y - 14, class: 'buslbl' }, g); t.textContent = strip(n.name);
    } else {
      el('title', {}, g).textContent = strip(n.name) + (n.sub ? ': ' + strip(n.sub) : '');
      el('rect', { x: n.x, y: n.y, width: n.w, height: n.h, rx: 16, class: 'box' }, g);
      const t = el('text', { x: n.x + 18, y: n.y + 40, class: 'lbl' }, g); t.textContent = strip(n.name);
      t.dataset.text = t.textContent; t.dataset.max = n.w - 36;
      const sub = el('text', { x: n.x + 18, y: n.y + 72, class: 'sub' }, g);
      sub.dataset.text = strip(n.sub); sub.dataset.max = n.w - 36; sub.dataset.top = n.y; sub.dataset.h = n.h;
      t.sub = sub;
    }
    g.addEventListener('click', () => {
      if (phone() && !expanded) return;            // the small overview opens full size instead (diagram click below)
      inspect(n.id, true);
      if (expanded) { setExpanded(false); const insp = $('.insp', root); if (insp) insp.scrollIntoView({ block: 'start' }); }
    });
    g.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); inspect(n.id, true); } });
    nodeEls[n.id] = g;
  });

  /* Fit labels. Zone titles shrink a little, then drop their bracketed detail, then end in an ellipsis.
     Box names share one size per map; a name too long for its box breaks at a separator onto a second line.
     Subtitles fill the lines left below the name and end in an ellipsis. */
  const fits = (t, max) => t.getComputedTextLength() <= max;
  function ellipsize(node, text, max) {
    node.textContent = text;
    if (fits(node, max)) return;
    let cut = text;
    while (cut.length > 1) { cut = cut.slice(0, -1); node.textContent = cut.replace(/[\s·,;:_\-./(]+$/, '') + '…'; if (fits(node, max)) return; }
  }
  function fitZoneLabel(t) {
    const max = +t.dataset.max, full = t.dataset.text, main = full.split(/\s*[(—·:]\s*/)[0].trim();
    for (const text of main === full ? [full] : [full, main]) for (let fs = 22; fs >= 17; fs--) {
      t.style.fontSize = fs + 'px'; t.textContent = text;
      if (fits(t, max)) return;
    }
    t.style.fontSize = '17px'; ellipsize(t, main, max);
  }
  // Break points: after _ - . / or a space, and before a capital that follows a lower-case letter.
  function breaks(text) {
    const out = [];
    for (let k = 1; k < text.length - 1; k++) if (/[_\-./\s]/.test(text[k - 1]) || (/[a-z0-9]/.test(text[k - 1]) && /[A-Z]/.test(text[k]))) out.push(k);
    return out;
  }
  function layoutName(t, F) {
    const max = +t.dataset.max, text = t.dataset.text, x = t.getAttribute('x');
    t.textContent = ''; t.style.fontSize = F + 'px';
    const one = el('tspan', { x, dy: 0 }, t); one.textContent = text;
    if (fits(one, max)) return 1;
    for (let fs = F; fs >= 14; fs--) {
      t.style.fontSize = fs + 'px';
      let best = null, bw = Infinity;
      breaks(text).forEach(k => {
        one.textContent = text.slice(0, k).trimEnd(); const w1 = one.getComputedTextLength();
        one.textContent = text.slice(k).trimStart(); const w2 = one.getComputedTextLength();
        if (w1 <= max && w2 <= max && Math.max(w1, w2) < bw) { bw = Math.max(w1, w2); best = k; }
      });
      if (best != null) {
        one.textContent = text.slice(0, best).trimEnd();
        const two = el('tspan', { x, dy: Math.round(fs * 1.2) }, t); two.textContent = text.slice(best).trimStart();
        return 2;
      }
    }
    t.style.fontSize = '14px'; ellipsize(one, text, max);
    return 1;
  }
  // Subtitles never end mid-phrase. A box shows the longest run of whole leading phrases that fits its lines
  // (phrases end at · — ; or a full stop, then at commas); the full text is in the hover title and the Component tab.
  function wrapWords(t, text, max, lines) {
    const words = text.split(/\s+/).filter(Boolean), out = [];
    let cur = '';
    for (let k = 0; k < words.length; k++) {
      const w = words[k], test = cur ? cur + ' ' + w : w;
      t.textContent = test;
      if (fits(t, max)) { cur = test; continue; }
      if (out.length + 1 >= lines) return null;
      if (cur) { out.push(cur); cur = ''; k--; continue; }
      // one name wider than the line: break it where a box title would (after _ - . / or before a capital)
      const b = breaks(w).filter(p => { t.textContent = w.slice(0, p); return fits(t, max); }).pop();
      if (!b) return null;
      out.push(w.slice(0, b)); words[k] = w.slice(b); k--;
    }
    if (cur) out.push(cur);
    return out.length <= lines ? out : null;
  }
  function prefixes(text, re) {
    const out = [];
    for (const m of text.matchAll(re)) {
      const p = text.slice(0, m.index).replace(/[\s,;:·—–\-(]+$/, '');
      if (p && !out.includes(p)) out.push(p);
    }
    return out.reverse();
  }
  function layoutSub(t, firstY) {
    const max = +t.dataset.max, text = (t.dataset.text || '').trim(), x = t.getAttribute('x');
    const bottom = +t.dataset.top + +t.dataset.h - 12;
    t.setAttribute('y', firstY); t.textContent = ''; t.style.fontSize = '';
    if (!text) return;
    const probe = el('tspan', { x, dy: 0 }, t);
    const tries = [text, ...prefixes(text, /\s+[·—–]\s+|;\s+|\.\s+/g), ...prefixes(text, /:\s+|\s+(?:→|\+)\s+|\s+\(/g),
      ...prefixes(text, /,\s+/g)];
    let rows = null, lh = 23;
    // Normal size first; a smaller size with tighter lines only when no whole phrase fits at the normal size.
    for (const [fs, h] of [[null, 23], [14, 20], [13, 17]]) {
      t.style.fontSize = fs ? fs + 'px' : ''; lh = h;
      const lines = Math.max(1, Math.min(3, Math.floor((bottom - firstY) / h) + 1));
      for (const c of tries) { rows = wrapWords(probe, c, max, lines); if (rows) break; }
      if (rows) break;
    }
    probe.remove();
    // No whole phrase fits: show the name alone rather than half a sentence (hover and the Component tab have it all).
    if (!rows) { t.style.fontSize = ''; return; }
    rows.forEach((r, k) => { el('tspan', { x, dy: k ? lh : 0 }, t).textContent = r; });
  }
  function fitText() {
    svg.querySelectorAll('text.zlabel').forEach(fitZoneLabel);
    const names = [...svg.querySelectorAll('text.lbl')];
    // One name size for the whole map: the size at which nine names in ten fit on one line, between 18 and 22.
    const sizes = names.map(t => { t.style.fontSize = '22px'; t.textContent = t.dataset.text; return 22 * +t.dataset.max / Math.max(1, t.getComputedTextLength()); }).sort((u, v) => u - v);
    const F = Math.max(18, Math.min(22, Math.floor(sizes.length ? sizes[Math.floor(sizes.length * 0.1)] : 22)));
    names.forEach(t => {
      const top = +t.sub.dataset.top, nl = layoutName(t, F), lh = Math.round(F * 1.2);
      const y1 = top + (nl === 2 ? 34 : 40);
      t.setAttribute('y', y1);
      layoutSub(t.sub, y1 + (nl - 1) * lh + 31);
    });
  }

  /* ---------- frame ---------- */
  function bboxOf(ids, edges) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    ids.forEach(id => {
      const n = nodeById[id]; if (!n) return;
      const z = D.ZONES.find(q => q.label === n.zone);
      x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y - (n.type === 'bus' ? 40 : 0), z ? z.y - 10 : Infinity); x1 = Math.max(x1, n.x + n.w); y1 = Math.max(y1, n.y + n.h);
    });
    (edges || []).forEach(id => { const pr = pairs[edgePair[id]]; if (!pr) return; pr.pts.forEach(p => { x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]); }); });
    if (!isFinite(x0)) return null;
    return { x0, y0, x1, y1 };
  }
  // The drawing's own extent (zones, boxes, gates), so frames never show empty canvas beyond it.
  const CB = (() => {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    const add = (a, b, c, d) => { x0 = Math.min(x0, a); y0 = Math.min(y0, b); x1 = Math.max(x1, c); y1 = Math.max(y1, d); };
    D.ZONES.forEach(z => add(z.x, z.y, z.x + z.w, z.y + z.h));
    D.NODES.forEach(n => add(n.x, n.y - (n.type === 'bus' ? 40 : 0), n.x + n.w, n.y + n.h));
    (D.CONTAINERS || []).forEach(c => add(c.x, c.y - 40, c.x + c.w, c.y + c.h));
    (D.GATES || []).forEach(g => add(g.x - 20, g.top != null ? g.top : g.y0, g.x + 20, g.bottom != null ? g.bottom : g.y1));
    const m = 36;
    return { x0: x0 - m, y0: y0 - m - 40, x1: x1 + m, y1: y1 + m };   // extra room on top for the map button
  })();
  const clampAxis = (start, size, lo, hi) => size >= hi - lo ? lo - (size - (hi - lo)) / 2 : Math.max(lo, Math.min(start, hi - size));
  function frameFor(b) {
    if (!b) return whole();
    const pad = 70, A = aspect(), cw = CB.x1 - CB.x0;
    let w = Math.max(b.x1 - b.x0 + pad * 2, (b.y1 - b.y0 + pad * 2) * A, minW());
    if (w > cw) w = cw;
    const h = w / A;
    return {
      x: clampAxis((b.x0 + b.x1) / 2 - w / 2, w, CB.x0, CB.x1),
      y: clampAxis((b.y0 + b.y1) / 2 - h / 2, h, CB.y0, CB.y1), w, h
    };
  }
  function whole() {
    const A = aspect(), cw = CB.x1 - CB.x0, ch = CB.y1 - CB.y0;
    let w = cw, h = w / A; if (h < ch) { h = ch; w = h * A; }
    return { x: CB.x0 - (w - cw) / 2, y: CB.y0 - (h - ch) / 2, w, h };
  }
  let view = whole();
  function setView(v) { view = v; svg.setAttribute('viewBox', [v.x, v.y, v.w, v.h].map(n => n.toFixed(1)).join(' ')); }

  /* ---------- path helpers ---------- */
  function lens(p) { const L = [0]; for (let i = 1; i < p.length; i++) L.push(L[i - 1] + Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1])); return L; }
  function at(p, L, d) {
    const total = L[L.length - 1];
    if (d <= 0 || total === 0) return p[0];
    if (d >= total) return p[p.length - 1];
    for (let i = 1; i < p.length; i++) if (L[i] >= d) {
      const f = (d - L[i - 1]) / (L[i] - L[i - 1] || 1);
      return [p[i - 1][0] + (p[i][0] - p[i - 1][0]) * f, p[i - 1][1] + (p[i][1] - p[i - 1][1]) * f];
    }
    return p[p.length - 1];
  }
  const ease = x => x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2;

  /* ---------- page parts ---------- */
  const root = $('#tour');
  const ui = {
    stepno: $('.stepno', root), chip: $('.kindchip', root), title: $('.steptitle', root), crumb: $('.crumb', root),
    body: $('.stepbody', root), caveat: $('.caveat', root), back: $('[data-act=back]', root), next: $('[data-act=next]', root),
    play: $('[data-act=play]', root), range: $('.range', root), hood: $('[data-pane=hood]', root), comp: $('[data-pane=comp]', root),
    stops: $('[data-pane=stops]', root), fit: $('[data-act=fit]', root), flow: $('.flow', root), diagram: $('.diagram', root),
    backs: [...root.querySelectorAll('[data-act=back]')], nexts: [...root.querySelectorAll('[data-act=next]')], pbsteps: [...root.querySelectorAll('.pbstep')]
  };
  ui.range.max = steps.length - 1;

  let i = 0, raf = 0, timer = 0, playing = false, wholeMap = false, selected = null, expanded = false;

  function go(k, instant) {
    i = Math.max(0, Math.min(steps.length - 1, k));
    const st = steps[i];
    ui.range.value = i;
    ui.backs.forEach(b => { b.disabled = i === 0; });
    ui.nexts.forEach(b => { b.disabled = i === steps.length - 1; b.textContent = i === 0 ? 'Begin →' : 'Next →'; });
    const where = st.kind === 'stop' ? st.s.n + ' / ' + stages.length : st.kind === 'cover' ? 'Overview' : 'Recap';
    ui.pbsteps.forEach(p => { p.textContent = where; });
    narrate(st);
    flowPane(st);
    hoodPane(st);
    stopsPane();
    draw(st, instant);
    if (st.kind === 'stop') inspect((st.s.highlight && st.s.highlight[0]) || (st.s.focus && st.s.focus[0]), false);
    else inspect(null, false);
    try { history.replaceState(null, '', '#' + (st.kind === 'stop' ? 'stop-' + st.s.n : st.kind)); } catch (e) { /* sandboxed */ }
  }

  function narrate(st) {
    const total = stages.length;
    ui.caveat.hidden = true;
    if (st.kind === 'cover') {
      ui.stepno.textContent = 'Overview'; ui.chip.textContent = 'Start'; ui.chip.className = 'chip kindchip c-start';
      ui.title.innerHTML = D.META.cover.h1; ui.crumb.textContent = '';
      ui.body.innerHTML = '<p>' + D.META.cover.promise + '</p><p class="muted">' + total + ' stops. Press Begin or the right arrow key. Click any box in the picture to read about it.</p>';
      return;
    }
    if (st.kind === 'end') {
      ui.stepno.textContent = 'Tour complete'; ui.chip.textContent = 'Recap'; ui.chip.className = 'chip kindchip c-end';
      ui.title.innerHTML = D.META.terminal.h2; ui.crumb.textContent = '';
      ui.body.innerHTML = '<p>' + D.META.terminal.promise + '</p><p class="muted">The picture now shows every hop the tour took.</p>';
      return;
    }
    const s = st.s, L = LEVELS[level];
    ui.stepno.textContent = 'Stop ' + s.n + ' of ' + total;
    ui.chip.textContent = strip(s.short); ui.chip.className = 'chip kindchip' + (s.gate ? ' c-gate' : '');
    ui.title.textContent = strip(s[L[0]] || s.title).replace(/^Stop \d+ · /, '');
    ui.crumb.textContent = level === 'eng' ? strip(s.crumb) : '';
    ui.body.innerHTML = (s[L[1]] || s.blurb || []).map(p => '<p>' + p + '</p>').join('');
    if (s.caveat) { ui.caveat.hidden = false; ui.caveat.innerHTML = '<b>' + esc(s.caveat.tag || 'Note') + '</b> ' + s.caveat.text; }
  }

  function hoodPane(st) {
    if (st.kind !== 'stop') {
      ui.hood.innerHTML = '<p class="muted">' + (st.kind === 'cover'
        ? 'Each stop lists the code facts behind it here: the classes, settings and topics it rests on.'
        : 'That was every stop. Pick one from All stops to revisit it.') + '</p>' + legend();
      return;
    }
    const rows = (st.s.hood || []).map(h => {
      let v;
      if (h.chips && Array.isArray(h.v)) v = h.v.map(x => '<code class="tchip">' + esc(strip(x)) + '</code>').join(' ');
      else if (h.chip) v = '<code class="tchip">' + esc(strip(h.v)) + '</code>';
      else v = esc(strip(h.v));
      return '<div class="hrow"><dt>' + esc(strip(h.k)) + '</dt><dd>' + v + '</dd></div>';
    }).join('');
    const topics = Object.keys(D.EDGE_TOPICS || {}).filter(e => (D.CHIP_STAGE || {})[e] === st.s.n)
      .map(e => '<code class="tchip">' + esc(strip(D.EDGE_TOPICS[e])) + '</code>').join(' ');
    ui.hood.innerHTML = '<dl class="hood">' + rows + '</dl>' + (topics ? '<p class="small muted">On the wire: ' + topics + '</p>' : '');
  }

  // The stop's hops in order, as cards joined by arrows: what a phone shows in place of the zoomed map.
  function endsOf(id) {
    const pr = pairs[edgePair[id]];
    if (!pr || pr.raw) return null;
    return edgeRev[id] ? [pr.b.id, pr.a.id] : [pr.a.id, pr.b.id];
  }
  function flowPane(st) {
    if (!ui.flow) return;
    if (st.kind !== 'stop') { ui.flow.innerHTML = ''; ui.flow.hidden = true; return; }
    const s = st.s, hi = new Set(s.highlight || []), seq = [];
    let last = null, k = 0;
    (s.packets || []).forEach(p => {
      const ends = endsOf(p.e); if (!ends) return;
      let a = ends[0], b = ends[1];
      if (p.rev) { const t = a; a = b; b = t; }
      if (last !== a) { if (last) seq.push({ gap: true }); seq.push({ node: a }); }
      seq.push({ arrow: true, topic: (D.EDGE_TOPICS || {})[p.e], k: k++ });
      seq.push({ node: b }); last = b;
    });
    if (!seq.length) [...(s.highlight || []), ...(s.focus || [])].filter((id, j, arr) => arr.indexOf(id) === j && nodeById[id]).forEach(id => seq.push({ node: id }));
    const card = id => {
      const n = nodeById[id]; if (!n) return '';
      const zi = zoneIndex[n.zone];
      return '<div class="fcard z' + (zi == null ? 'x' : zi) + (hi.has(id) ? ' hi' : '') + (n.type === 'bus' ? ' bus' : '') + '">' +
        '<span class="fzone">' + esc(strip(n.zone)) + '</span><b>' + esc(strip(n.name)) + '</b>' +
        (n.sub ? '<span class="fsub">' + esc(strip(n.sub)) + '</span>' : '') + '</div>';
    };
    ui.flow.innerHTML = seq.map(x => x.node ? card(x.node)
      : x.gap ? '<div class="fgap" aria-hidden="true"></div>'
      : '<div class="farrow" style="--k:' + x.k + '"><i aria-hidden="true"></i>' + (x.topic ? '<code>' + esc(strip(x.topic)) + '</code>' : '') + '</div>').join('');
    ui.flow.hidden = !seq.length;
  }

  function legend() {
    return '<div class="legend">' + D.ZONES.map(z => '<span class="z' + zoneIndex[z.label] + '">' + esc(strip(z.label)) + '</span>').join('') + '</div>';
  }

  function stopsPane() {
    ui.stops.innerHTML = '<ol class="stoplist">' + stages.map((s, k) =>
      '<li><button type="button" data-go="' + (k + 1) + '"' + (i === k + 1 ? ' aria-current="step"' : '') + '><span class="num">' + s.n + '</span>' +
      esc(strip(s[LEVELS[level][0]] || s.title).replace(/^Stop \d+ · /, '')) + '</button></li>').join('') + '</ol>';
  }

  function inspect(id, userPicked) {
    selected = id;
    Object.keys(nodeEls).forEach(k => nodeEls[k].classList.toggle('picked', userPicked && k === id));
    const n = id && nodeById[id];
    if (!n) { ui.comp.innerHTML = '<p class="muted">Click any box in the picture to read what it is and where it appears.</p>'; return; }
    const appears = (n.stops || []).map(s => '<button type="button" class="stopchip" data-go="' + (stages.findIndex(x => x.n === s) + 1) + '">' + s + '</button>').join('');
    ui.comp.innerHTML = '<div class="comphead"><span class="chip z' + (zoneIndex[n.zone] == null ? 'x' : zoneIndex[n.zone]) + '">' + esc(strip(n.zone)) + '</span></div>' +
      '<h4>' + esc(strip(n.name)) + '</h4><p>' + esc(strip(n.desc || n.sub)) + '</p>' +
      (n.port ? '<p class="small muted">' + esc(strip(n.port)) + '</p>' : '') +
      (appears ? '<p class="small muted">Appears in stops</p><div class="stopchips">' + appears + '</div>' : '');
    if (userPicked) tab('comp');
  }

  function tab(t) {
    root.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === t ? 'true' : 'false'));
    root.querySelectorAll('.pane').forEach(p => { p.hidden = p.dataset.pane !== t; });
  }

  /* ---------- drawing one state, then one move ---------- */
  function draw(st, instant) {
    cancelAnimationFrame(raf);
    gPkt.innerHTML = '';
    const s = st.kind === 'stop' ? st.s : null;
    const focus = new Set(s ? s.focus || [] : []), hi = new Set(s ? s.highlight || [] : []), pulse = new Set(s ? s.pulse || [] : []);
    const pk = s ? (s.packets || []).filter(p => edgeById[p.e]) : [];
    const live = new Set(pk.map(p => p.e));
    Object.keys(nodeEls).forEach(id => {
      const c = nodeEls[id].classList;
      c.toggle('faded', !!s && !focus.has(id) && !hi.has(id));
      c.toggle('hi', hi.has(id));
      c.toggle('pulse', pulse.has(id));
    });
    const livePairs = new Set([...live].map(id => edgePair[id]));
    // A stop shows the lines the tour has already used and the ones it uses now; later lines stay hidden.
    Object.keys(pairEls).forEach(k => {
      const c = pairEls[k].classList, stagesOf = pairs[k].edges.map(e => (D.EDGE_STAGE || {})[e.id]).filter(o => o != null);
      const isLive = livePairs.has(k), seen = !!s && stagesOf.some(o => o < s.n);
      c.toggle('live', isLive);
      c.toggle('past', st.kind === 'end' ? true : !!s && !isLive && seen);
      c.toggle('future', !!s && !isLive && !seen && stagesOf.length > 0);
    });
    gateEls.forEach(g => g.classList.toggle('on', !!(s && s.gate)));
    svg.classList.toggle('overview', !s);

    // The frame only moves when the stop's parts do not already sit comfortably in view.
    const fb = s ? bboxOf([...focus, ...hi], [...live]) : null;
    let target = (!s || wholeMap || phone()) ? whole() : frameFor(fb);
    if (s && !wholeMap && fb && fb.x0 >= view.x + 40 && fb.x1 <= view.x + view.w - 40 && fb.y0 >= view.y + 30 && fb.y1 <= view.y + view.h - 30 &&
        view.w <= target.w * 1.3 && view.w >= target.w * 0.8) target = view;

    // One dot runs the stop's hops one after another, along the drawn lines.
    const hops = pk.map(p => ({ path: pairEls[edgePair[p.e]], rev: edgeRev[p.e] !== !!p.rev })).filter(h => h.path);
    hops.forEach(h => { h.len = h.path.getTotalLength(); h.dur = Math.max(650, Math.min(1300, h.len / 1.1)); });
    const dot = hops.length ? el('circle', { r: 13, class: 'pkt' }, gPkt) : null;
    const placeAt = t => {
      if (!dot) return;
      let k = 0;
      while (k < hops.length - 1 && t > hops[k].dur) { t -= hops[k].dur; k++; }
      const h = hops[k], f = ease(Math.max(0, Math.min(1, t / h.dur))), q = h.path.getPointAtLength((h.rev ? 1 - f : f) * h.len);
      dot.setAttribute('cx', q.x); dot.setAttribute('cy', q.y);
    };
    const pktTotal = hops.reduce((a, h) => a + h.dur, 0);

    if (instant || reduced()) { setView(target); placeAt(pktTotal); return; }
    const from = view, moving = target !== view, camDur = moving ? 520 : 0, pktStart = moving ? 300 : 0;
    const t0 = performance.now();
    placeAt(0);
    const frame = now => {
      const t = now - t0;
      const fc = camDur ? Math.min(1, t / camDur) : 1, e = ease(fc);
      if (moving) setView({ x: from.x + (target.x - from.x) * e, y: from.y + (target.y - from.y) * e, w: from.w + (target.w - from.w) * e, h: from.h + (target.h - from.h) * e });
      const tp = Math.max(0, t - pktStart);
      placeAt(tp);
      if (fc < 1 || tp < pktTotal) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
  }

  /* ---------- phone overview and full-size map ---------- */
  const cbAspect = (CB.x1 - CB.x0) / (CB.y1 - CB.y0);
  function applyPhone() {
    if (!phone()) { if (expanded) setExpanded(false); svg.style.aspectRatio = ''; svg.style.width = ''; ui.fit.textContent = wholeMap ? 'Zoom to stop' : 'Whole map'; return; }
    svg.style.aspectRatio = expanded ? String(cbAspect) : String(Math.max(1.4, Math.min(3.2, cbAspect)));
    svg.style.width = expanded ? Math.round((CB.x1 - CB.x0) * EXPANDED_SCALE) + 'px' : '';
    ui.fit.textContent = expanded ? 'Close map' : 'Open map';
  }
  function setExpanded(on) {
    expanded = on;
    ui.diagram.classList.toggle('expanded', on);
    document.documentElement.classList.toggle('maplock', on);
    ui.fit.setAttribute('aria-pressed', on ? 'true' : 'false');
    applyPhone();
    draw(steps[i], true);
    if (on) {
      // open on the stop's lit box
      const st = steps[i], id = st.kind === 'stop' && ((st.s.highlight || [])[0] || (st.s.focus || [])[0]), n = id && nodeById[id];
      const cx = n ? n.x + n.w / 2 : (CB.x0 + CB.x1) / 2, cy = n ? n.y + n.h / 2 : (CB.y0 + CB.y1) / 2;
      ui.diagram.scrollTo((cx - CB.x0) * EXPANDED_SCALE - window.innerWidth / 2, (cy - CB.y0) * EXPANDED_SCALE - window.innerHeight / 2);
      ui.fit.focus();
    }
  }
  ui.diagram.addEventListener('click', e => {
    if (!phone() || expanded || e.target.closest('button')) return;
    setExpanded(true);
  });
  // After a step change on a phone, bring the overview and the stop's text back into view.
  // On a wider screen the map and controls stay pinned at the top, so bring the new stop's text up to just under them.
  const dock = $('.mapdock', root), stage = $('.stage', root);
  function toTour() {
    if (!phone()) {
      if (getComputedStyle(dock).position !== 'sticky') return;
      const gap = stage.getBoundingClientRect().top - dock.getBoundingClientRect().bottom;
      if (gap < 0) window.scrollBy({ top: gap - 4, behavior: reduced() ? 'auto' : 'smooth' });
      return;
    }
    const head = document.querySelector('.sitehead'), hh = head ? head.getBoundingClientRect().height : 0;
    const top = root.getBoundingClientRect().top - hh - 8;
    if (Math.abs(top) > 4) window.scrollBy({ top, behavior: reduced() ? 'auto' : 'smooth' });
  }
  if (phoneMQ.addEventListener) phoneMQ.addEventListener('change', () => { applyPhone(); draw(steps[i], true); });

  /* ---------- controls ---------- */
  function stop() { playing = false; clearTimeout(timer); ui.play.textContent = 'Play'; }
  function play() {
    if (i >= steps.length - 1) go(0, true);
    playing = true; ui.play.textContent = 'Pause';
    const tick = () => { if (!playing) return; if (i >= steps.length - 1) { stop(); return; } go(i + 1); timer = setTimeout(tick, 7000); };
    timer = setTimeout(tick, 300);
  }
  root.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.go) { stop(); go(+b.dataset.go); toTour(); return; }
    const a = b.dataset.act;
    if (a === 'fit' && phone()) { setExpanded(!expanded); return; }
    if (a === 'next') { stop(); go(i + 1); toTour(); }
    else if (a === 'back') { stop(); go(i - 1); toTour(); }
    else if (a === 'restart') { stop(); go(0); }
    else if (a === 'play') { playing ? stop() : play(); }
    else if (a === 'fit') { wholeMap = !wholeMap; b.setAttribute('aria-pressed', wholeMap ? 'true' : 'false'); b.textContent = wholeMap ? 'Zoom to stop' : 'Whole map'; draw(steps[i]); }
    else if (b.dataset.tab) tab(b.dataset.tab);
  });
  ui.range.addEventListener('input', () => { stop(); go(+ui.range.value, true); });
  document.querySelectorAll('[data-level]').forEach(b => b.addEventListener('click', () => {
    level = b.dataset.level;
    try { localStorage.setItem('omninode-tutorial-level', level); } catch (e) { /* storage unavailable */ }
    document.querySelectorAll('[data-level]').forEach(x => x.setAttribute('aria-pressed', x.dataset.level === level ? 'true' : 'false'));
    narrate(steps[i]); stopsPane();
  }));
  document.querySelectorAll('[data-level]').forEach(x => x.setAttribute('aria-pressed', x.dataset.level === level ? 'true' : 'false'));
  document.addEventListener('keydown', e => {
    if (e.altKey || e.metaKey || e.ctrlKey) return;
    const t = e.target.tagName; if (t === 'INPUT' || t === 'SELECT' || t === 'TEXTAREA') return;
    if (e.key === 'Escape' && expanded) { setExpanded(false); e.preventDefault(); return; }
    if (e.key === 'ArrowRight') { stop(); go(i + 1); toTour(); e.preventDefault(); }
    if (e.key === 'ArrowLeft') { stop(); go(i - 1); toTour(); e.preventDefault(); }
  });

  /* ---------- start ---------- */
  const start = () => {
    fitText();
    applyPhone();
    const h = (location.hash || '').replace('#', '');
    let k = 0;
    if (h === 'end') k = steps.length - 1;
    else if (/^stop-\d+$/.test(h)) { const n = +h.slice(5), idx = stages.findIndex(s => s.n === n); if (idx >= 0) k = idx + 1; }
    go(k, true);
  };
  let rz = 0;
  window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { applyPhone(); draw(steps[i], true); }, 150); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(start, start); else start();
})();
