// Motore dei cartoni «io ti consiglio», versione 3.
// La storia (STORY) e i tempi (TIMING) arrivano da dati.js, generato da strumenti/cartone.py
// a partire da storia.json e, se ci sono, dalle voci ElevenLabs (i tempi seguono la voce vera).
// Richiede base.js e personaggi2.js. La pagina del singolo video definisce:
//   drawSet(t)          sfondo e arredi, in coordinate del mondo (vignetta 1080 di larghezza)
//   drawFront(t)        (facoltativo) oggetti davanti ai personaggi
//   LUMO_HOME {x,y}     da dove spunta Lumo;  LUMO_SPOT {x,y,s} dove si ferma a parlare
//   PROPS {chi: {hand:'l'|'r', draw(x,y,t,stato)}}  oggetti in mano (facoltativo)
const PX = 50, PY = 410, PW = 980, PH = 990, CX = 540, CY = 905, FLOOR = 1340;

// ---------- pose (personaggio rivolto a destra; per chi guarda a sinistra si specchiano) ----------
const POSES = {
  idle:    {armL: [-0.05, 0.2], armR: [0.05, 0.2], lean: 0, tilt: 0, shrug: 0},
  explain: {armL: [-0.05, 0.2], armR: [0.22, -0.06], lean: 0.02, tilt: 0.04, shrug: 0},
  point:   {armL: [-0.06, 0.18], armR: [0.34, -0.2], lean: 0.05, tilt: 0, shrug: 0},
  pointup: {armL: [-0.06, 0.18], armR: [0.16, -0.5], lean: -0.02, tilt: -0.06, shrug: 0},
  shout:   {armL: [-0.3, -0.36], armR: [0.3, -0.36], lean: -0.05, tilt: 0, shrug: 1},
  holdup:  {armL: [-0.22, 0.02], armR: [0.12, -0.44], lean: 0.06, tilt: 0.03, shrug: 0.4},
  shrug:   {armL: [-0.3, -0.08], armR: [0.3, -0.08], lean: 0, tilt: 0.08, shrug: 1},
  hips:    {armL: [-0.2, 0.04], armR: [0.2, 0.04], lean: -0.03, tilt: 0.05, shrug: 0},
  fist:    {armL: [-0.24, 0.02], armR: [0.24, -0.14], lean: 0.1, tilt: 0, shrug: 0.2},
  shock:   {armL: [-0.32, -0.3], armR: [0.32, -0.3], lean: -0.08, tilt: 0, shrug: 1},
  think:   {armL: [0.1, -0.04], armR: [0.05, -0.3], lean: 0, tilt: -0.08, shrug: 0},
  wave:    {armL: [-0.05, 0.2], armR: [0.2, -0.46], lean: 0, tilt: 0.06, shrug: 0},
  pointback: {armL: [-0.34, -0.22], armR: [0.06, 0.18], lean: -0.04, tilt: -0.05, shrug: 0}
};
const MOODS = {
  talk:    {eyes: 'dot', brows: 'up', mouth: 'talk', rest: 'smile'},
  shout:   {eyes: 'wide', brows: 'angry', mouth: 'shout', rest: 'grit'},
  calm:    {eyes: 'dot', brows: 'raise1', mouth: 'talk', rest: 'smirk'},
  worried: {eyes: 'wide', brows: 'worried', mouth: 'talk', rest: 'open'},
  happy:   {eyes: 'happy', brows: 'up', mouth: 'talk', rest: 'grin'}
};
const FACES = {
  listen:  {eyes: 'dot', brows: 'none', mouth: 'smile'},
  shock:   {eyes: 'wide', brows: 'up', mouth: 'o'},
  annoyed: {eyes: 'squint', brows: 'angry', mouth: 'flat'},
  smug:    {eyes: 'dot', brows: 'raise1', mouth: 'smirk'},
  bored:   {eyes: 'squint', brows: 'none', mouth: 'flat'},
  worried: {eyes: 'wide', brows: 'worried', mouth: 'wavy'},
  angry:   {eyes: 'wide', brows: 'angry', mouth: 'grit'},
  happy:   {eyes: 'happy', brows: 'up', mouth: 'grin'}
};
function mirror(p, dir) {
  if (dir > 0) return p;
  return {armL: [-p.armR[0], p.armR[1]], armR: [-p.armL[0], p.armL[1]], lean: -p.lean, tilt: -p.tilt, shrug: p.shrug};
}

const L = TIMING.lines, ST = STORY.lines;
const lineAt = (t) => { let i = -1; for (let k = 0; k < L.length; k++) if (t >= L[k].s - 0.12) i = k; return i; };
const envAt = (seg, t) => { if (!seg || !seg.env) return 0; const i = Math.floor((t - seg.s) * 30); return i >= 0 && i < seg.env.length ? seg.env[i] : 0; };
const speaking = (who, t) => { for (let k = 0; k < L.length; k++) if (ST[k].who === who && t >= L[k].s && t <= L[k].s + L[k].d) return k; return -1; };
const headOf = (who) => { const c = STORY.cast[who]; return c ? {x: c.x, y: FLOOR - c.h * 0.86} : {x: LUMO_SPOT.x, y: LUMO_SPOT.y}; };
const lumoT0 = (() => { for (let k = 0; k < ST.length; k++) if (ST[k].who === 'lumo') return L[k].s - 0.9; return 1e9; })();

// ---------- chiavi di posa per ogni personaggio, costruite dalla storia ----------
const KEYS = {};
Object.keys(STORY.cast).forEach(who => {
  const c = STORY.cast[who];
  const k0 = Object.assign({t: 0}, mirror(POSES[c.pose || 'idle'], c.dir), FACES[c.face || 'listen'], {look: [c.dir * 0.6, 0]});
  const keys = [k0];
  ST.forEach((ln, i) => {
    const t = Math.max(0.001, L[i].s - 0.14);
    let pose, face;
    if (ln.who === who) { pose = ln.pose || 'explain'; const m = MOODS[ln.mood || 'talk']; face = {eyes: m.eyes, brows: m.brows, mouth: m.rest}; }
    else { const o = (ln.others || {})[who] || {}; pose = o.pose || keys[keys.length - 1]._pose || 'idle'; face = FACES[o.face || 'listen']; }
    const tgt = ln.who === who ? null : (ln.who === 'lumo' ? LUMO_SPOT : headOf(ln.who));
    const look = tgt ? [clamp((tgt.x - c.x) / 300 + 0.5) * 2 - 1, ln.who === 'lumo' ? -0.8 : 0] : [c.dir * 0.6, 0];
    const k = Object.assign({t: t, d: ln.mood === 'shout' ? 0.2 : 0.32, _pose: pose}, mirror(POSES[pose], c.dir), face, {look: look});
    keys.push(k);
  });
  KEYS[who] = keys;
});

// ---------- telecamera automatica ----------
const CAM = [{t: 0, z: STORY.cam0 ? STORY.cam0.z : 1.12, x: STORY.cam0 ? STORY.cam0.x : CX, y: STORY.cam0 ? STORY.cam0.y : 930}];
ST.forEach((ln, i) => {
  const s = L[i].s - 0.1, h = headOf(ln.who);
  const mode = ln.cam || (ln.mood === 'shout' ? 'punch' : 'speaker');
  if (mode === 'wide') CAM.push({t: s, z: 1, x: CX, y: CY, d: 0.5});
  else if (mode === 'punch') CAM.push({t: s, z: 1.45, x: lerp(CX, h.x, 0.75), y: h.y + 70, d: 0.18});
  else if (mode === 'lumo') CAM.push({t: s, z: 1.3, x: lerp(CX, LUMO_SPOT.x, 0.6), y: LUMO_SPOT.y + 90, d: 0.5});
  else if (typeof mode === 'object') CAM.push(Object.assign({t: s, d: 0.45}, mode));
  else CAM.push({t: s, z: 1.2, x: lerp(CX, h.x, 0.5), y: h.y + 150, d: 0.5});
});
let cam = CAM[0];
const toScreen = (p) => ({x: (p.x - cam.x) * cam.z + CX, y: (p.y - cam.y) * cam.z + CY});
const heads = {};

// ---------- effetti ----------
function emote(kind, x, y, t, t0) {
  const a = t - t0; if (a < 0 || a > 1.6) return;
  const s = ebk(a / 0.25) * (a > 1.35 ? 1 - eo((a - 1.35) / 0.25) : 1); if (s <= 0) return;
  ctx.save(); ctx.translate(x, y - 20 * Math.sin(Math.min(1, a / 0.25) * Math.PI / 2)); ctx.scale(s, s);
  ctx.lineJoin = 'round'; ctx.strokeStyle = NAVY; ctx.lineWidth = 6;
  if (kind === '!' || kind === '?') { font(110, 700); ctx.fillStyle = YEL; ctx.textAlign = 'center'; ctx.strokeText(kind, 0, 0); ctx.fillText(kind, 0, 0); }
  if (kind === 'anger') { ctx.strokeStyle = '#E5484D'; ctx.lineWidth = 9; ctx.lineCap = 'round'; [[1, 1], [-1, 1], [1, -1], [-1, -1]].forEach(([sx, sy]) => { ctx.beginPath(); ctx.moveTo(sx * 10, sy * 34); ctx.quadraticCurveTo(sx * 12, sy * 12, sx * 34, sy * 10); ctx.stroke(); }); }
  if (kind === 'sweat') { [[0, 0], [46, 26]].forEach(([dx, dy], k) => { const o = ((t * 1.5 + k * 0.5) % 1); ctx.globalAlpha = 1 - o; ctx.fillStyle = '#8FD3FF'; ctx.lineWidth = 3; const xx = dx, yy = dy + o * 40; ctx.beginPath(); ctx.moveTo(xx, yy - 22); ctx.bezierCurveTo(xx + 16, yy, xx + 14, yy + 16, xx, yy + 16); ctx.bezierCurveTo(xx - 14, yy + 16, xx - 16, yy, xx, yy - 22); ctx.fill(); ctx.stroke(); }); }
  ctx.restore();
}
function sparkles(x, y, t, t0, n) {
  const a = t - t0; if (a < 0 || a > 1.2) return;
  for (let k = 0; k < (n || 10); k++) {
    const ang = k * 2.4, r = 60 + a * 340 * (0.6 + 0.4 * Math.sin(k * 3.3)), sz = 18 * (1 - a / 1.2);
    const px = x + Math.cos(ang) * r, py = y + Math.sin(ang) * r;
    ctx.save(); ctx.translate(px, py); ctx.rotate(a * 4 + k); ctx.fillStyle = k % 3 ? YEL : WH; ctx.beginPath();
    for (let j = 0; j < 8; j++) { const rr2 = j % 2 ? sz * 0.35 : sz; ctx.lineTo(Math.cos(j * Math.PI / 4) * rr2, Math.sin(j * Math.PI / 4) * rr2); }
    ctx.closePath(); ctx.fill(); ctx.restore();
  }
}

// ---------- fumetti (fanno anche da sottotitoli, perché molti guardano senza audio) ----------
function bubble(i, t) {
  const ln = ST[i], seg = L[i];
  const end = i + 1 < L.length ? L[i + 1].s + 0.25 : TIMING.end - 0.15;
  if (t < seg.s || t >= end) return;
  const shout = ln.mood === 'shout';
  const a = eo((t - seg.s) / 0.16), out = 1 - eo((t - (end - 0.14)) / 0.14);
  const size = shout ? 52 : 44, lh = size * 1.2, lines = wrap(ln.text, size, 700, ln.maxW || 560);
  font(size, 700);
  const w = Math.max(...lines.map(l => ctx.measureText(l).width)) + 66, h = lines.length * lh + 42;
  const hp = heads[ln.who] ? toScreen(heads[ln.who]) : {x: CX, y: PY + 500};
  const x = Math.max(PX + 26, Math.min(PX + PW - 26 - w, hp.x - w / 2));
  const y = Math.max(PY + 30, Math.min(PY + 560, hp.y - 70 - h));
  const tipX = lerp(x + w / 2, hp.x, 0.85), tipY = Math.max(y + h + 22, hp.y - 30);
  const baseX = Math.max(x + 54, Math.min(x + w - 54, lerp(x + w / 2, hp.x, 0.5)));
  ctx.save(); ctx.globalAlpha = a * out;
  const sc = lerp(0.55, 1, ebk((t - seg.s) / 0.3)) * (shout ? 1 + 0.025 * Math.sin(t * 38) : 1);
  ctx.translate(x + w / 2, y + h / 2); ctx.scale(sc, sc); ctx.translate(-(x + w / 2), -(y + h / 2));
  ctx.fillStyle = 'rgba(14,34,64,.2)'; rr(x + 8, y + 10, w, h, 36); ctx.fill();
  ctx.lineJoin = 'round'; ctx.lineWidth = 6; ctx.strokeStyle = NAVY; ctx.fillStyle = shout ? YEL : WH;
  ctx.beginPath(); ctx.moveTo(baseX - 24, y + h - 4); ctx.quadraticCurveTo(lerp(baseX, tipX, 0.4), lerp(y + h, tipY, 0.5), tipX, tipY); ctx.quadraticCurveTo(lerp(baseX, tipX, 0.6) + 10, lerp(y + h, tipY, 0.4), baseX + 24, y + h - 4); ctx.closePath(); ctx.fill(); ctx.stroke();
  if (shout) { ctx.beginPath(); const n = 26; for (let k = 0; k <= n; k++) { const an = k / n * Math.PI * 2, r = k % 2 ? 1 : 1.1; const px = x + w / 2 + Math.cos(an) * (w / 2 + 18) * r, py = y + h / 2 + Math.sin(an) * (h / 2 + 18) * r; k ? ctx.lineTo(px, py) : ctx.moveTo(px, py); } ctx.closePath(); ctx.fill(); ctx.stroke(); }
  else { rr(x, y, w, h, 36); ctx.fill(); ctx.stroke(); }
  ctx.beginPath(); ctx.moveTo(baseX - 18, y + h - 7); ctx.lineTo(baseX + 18, y + h - 7); ctx.lineTo(lerp(baseX, tipX, 0.2), lerp(y + h, tipY, 0.2)); ctx.closePath(); ctx.fill();
  const total = lines.join(' ').length;
  const shown = shout ? total : Math.ceil(total * clamp((t - seg.s + 0.05) / Math.max(0.35, seg.d * 0.6)));
  let left = shown;
  lines.forEach((l, k) => { const part = l.slice(0, Math.max(0, left)); left -= l.length + 1; txt(part, x + w / 2 - ctx.measureText(l).width / 2, y + 21 + size * 0.98 + k * lh, size, 700, NAVY, 'left'); });
  ctx.restore();
}

// ---------- Lumo ----------
function drawLumo(t) {
  if (t < lumoT0) return;
  const lt = t - lumoT0, s = LUMO_SPOT.s || 2.6;
  let x, y, sq = 1, sc;
  if (lt < 0.45) { const q = eo(lt / 0.45); x = lerp(LUMO_HOME.x, LUMO_SPOT.x, q); y = lerp(LUMO_HOME.y, LUMO_SPOT.y - 120, q); sq = lerp(1.4, 1.1, q); sc = lerp(0.35, 1, q); }
  else if (lt < 0.8) { const q = ei((lt - 0.45) / 0.35); x = LUMO_SPOT.x; y = lerp(LUMO_SPOT.y - 120, LUMO_SPOT.y, q); sq = lerp(1.1, 1.18, q); sc = 1; }
  else { const q = lt - 0.8; x = LUMO_SPOT.x; y = LUMO_SPOT.y + Math.sin(t * 3) * 7; sq = 1 - 0.2 * Math.exp(-q * 6) * Math.cos(q * 18); sc = 1; }
  const glow = clamp((lt - 0.3) / 0.4);
  if (glow > 0) { const g = ctx.createRadialGradient(x, y, 30, x, y, 480); g.addColorStop(0, 'rgba(255,197,49,' + (0.38 * glow) + ')'); g.addColorStop(1, 'rgba(255,197,49,0)'); ctx.fillStyle = g; ctx.fillRect(-500, 0, 2200, 2000); }
  rays(x, y, 28 * s * sc + 22, 24 * ebk((lt - 0.8) / 0.4), 7, 200, 340, 10, YEL, glow);
  sparkles(x, y, t, lumoT0 + 0.35, 12);
  const k = speaking('lumo', t), amp = k >= 0 ? envAt(L[k], t) : 0;
  let lastLumo = -1; ST.forEach((ln, i) => { if (ln.who === 'lumo') lastLumo = i; });
  const smug = lastLumo >= 0 && t > L[lastLumo].s + L[lastLumo].d + 0.2;
  mascot(x, y, s * sc, {fill: YEL, cap: WH, ink: NAVY, t: t, sq: sq, open: (Math.abs(((t + 0.4) % 3.2) - 3.1) < 0.07) ? 0.1 : 1,
    px: smug ? -2 : 0, py: 0, wink: smug, amp: k >= 0 ? amp : undefined,
    mouth: k >= 0 ? 'talk' : (smug ? 'smirk' : 'smile'), brows: (smug || k >= 0) ? [{dy: -1, tilt: 0}, {dy: -3.5, tilt: -1.6}] : null,
    arms: k >= 0 ? {l: [-16, 18], r: [16, -26 + 8 * Math.sin(t * 5), 'point', 0, -12]} : (smug ? {l: [-16, 18], r: [-4, 18]} : {l: [-22, -16], r: [22, -16]})});
  heads.lumo = {x: x, y: y - 30 * s};
}

// ---------- scheda finale ----------
function endCard(t) {
  const lt = t - TIMING.end;
  ctx.fillStyle = NAVY; ctx.fillRect(0, 0, W, H);
  ctx.save(); ctx.globalAlpha = 0.07 * clamp(lt / 0.6); ctx.fillStyle = YEL; ctx.translate(540, 650); ctx.rotate(lt * 0.3);
  for (let k = 0; k < 12; k++) { ctx.rotate(Math.PI / 6); ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-90, -900); ctx.lineTo(90, -900); ctx.closePath(); ctx.fill(); }
  ctx.restore();
  wire([0, 1, 2, 3, 4].map(k => eo((lt - 0.25 - k * 0.12) / 0.18)), t);
  const s = 5.0 * ebk((lt - 0.05) / 0.5), land = clamp((lt - 0.05) / 0.5);
  const sq = lt < 0.55 ? lerp(1.25, 1, land) : 1 - 0.12 * Math.max(0, Math.sin((lt - 0.55) * 14)) * Math.exp(-(lt - 0.55) * 5);
  const cta = TIMING.cta, talking = cta && t >= cta.s && t <= cta.s + cta.d;
  if (s > 0.2) {
    rays(540, 650, 28 * s + 26, 38 * ebk((lt - 0.5) / 0.4), 7, 200, 340, 13, YEL, clamp((lt - 0.5) / 0.2));
    const point = lt > 1.4;
    mascot(540, 650 + 8 * Math.sin(t * 2.6), s, {fill: YEL, cap: WH, ink: NAVY, t: t, sq: sq, open: (Math.abs(((lt + 0.3) % 3.0) - 2.9) < 0.07) ? 0.1 : 1,
      px: point ? -0.6 : 0, py: point ? 2.5 : -1, wink: !talking && lt > 1.0 && Math.abs(((lt) % 4) - 3.6) < 0.25,
      mouth: talking ? 'talk' : 'smile', amp: talking ? envAt(cta, t) : undefined, brows: [{dy: -1, tilt: 0}, {dy: -3, tilt: -1.4}],
      arms: point ? {l: [-16, 18], r: [18, lerp(-10, 30, eo((lt - 1.4) / 0.3)), 'point', 4, 12]} : {l: [-18, 14], r: [18, -14]}});
  }
  const line = (ws, y, col, t0) => { font(70, 700); const total = ws.map(w2 => ctx.measureText(w2 + ' ').width).reduce((a, b) => a + b, 0); const z = total > 900 ? 900 / total : 1; let xx = 540 - total * z / 2; ws.forEach((w2, k) => { const a = ebk((lt - t0 - k * 0.09) / 0.3); const ww = ctx.measureText(w2).width * z; if (a > 0) { ctx.save(); ctx.translate(xx + ww / 2, y); ctx.scale(a * z, a * z); txt(w2, -ww / z / 2, 0, 70, 700, col, 'left', clamp(a)); ctx.restore(); } xx += ctx.measureText(w2 + ' ').width * z; }); };
  line(STORY.endq[0], 1000, WH, 0.5); line(STORY.endq[1], 1084, YEL, 0.85);
  const p = eo((lt - 1.25) / 0.5);
  if (p > 0) {
    ctx.save(); ctx.translate(-(1 - p) * 1080, 0);
    ctx.fillStyle = YEL; ctx.fillRect(0, 1145, W, 300);
    // fascia finale: di base la bolletta; per gli altri servizi la storia può dare cta.band = [riga1, riga2]
    const band = (STORY.cta && STORY.cta.band) || ['Mandaci la foto della bolletta', 'su WhatsApp, te la guardiamo gratis.'];
    txt(band[0], 84, 1218, fit(band[0], 48, 700, 856), 700, NAVY);
    txt(band[1], 84, 1278, fit(band[1], 48, 700, 856), 500, NAVY);
    const pulse = 1 + 0.035 * Math.max(0, Math.sin((lt - 2) * 4));
    ctx.save(); ctx.translate(84, 1394); ctx.scale(pulse, pulse); txt('+39 375 504 9079', 0, 0, fit('+39 375 504 9079', 92, 700, 820), 700, NAVY); ctx.restore();
    ctx.restore();
  }
  logo(84, 1505, 40, WH, eo((lt - 0.4) / 0.4));
}

// ---------- fotogramma ----------
window.render = function (t) {
  for (const k in heads) delete heads[k];
  ctx.globalAlpha = 1; ctx.fillStyle = NAVY; ctx.fillRect(0, 0, W, H);
  if (t >= TIMING.end) { endCard(t); return; }
  // titolo-gancio: leggibile già nel primo fotogramma
  const z1 = Math.min(fit(STORY.title[0], 68, 700, 912), fit(STORY.title[1], 68, 700, 912));
  txt(STORY.title[0], 84, 318, z1, 700, WH);
  const tq = clamp((t - 0.05) / 0.35);
  ctx.save(); ctx.translate(84, 392); ctx.scale(lerp(0.92, 1, ebk(tq)), lerp(0.92, 1, ebk(tq))); txt(STORY.title[1], 0, 0, z1, 700, YEL); ctx.restore();

  cam = camAt(CAM, t);
  const drift = {x: Math.sin(t * 0.7) * 6, y: Math.cos(t * 0.55) * 5};
  const i = lineAt(t), ln = i >= 0 ? ST[i] : null;
  const fx = ln ? (ln.fx || (ln.mood === 'shout' ? ['shake', 'speed'] : [])) : [];
  const since = i >= 0 ? t - L[i].s : 9;
  const shake = fx.includes('shake') && since > 0 && since < 0.3 ? Math.sin(t * 90) * 9 * (1 - since / 0.3) : 0;
  ctx.save();
  ctx.beginPath(); ctx.rect(PX, PY, PW, PH); ctx.clip();
  ctx.translate(CX + shake + drift.x, CY + drift.y); ctx.scale(cam.z, cam.z); ctx.translate(-cam.x, -cam.y);
  drawSet(t);
  if (fx.includes('speed') && since > -0.1 && since < 1.1) { const h = headOf(ln.who); speedLines(h.x, h.y + 60, t, 1 - eo((since - 0.8) / 0.3)); }
  // personaggi: prima i più lontani (y uguale: ordine della storia)
  Object.keys(STORY.cast).forEach(who => {
    const c = STORY.cast[who];
    const f = track(KEYS[who], t); f.kind = c.kind || who;
    const k = speaking(who, t);
    if (k >= 0) { const amp = envAt(L[k], t); f.amp = amp; f.mouth = MOODS[ST[k].mood || 'talk'].mouth; f.tilt = (f.tilt || 0) + amp * 0.05 * Math.sin(t * 7); f.jump = (f.jump || 0) + (ST[k].mood === 'shout' ? amp * 8 : 0); }
    if (Math.abs(((t + c.x * 0.003) % 3.3) - 3.2) < 0.07 && (f.eyes === 'dot' || f.eyes === 'wide')) f.eyes = 'closed';
    if (c.walk && t < c.walk.until) { f.walk = t * 9; const q = eio(t / c.walk.until); c._x = lerp(c.walk.from, c.x, q); } else c._x = c.x;
    const pr = (typeof PROPS !== 'undefined') && PROPS[who];
    if (pr && (!pr.from || t >= pr.from)) f[pr.hand === 'l' ? 'holdL' : 'holdR'] = (hx, hy) => pr.draw(hx, hy, t, f);
    person(c._x, FLOOR, c.h, f, t, heads);
  });
  drawLumo(t);
  if (typeof drawFront === 'function') drawFront(t);
  // reazioni sopra la testa di chi ascolta
  ST.forEach((l2, j) => { Object.entries(l2.others || {}).forEach(([who, o]) => { if (o.emote && heads[who]) emote(o.emote, heads[who].x + 70 * STORY.cast[who].dir * -1, heads[who].y - 30, t, L[j].s + 0.15); }); });
  ctx.restore();
  ctx.strokeStyle = YEL; ctx.lineWidth = 8; rr(PX, PY, PW, PH, 4); ctx.stroke();
  // didascalia del luogo
  if (STORY.caption) { const p = 1 - eo((t - 2.4) / 0.3); if (p > 0) { font(38, 700); const w = ctx.measureText(STORY.caption).width + 44; ctx.save(); ctx.globalAlpha = p; ctx.fillStyle = YEL; ctx.fillRect(PX + 18, PY + PH - 82, w, 64); ctx.strokeStyle = NAVY; ctx.lineWidth = 5; ctx.strokeRect(PX + 18, PY + PH - 82, w, 64); txt(STORY.caption, PX + 40, PY + PH - 36, 38, 700, NAVY); ctx.restore(); } }
  for (let k = 0; k < ST.length; k++) bubble(k, t);
  logo(84, 1462, 36, WH);
  // chiusura a iride su Lumo prima della scheda finale
  const ir = clamp((t - (TIMING.end - 0.45)) / 0.45);
  if (ir > 0) {
    const c = heads.lumo ? toScreen(heads.lumo) : {x: CX, y: CY};
    const R = lerp(1400, 0, eio(ir));
    ctx.save(); ctx.fillStyle = NAVY; ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.arc(c.x, c.y + 60, Math.max(1, R), 0, 7, true); ctx.fill('evenodd'); ctx.restore();
  }
};
