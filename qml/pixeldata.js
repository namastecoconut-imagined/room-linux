.pragma library
// The pixel display's pictures, drawn dot by dot: clock faces, art loops, timers, effects (from pixelcontrol.html).
// Every frame is N*N*4 bytes (RGBA). Used by the Pixel screen's preview and tiles.
var N = 32;
function blank() { var p = new Uint8ClampedArray(N * N * 4); for (var i = 3; i < p.length; i += 4) p[i] = 255; return p; }
function hex(c) { return [1, 3, 5].map(function (i) { return parseInt(c.substr(i, 2), 16); }); }
var palette = ["#ffffff", "#ff4d2e", "#ff9f1c", "#ffd23f", "#3ddc84", "#2ec4ff", "#3a5bff", "#9b5de5", "#ff5ea8", "#8a8f93", "#000000"];
var DIGITS = { 0: "111101101101111", 1: "010110010010111", 2: "111001111100111", 3: "111001111001111", 4: "101101111001001", 5: "111100111001111", 6: "111100111101111", 7: "111001001001001", 8: "111101111101111", 9: "111101111001111", ":": "000010000010000" };
var FACES = [["stack", "Stack"], ["tiny", "Tiny"], ["corner", "Corner"], ["orbit", "Orbit"], ["dots", "Dots"], ["moons", "Moons"], ["grid", "Grid"], ["row", "Row"], ["fill", "Fill"], ["frame", "Frame"], ["duo", "Duo"], ["offset", "Offset"]];
var FACE_NAMES = {}; FACES.forEach(function (f) { FACE_NAMES[f[0]] = f[1]; });
var shade = (c, k) => c.map(v => Math.round(v * k));
var TAU = Math.PI * 2, frac = v => v - Math.floor(v), rnd1 = n => { const v = Math.sin(n * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
var near = (d, w) => Math.max(0, 1 - Math.abs(d) / w);
function pen(p) {
  const put = (x, y, c) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && y >= 0 && x < N && y < N) p.set([c[0], c[1], c[2], 255], (y * N + x) * 4); };
  const glyph = (ch, x0, y0, s, c) => { const g = DIGITS[ch]; for (let r = 0; r < 5; r++) for (let k = 0; k < 3; k++) if (g[r * 3 + k] === "1") for (let a = 0; a < s; a++) for (let b = 0; b < s; b++) put(x0 + k * s + b, y0 + r * s + a, c); };
  const width = (str, s) => str.length * 3 * s + (str.length - 1) * s;
  const at = (str, x, y0, s, c) => { for (const ch of str) { glyph(ch, x, y0, s, c); x += 4 * s; } };
  const word = (str, y0, s, c, xa = 0, xb = N) => at(str, xa + ((xb - xa - width(str, s)) >> 1), y0, s, c);
  const stroke = (x0, y0, x1, y1, c) => { const n = Math.ceil(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0))) || 1; for (let i = 0; i <= n; i++) put(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, c); };
  return { put, glyph, width, at, word, stroke };
}
// the seconds dot: once round the outer edge a minute, from top centre
function edgeDot(put, sec, col) {
  var e = N - 1, k = Math.round(sec / 60 * 4 * e + e / 2) % (4 * e), side = Math.floor(k / e), r = k % e;
  put(side === 0 ? r : side === 1 ? e : side === 2 ? e - r : 0, side === 0 ? 0 : side === 1 ? r : side === 2 ? e : e - r, col);
}
function clockFrame(face, d, o) {
  if (NEWFACES[face]) {                           // the faces added on the Surface (below)
    var q = blank(); NEWFACES[face](q, d, o);
    if (o.secs) edgeDot(pen(q).put, d.getSeconds(), o.scol || o.col);
    return q;
  }
  const p = blank(), col = o.col, mid2 = shade(col, 0.6), dim = shade(col, 0.3), faint = shade(col, 0.14), { put, at, word, stroke } = pen(p);
  let h = d.getHours(); const m = d.getMinutes(); if (!o.h24) h = h % 12 || 12;
  const secs = o.secs, ACCENT = [215, 25, 33];
  // two colours (o.mcol, o.scol: the minutes' and the seconds'), or each face's own tones when they aren't set
  const MC = o.mcol, SC = o.scol;
  const hh = String(h).padStart(2, "0"), mm = String(m).padStart(2, "0"), c0 = (N - 1) / 2, flat = N >= 20 ? hh + ":" + mm : hh + mm;
  const polar = (a, r) => [c0 + Math.sin(a) * r, c0 - Math.cos(a) * r];
  if (face === "stack") {
    const s = Math.max(1, Math.floor((N - 2) / 11)), y0 = (N - 11 * s) >> 1;
    word(hh, y0, s, col); word(mm, y0 + 6 * s, s, MC || mid2);
  } else if (face === "tiny") {
    const s = Math.max(1, Math.floor(N / 20));
    const x0 = (N - pen(p).width(flat, s)) >> 1, y0 = (N - 5 * s) >> 1, hx = flat.length > 4 ? hh + ":" : hh;
    at(hx, x0, y0, s, col); at(mm, x0 + hx.length * 4 * s, y0, s, MC || col);
    const len = Math.round(m / 59 * (N - 4)); for (let x = 0; x < N - 4; x++) put(2 + x, N - 2, x < len ? (MC || col) : faint);
  } else if (face === "corner") {
    const s = Math.max(1, Math.floor(N / 24)), e = Math.max(1, N >> 4);
    const hx = flat.length > 4 ? hh + ":" : hh;
    at(hx, e + 1, N - e - 1 - 5 * s, s, col); at(mm, e + 1 + hx.length * 4 * s, N - e - 1 - 5 * s, s, MC || col);
    put(N - e - 2, e + 1, col);
  } else if (face === "orbit") {
    const R = N / 2 - 2, s = Math.max(1, Math.floor(N / 20));
    for (let k = 0; k < 12; k++) put(...polar(k * Math.PI / 6, R), faint);
    const [mx, my] = polar(m * Math.PI / 30, R), b = N >= 32 ? 1 : 0;
    for (let a = -b; a <= b; a++) for (let q = -b; q <= b; q++) if (Math.abs(a) + Math.abs(q) <= 1) put(mx + a, my + q, MC || col);
    word(hh, (N - 5 * s) >> 1, s, col);
  } else if (face === "dots") {                 // sixty dots, one per minute, under the hour
    const pitch = Math.max(1, Math.floor((N - 2) / 10)), size = Math.max(1, pitch >> 1), gx = (N - (9 * pitch + size)) >> 1, s = Math.max(1, Math.floor(N / 32));
    const top = Math.max(1, (N - (5 * s + 2 * s + 1 + 5 * pitch + size)) >> 1), gy = top + 5 * s + 2 * s + 1;
    word(hh, top, s, col);
    for (let k = 0; k < 60; k++) for (let a = 0; a < size; a++) for (let q = 0; q < size; q++) put(gx + (k % 10) * pitch + q, gy + Math.floor(k / 10) * pitch + a, k < m ? (MC || col) : faint);
  }
  if (o.secs) {                 // one dot that goes round once a minute
    const sec = d.getSeconds();
    if (face === "orbit") put(...polar(sec * Math.PI / 30, N / 2 - 2), SC || mid2);
    else edgeDot(put, sec, SC || col);
  }
  return p;
}
var lat = function (x, y, g) { return x % g.p === g.o && y % g.p === g.o; };
var ART = [
  ["ripple", "Ripple", (x, y, t, g) => g.r > 1.05 ? 0 : Math.max(0, (Math.sin(g.r * 11 - TAU * t) - 0.55) / 0.45) * (1 - g.r * 0.55)],
  ["breathe", "Breathe", (x, y, t, g) => Math.max(near((g.r - (0.3 + 0.32 * (0.5 - 0.5 * Math.cos(TAU * t)))) * g.h, 1.1), g.r * g.h < 1 ? 1 : 0)],
  ["orbits", "Orbits", (x, y, t, g) => { let v = 0; for (let k = 0; k < 4; k++) { const R = (0.24 + k * 0.2) * g.h, a = TAU * (t * (4 - k) + k * 0.23); v = Math.max(v, near(Math.hypot(x - g.c - Math.sin(a) * R, y - g.c + Math.cos(a) * R), 1.4), near(g.r * g.h - R, 0.6) * 0.1); } return v; }],
  ["spiral", "Spiral", (x, y, t, g) => g.r > 1 ? 0 : Math.max(0, (Math.sin(g.a * 2 + g.r * 9 - TAU * t) - 0.72) / 0.28) * (0.35 + 0.65 * g.r)],
  ["rain", "Rain", (x, y, t, g) => { if (rnd1(x) > 0.55) return 0; const sp = 1 + Math.floor(rnd1(x + 50) * 2), head = ((t * sp + rnd1(x + 9)) % 1) * (g.n + 9) - 2, d = head - y; return d >= 0 && d < 7 ? 1 - d / 7 : 0; }],
  ["lattice", "Lattice", (x, y, t, g) => (x % g.p !== g.o || y % g.p !== g.o) ? 0 : 0.1 + 0.9 * Math.pow(Math.max(0, Math.sin(TAU * (t - (x + y) / (2 * g.n)))), 2)],
  ["stars", "Stars", (x, y, t, g) => { const k = rnd1(x * 57 + y * 131); return k > 0.045 ? 0 : Math.pow(0.5 + 0.5 * Math.sin(TAU * (t * (1 + Math.floor(rnd1(k * 999) * 2)) + rnd1(x + y * 7))), 3); }],
  ["blobs", "Blobs", (x, y, t, g) => { let f = 0; for (let k = 0; k < 3; k++) { const bx = Math.sin(TAU * (t * (k + 1) + k * 0.31)) * 0.5, by = Math.cos(TAU * (t * (3 - k) + k * 0.17)) * 0.5; f += 0.07 / ((g.u - bx) ** 2 + (g.v - by) ** 2 + 0.002); } return f > 1 ? 1 : f > 0.72 ? 0.28 : 0; }],
  ["tunnel", "Tunnel", (x, y, t, g) => { const d = Math.max(Math.abs(g.u), Math.abs(g.v)); return d > 1 ? 0 : Math.max(0, (Math.sin(d * 10 - TAU * t) - 0.7) / 0.3) * (0.25 + 0.75 * d); }],
  ["bounce", "Bounce", (x, y, t, g) => { let v = y === g.n - 1 ? 0.14 : 0; for (let k = 0; k < 5; k++) v = Math.max(v, near(Math.hypot(x - (k + 0.5) * g.n / 5, y - (g.n - 3 - Math.abs(Math.sin(Math.PI * (t * (1 + k % 2) + k * 0.19))) * (g.n - 6) * (0.55 + 0.09 * k))), 1.5)); return v; }],
  ["trace", "Trace", (x, y, t, g) => { let v = 0; for (let k = 0; k < 26; k++) { const q = t - k * 0.006; v = Math.max(v, near(Math.hypot(g.u - Math.sin(TAU * 2 * q) * 0.8, g.v - Math.sin(TAU * 3 * q + 0.5) * 0.8) * g.h, 1.2) * (1 - k / 26)); } return v; }],
  ["diamonds", "Diamonds", (x, y, t, g) => { const d = Math.abs(g.u) + Math.abs(g.v); return Math.max(0, (Math.sin(d * 8 - TAU * t) - 0.68) / 0.32) * (1 - d * 0.35); }],
  ["petals", "Petals", (x, y, t, g) => g.r > 1.05 ? 0 : Math.max(near((g.r - 0.9 * Math.abs(Math.cos(2 * g.a + TAU * t))) * g.h, 1.1), g.r * g.h < 1.2 ? 1 : 0)],
  ["loader", "Loader", (x, y, t, g) => { let v = 0; for (let k = 0; k < 10; k++) { const a = k * TAU / 10; v = Math.max(v, near(Math.hypot(g.u - Math.sin(a) * 0.62, g.v + Math.cos(a) * 0.62) * g.h, Math.max(1.2, g.n / 22)) * (0.1 + 0.9 * Math.pow(1 - frac(t - k / 10), 3))); } return v; }],
  ["heart", "Heart", (x, y, t, g) => { const beat = Math.pow(Math.max(0, Math.sin(TAU * t)), 10) + 0.6 * Math.pow(Math.max(0, Math.sin(TAU * (t - 0.17))), 10), s = 0.5 * (1 + 0.16 * beat), X = g.u / s, Y = -(g.v - 0.06) / s, f = Math.pow(X * X + Y * Y - 1, 3) - X * X * Y * Y * Y; return f < 0 ? 1 : f < 0.35 ? 0.16 * beat : 0; }],
  ["snow", "Snow", (x, y, t, g) => { let v = 0; for (let k = 0; k < 22; k++) { const sp = 1 + (k % 2), fy = frac(t * sp + rnd1(k + 3)) * (g.n + 2) - 1, fx = rnd1(k) * g.n + Math.sin(TAU * (t * sp + rnd1(k + 5))) * 1.4; v = Math.max(v, near(Math.hypot(x - fx, y - fy), 0.95) * (0.45 + 0.55 * rnd1(k + 7))); } return v; }],
  // lattice pieces and orbits, added on the Surface
  ["drift", "Drift", function (x, y, t, g) { if (!lat(x, y, g)) return 0; var dx = g.u - 0.62 * Math.sin(TAU * t), dy = g.v - 0.62 * Math.sin(TAU * 2 * t + 0.6); return 0.08 + 0.92 * Math.exp(-(dx * dx + dy * dy) / 0.16); }],
  ["pond", "Pond", function (x, y, t, g) { if (!lat(x, y, g)) return 0; return 0.07 + 0.93 * Math.pow(Math.max(0, Math.sin(g.r * 7 - TAU * t)), 3) * (1 - g.r * 0.35); }],
  ["bloom", "Bloom", function (x, y, t, g) { var cx = Math.round((x - g.o) / g.p) * g.p + g.o, cy = Math.round((y - g.o) / g.p) * g.p + g.o, dd = Math.abs(x - cx) + Math.abs(y - cy); if (dd > 1) return 0;
    var w = 0.5 + 0.5 * Math.sin(TAU * (t - Math.hypot(cx - g.c, cy - g.c) / g.n)); return dd === 0 ? 0.2 + 0.8 * w : w > 0.6 ? (w - 0.6) / 0.4 * 0.8 : 0; }],
  ["twinkle", "Twinkle", function (x, y, t, g) { if (!lat(x, y, g)) return 0; var k = rnd1(x * 7 + y * 13); return 0.06 + 0.94 * Math.pow(0.5 + 0.5 * Math.sin(TAU * (t * (1 + Math.floor(rnd1(k * 91) * 2)) + k)), 5); }],
  ["sway", "Sway", function (x, y, t, g) { if (y % g.p !== g.o) return 0; var s = Math.sin(TAU * (t + y / g.n)), off = Math.round(1.5 * s); return (((x - off) % g.p) + g.p) % g.p === g.o ? 0.3 + 0.7 * (0.5 + 0.5 * s) : 0; }],
  ["cascade", "Cascade", function (x, y, t, g) { if (!lat(x, y, g)) return 0; var col = (x - g.o) / g.p, row = (y - g.o) / g.p, rows = g.n / g.p, sp = 1 + Math.floor(rnd1(col + 40) * 2);
    var head = frac(t * sp + rnd1(col + 3)) * (rows + 4) - 1, d = head - row; return d >= 0 && d < 4 ? Math.max(0.08, 1 - d / 4) : 0.08; }],
  ["satellites", "Satellites", function (x, y, t, g) { var v = 0, k, a, px, py;      // Orbit, moving: two dots on two rings, opposite ways
    for (k = 0; k < 12; k++) { a = TAU * k / 12; if (Math.round(g.c + Math.sin(a) * 14) === x && Math.round(g.c - Math.cos(a) * 14) === y) v = 0.16; if (Math.round(g.c + Math.sin(a) * 8) === x && Math.round(g.c - Math.cos(a) * 8) === y) v = 0.16; }
    if (Math.abs(x - g.c) < 1 && Math.abs(y - g.c) < 1) v = 0.3;
    a = TAU * t; px = Math.round(g.c + Math.sin(a) * 14); py = Math.round(g.c - Math.cos(a) * 14); if (Math.abs(x - px) + Math.abs(y - py) <= 1) v = 1;
    a = -TAU * 2 * t + 2; px = Math.round(g.c + Math.sin(a) * 8); py = Math.round(g.c - Math.cos(a) * 8); if (Math.abs(x - px) + Math.abs(y - py) <= 1) v = Math.max(v, 0.6);
    return v; }],
  ["comet", "Comet", function (x, y, t, g) { var v = lat(x, y, g) ? 0.07 : 0, lag = frac((TAU * t - Math.atan2(g.u, -g.v)) / TAU);
    if (Math.abs(g.r * g.h - 12.5) < 0.8) v = Math.max(v, lag < 0.6 ? Math.pow(1 - lag / 0.6, 2.2) : 0); return Math.max(v, near(Math.hypot(x - g.c - Math.sin(TAU * t) * 12.5, y - g.c + Math.cos(TAU * t) * 12.5), 1.7)); }]
];
var ART_NAMES = {}, ART_FRAMES = 48; ART.forEach(function (a) { ART_NAMES[a[0]] = a[1]; });
function artFrame(id, t, col) {
  const fn = (ART.find(a => a[0] === id) || ART.find(a => a[0] === "lattice"))[2], p = new Uint8ClampedArray(N * N * 4), c = (N - 1) / 2, hN = N / 2, pitch = N >= 32 ? 4 : 3;
  const g = { n: N, c, h: hN, p: pitch, o: pitch >> 1, u: 0, v: 0, r: 0, a: 0 };
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    g.u = (x - c) / hN; g.v = (y - c) / hN; g.r = Math.hypot(g.u, g.v); g.a = Math.atan2(g.v, g.u);
    const k = Math.max(0, Math.min(1, fn(x, y, t, g))), i = (y * N + x) * 4;
    p[i] = col[0] * k; p[i + 1] = col[1] * k; p[i + 2] = col[2] * k; p[i + 3] = 255;
  }
  return p;
}
var mmss = s => [String(Math.min(99, Math.floor(s / 60))).padStart(2, "0"), String(s % 60).padStart(2, "0")];
function timerFrame(kind, secs, total, col) {
  const p = blank(), { put, word } = pen(p), [mm, ss] = mmss(secs);
  const s = Math.max(1, Math.floor((N - 4) / 11)), y0 = Math.max(0, ((N - 11 * s) >> 1) - 1), ly = N - 2, span = N - 4;
  word(mm, y0, s, col); word(ss, y0 + 6 * s, s, shade(col, 0.6));
  if (kind === "cd") { const len = total ? Math.round(secs / total * span) : 0; for (let x = 0; x < span; x++) put(2 + x, ly, x < len ? col : shade(col, 0.14)); }
  else put(2 + Math.round((secs % 60) / 59 * (span - 1)), ly, col);
  return p;
}
function scoreFrame(a, b, col) {
  const p = blank(), { put, word, width } = pen(p), half = N >> 1;
  [[String(a), 0, half - 1], [String(b), half + 1, N]].forEach(([str, xa, xb]) => { let s = 1; while (width(str, s + 1) <= xb - xa - 2 && 5 * (s + 1) <= N - 4) s++; word(str, (N - 5 * s) >> 1, s, col, xa, xb); });
  for (let y = N >> 2; y < N - (N >> 2); y += 2) put(half - (N % 2 ? 0 : 0.5), y, shade(col, 0.3));
  return p;
}
function solid(col, dim) { var p = new Uint8ClampedArray(N * N * 4), k = dim === undefined ? 1 : dim; for (var i = 0; i < N * N; i++) p.set([col[0] * k, col[1] * k, col[2] * k, 255], i * 4); return p; }
var EFFECTS = [[0, "Gradient sweep"], [3, "Vertical sweep"], [4, "Diagonal sweep"], [5, "Stripes"], [1, "Sparkle"], [2, "Starfield"], [6, "Noise"]];
function effectFrame(style, cols, f) {
  var F = 24, seed = 7 + f * 131, p = new Uint8ClampedArray(N * N * 4);
  var rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  var lerp = function (a, b, t) { return a.map(function (v, k) { return Math.round(v + (b[k] - v) * t); }); };
  var at = function (t) { t = ((t % 1) + 1) % 1; var s = t * cols.length, i = Math.floor(s); return lerp(cols[i], cols[(i + 1) % cols.length], s - i); };
  for (var y = 0; y < N; y++) for (var x = 0; x < N; x++) {
    var c;
    if (style === 0) c = at(x / N + f / F);
    else if (style === 3) c = at(y / N + f / F);
    else if (style === 4) c = at((x + y) / (2 * N) + f / F);
    else if (style === 5) c = ((x + y + f) % 6 < 2) ? at((x - y) / N + f / F) : [0, 0, 0];
    else if (style === 1) c = rnd() < .08 ? cols[(rnd() * cols.length) | 0] : [0, 0, 0];
    else if (style === 2) c = rnd() < .05 ? [255, 255, 255] : at(f / F).map(function (v) { return Math.round(v * .35); });
    else c = cols[(rnd() * cols.length) | 0];
    p.set([c[0], c[1], c[2], 255], (y * N + x) * 4);
  }
  return p;
}

var F57 = { A: "01110100011000111111100011000110001", B: "11110100011000111110100011000111110", C: "01110100011000010000100001000101110", E: "11111100001000011110100001000011111", G: "01110100011000010111100011000101110", H: "10001100011000111111100011000110001", I: "01110001000010000100001000010001110", K: "10001100101010011000101001001010001", L: "10000100001000010000100001000011111", N: "10001110011010110011100011000110001", O: "01110100011000110001100011000101110", R: "11110100011000111110101001001010001", S: "01111100001000001110000010000111110", T: "11111001000010000100001000010000100", Y: "10001100010101000100001000010000100",
  0: "01110100011001110101110011000101110", 1: "00100011000010000100001000010001110", 2: "01110100010000100010001000100011111", 3: "11111000100010000010000011000101110", 4: "00010001100101010010111110001000010", 5: "11111100001111000001000011000101110", 6: "00110010001000011110100011000101110", 7: "11111000010001000100010000100001000", 8: "01110100011000101110100011000101110", 9: "01110100011000101111000010001001100", ":": "00000001000000000000000000010000000", " ": "00000000000000000000000000000000000" };
// a message in 5 by 7 dot letters, twice their size, `off` dots along its scroll
function textFrame(str, off, fg, bg) {
  var p = solid(bg), s = 2, x0 = N - off, y0 = (N - 7 * s) >> 1;
  for (var n = 0; n < str.length; n++) {
    var gl = F57[str[n]] || F57[" "];
    for (var r = 0; r < 7; r++) for (var c = 0; c < 5; c++) if (gl[r * 5 + c] === "1") for (var a = 0; a < s; a++) for (var b = 0; b < s; b++) {
      var x = x0 + c * s + b, y = y0 + r * s + a; if (x >= 0 && x < N) p.set([fg[0], fg[1], fg[2], 255], (y * N + x) * 4);
    }
    x0 += 6 * s;
  }
  return p;
}

// ---- clock faces added on the Surface (p: the frame to draw on, d: the time, o: { col, h24, secs })
function gTwo(v) { return (v < 10 ? "0" : "") + v; }
function gHM(d, o) { var h = d.getHours(); if (!o.h24) h = h % 12 || 12; return [gTwo(h), gTwo(d.getMinutes())]; }
function gDigit(put, ch, x0, y0, c, step, size) {           // a 3 × 5 digit, its dots `step` apart (each `size` square)
  var gl = DIGITS[ch]; size = size || 1;
  for (var r = 0; r < 5; r++) for (var k = 0; k < 3; k++) if (gl[r * 3 + k] === "1")
    for (var a = 0; a < size; a++) for (var b = 0; b < size; b++) put(x0 + k * step + a, y0 + r * step + b, c);
}
function gLat(put, col, skip) { for (var y = 2; y < N; y += 4) for (var x = 2; x < N; x += 4) if (!skip || !skip(x, y)) put(x, y, shade(col, 0.2)); }
var NEWFACES = {
  moons: function (p, d, o) {              // no digits: the hour on the inner orbit, the minute on the outer
    var w = pen(p), c0 = (N - 1) / 2, col = o.col, faint = shade(col, 0.14), m = d.getMinutes(), k;
    var polar = function (a, r) { return [c0 + Math.sin(a) * r, c0 - Math.cos(a) * r]; };
    var dot = function (q, c) { for (var a = -1; a <= 1; a++) for (var b = -1; b <= 1; b++) if (Math.abs(a) + Math.abs(b) <= 1) w.put(q[0] + a, q[1] + b, c); };
    for (k = 0; k < 12; k++) { w.put.apply(null, polar(k * Math.PI / 6, 14).concat([faint])); w.put.apply(null, polar(k * Math.PI / 6, 8).concat([faint])); }
    w.put(c0 - 0.5, c0 - 0.5, shade(col, 0.3)); w.put(c0 + 0.5, c0 - 0.5, shade(col, 0.3)); w.put(c0 - 0.5, c0 + 0.5, shade(col, 0.3)); w.put(c0 + 0.5, c0 + 0.5, shade(col, 0.3));
    dot(polar(m * Math.PI / 30, 14), o.mcol || shade(col, 0.6)); dot(polar(((d.getHours() % 12) + m / 60) * Math.PI / 6, 8), col);
  },
  // ---- more in the Grid's language (29 Nov): its lattice (every 4th dot), digits written on every 2nd dot
  row: function (p, d, o) {            // the time on one line, hours full, minutes in the second tone
    var put = pen(p).put, t = gHM(d, o);
    gLat(put, o.col, function (x, y) { return y > 8 && y < 24; });
    gDigit(put, t[0][0], 2, 12, o.col, 2); gDigit(put, t[0][1], 9, 12, o.col, 2);
    gDigit(put, t[1][0], 18, 12, (o.mcol || shade(o.col, 0.6)), 2); gDigit(put, t[1][1], 25, 12, (o.mcol || shade(o.col, 0.6)), 2);
  },
  fill: function (p, d, o) {           // the hour in the middle; the lattice fills, one dot a minute
    var put = pen(p).put, t = gHM(d, o), m = d.getMinutes(), n = 0, want = Math.round(m * 56 / 60);
    for (var y = 2; y < N; y += 4) for (var x = 2; x < N; x += 4) {
      if (x > 8 && x < 24 && y > 10 && y < 21) continue;
      put(x, y, n < want ? (o.mcol ? shade(o.mcol, n === want - 1 ? 1 : 0.6) : shade(o.col, n === want - 1 ? 1 : 0.55)) : shade(o.col, 0.2)); n++;
    }
    gDigit(put, t[0][0], 10, 11, o.col, 2); gDigit(put, t[0][1], 18, 11, o.col, 2);
  },
  frame: function (p, d, o) {          // the Grid, with its outer lattice filling round as the hour goes
    var put = pen(p).put, t = gHM(d, o), ring = [], i;
    for (i = 0; i < 8; i++) ring.push([2 + i * 4, 2]);
    for (i = 1; i < 8; i++) ring.push([30, 2 + i * 4]);
    for (i = 6; i >= 0; i--) ring.push([2 + i * 4, 30]);
    for (i = 6; i >= 1; i--) ring.push([2, 2 + i * 4]);
    var want = Math.round(d.getMinutes() / 60 * ring.length);
    gLat(put, o.col);
    ring.forEach(function (q, k) { if (k < want) put(q[0], q[1], o.mcol ? shade(o.mcol, k === want - 1 ? 1 : 0.6) : shade(o.col, k === want - 1 ? 1 : 0.55)); });
    gDigit(put, t[0][0], 10, 6, o.col, 2); gDigit(put, t[0][1], 18, 6, o.col, 2);
    gDigit(put, t[1][0], 10, 18, (o.mcol || shade(o.col, 0.6)), 2); gDigit(put, t[1][1], 18, 18, (o.mcol || shade(o.col, 0.6)), 2);
  },
  duo: function (p, d, o) {            // hours down the left, minutes down the right, the lattice between
    var put = pen(p).put, t = gHM(d, o);
    gLat(put, o.col, function (x) { return x < 13 || x > 19; });
    gDigit(put, t[0][0], 4, 5, o.col, 2); gDigit(put, t[0][1], 4, 18, o.col, 2);
    gDigit(put, t[1][0], 22, 5, (o.mcol || shade(o.col, 0.6)), 2); gDigit(put, t[1][1], 22, 18, (o.mcol || shade(o.col, 0.6)), 2);
  },
  offset: function (p, d, o) {         // hours top left, minutes bottom right, on the lattice
    var put = pen(p).put, t = gHM(d, o);
    gLat(put, o.col, function (x, y) { return (x < 16 && y < 16) || (x > 15 && y > 15); });
    gDigit(put, t[0][0], 1, 2, o.col, 2); gDigit(put, t[0][1], 8, 2, o.col, 2);
    gDigit(put, t[1][0], 18, 20, (o.mcol || shade(o.col, 0.6)), 2); gDigit(put, t[1][1], 25, 20, (o.mcol || shade(o.col, 0.6)), 2);
  },
  grid: function (p, d, o) {               // the time written on the lattice's own dots
    var w = pen(p), col = o.col, h = d.getHours(), x, y; if (!o.h24) h = h % 12 || 12;
    var two = function (v) { return (v < 10 ? "0" : "") + v; };
    for (y = 2; y < N; y += 4) for (x = 2; x < N; x += 4) w.put(x, y, shade(col, 0.2));
    var write = function (str, y0, c) { for (var n = 0; n < 2; n++) { var gl = DIGITS[str[n]]; for (var r = 0; r < 5; r++) for (var k = 0; k < 3; k++) if (gl[r * 3 + k] === "1") w.put(10 + n * 8 + k * 2, y0 + r * 2, c); } };
    write(two(h), 6, col); write(two(d.getMinutes()), 18, o.mcol || shade(col, 0.6));
  },
};

// ---- the assistant's faces: up on the display from the moment it hears "Alexa" until it's done. Drawn here like
// the art loops, in one colour, ASSIST_FRAMES frames to a loop; each is function (p, t, col), t going 0 → 1.
// They're in the Grid clock face's language: its faint lattice (every 4th dot), shapes written on every 2nd dot,
// two tones (full and 0.6). (The first eight, drawn freely, were taken out on 29 Nov: they didn't suit the display.)
function gridLat(put, col) { for (var y = 2; y < N; y += 4) for (var x = 2; x < N; x += 4) put(x, y, shade(col, 0.2)); }
function gridBlock(put, x0, y0, w, h, c) { for (var j = 0; j < h; j++) for (var i = 0; i < w; i++) put(x0 + i * 2, y0 + j * 2, c); }
var gridBlink = function (t, at) { var d = Math.abs(frac(t - at + 0.5) - 0.5); return d < 0.03 ? 2 : d < 0.06 ? 1 : 0; };
var GRIDGLYPH = { H: "101101111101101", I: "111010010010111" };
var ASSIST = [
["look", "Look", function (p, t, col) {             // two eyes written on the lattice, glancing and blinking
  var put = pen(p).put; gridLat(put, col);
  var g = Math.round(Math.sin(TAU * t) * 1.2) * 2, b = gridBlink(t, 0.55);
  [8, 18].forEach(function (x0) {
    if (b === 2) gridBlock(put, x0 + g, 14, 3, 1, col);
    else if (b === 1) gridBlock(put, x0 + g, 12, 3, 3, col);
    else { gridBlock(put, x0 + g, 10, 3, 3, col); gridBlock(put, x0 + g, 16, 3, 2, shade(col, 0.6)); }
  });
}],
["talk", "Talk", function (p, t, col) {             // eyes in full, a mouth in the second tone, moving as it speaks
  var put = pen(p).put; gridLat(put, col);
  var b = gridBlink(t, 0.8);
  gridBlock(put, 8, b ? 10 : 8, 3, b ? 1 : 2, col); gridBlock(put, 18, b ? 10 : 8, 3, b ? 1 : 2, col);
  var h = 1 + Math.round(3 * Math.abs(Math.sin(TAU * t * 2.5)));
  gridBlock(put, 10, 21 - (h - 1), 7, h, shade(col, 0.6));
}],
["wink", "Wink", function (p, t, col) {             // Look's eyes; one winks
  var put = pen(p).put; gridLat(put, col);
  var w = frac(t) > 0.45 && frac(t) < 0.7;
  gridBlock(put, 8, 10, 3, 3, col); gridBlock(put, 8, 16, 3, 2, shade(col, 0.6));
  if (w) gridBlock(put, 18, 14, 3, 1, col); else { gridBlock(put, 18, 10, 3, 3, col); gridBlock(put, 18, 16, 3, 2, shade(col, 0.6)); }
}],
["nod", "Nod", function (p, t, col) {               // eyes nodding yes, the lattice keeping still behind them
  var put = pen(p).put; gridLat(put, col);
  var d = Math.round(Math.max(0, Math.sin(TAU * t * 2))) * 2;
  [8, 18].forEach(function (x0) { gridBlock(put, x0, 10 + d, 3, 3, col); gridBlock(put, x0, 16 + d, 3, 1, shade(col, 0.6)); });
}],
["happy", "Happy", function (p, t, col) {           // ^ ^ eyes, bobbing
  var put = pen(p).put; gridLat(put, col);
  var b = Math.round(Math.max(0, Math.sin(TAU * t * 2))) * 2;
  [6, 18].forEach(function (x0) {
    [[0, 4], [2, 2], [4, 0], [6, 2], [8, 4]].forEach(function (q, i) { put(x0 + q[0], 12 + q[1] - b, i === 2 ? col : i % 4 === 0 ? shade(col, 0.6) : col); });
  });
  for (var i = 0; i < 4; i++) put(13 + i * 2, 22 - b, shade(col, 0.6));
}],
["smile", "Smile", function (p, t, col) {           // eyes, and a smile in the second tone that widens
  var put = pen(p).put; gridLat(put, col);
  var b = gridBlink(t, 0.7);
  [8, 18].forEach(function (x0) { if (b) gridBlock(put, x0, 12, 3, 1, col); else gridBlock(put, x0, 8, 3, 3, col); });
  var k = 1 + Math.round(0.5 + 0.5 * Math.sin(TAU * t));
  for (var x = 0; x <= 12; x += 2) put(10 + x, 20 + 2 * Math.round(k * Math.sin(Math.PI * x / 12)), shade(col, 0.6));
}],
["listen", "Listen", function (p, t, col) {         // small eyes, sound coming in from both sides
  var put = pen(p).put; gridLat(put, col);
  gridBlock(put, 12, 12, 1, 3, col); gridBlock(put, 20, 12, 1, 3, col);
  for (var k = 0; k < 2; k++) { var r = frac(t + k / 2), lx = 2 + 2 * Math.round(r * 3), v = shade(col, 0.2 + 0.8 * Math.sin(Math.PI * r));
    [[2, 0], [0, 2], [0, 4], [0, 6], [2, 8]].forEach(function (q) { put(lx + q[0], 10 + q[1], v); put(32 - lx - q[0], 10 + q[1], v); }); }
}],
["think", "Think", function (p, t, col) {           // looking up and away, three dots rising
  var put = pen(p).put; gridLat(put, col);
  [6, 16].forEach(function (x0) { gridBlock(put, x0, 14, 3, 3, shade(col, 0.6)); put(x0 + 4, 14, col); });
  for (var i = 0; i < 3; i++) { var v = Math.max(0, Math.sin(TAU * (t - i * 0.18)));
    gridBlock(put, 20 + i * 4, 10 - i * 4, i ? 2 : 1, i ? 2 : 1, shade(col, 0.15 + 0.85 * v)); }
}],
["hi", "Hi", function (p, t, col) {                 // "HI" where the hours go, three dots thinking where the minutes go
  var put = pen(p).put; gridLat(put, col);
  ["H", "I"].forEach(function (ch, n) { var gl = GRIDGLYPH[ch];
    for (var r = 0; r < 5; r++) for (var k = 0; k < 3; k++) if (gl[r * 3 + k] === "1") put(10 + n * 8 + k * 2, 6 + r * 2, col); });
  for (var i = 0; i < 3; i++) { var v = Math.max(0, Math.sin(TAU * (t * 1.5 - i * 0.15)));
    gridBlock(put, 8 + i * 6, 20, 2, 2, shade(col, 0.2 + 0.8 * v)); }
}]
];
var ASSIST_NAMES = {}, ASSIST_FRAMES = 24, ASSIST_MS = 70; ASSIST.forEach(function (a) { ASSIST_NAMES[a[0]] = a[1]; });
function assistFrame(id, t, col) {
  var a = null; for (var i = 0; i < ASSIST.length; i++) if (ASSIST[i][0] === id) a = ASSIST[i];
  var p = blank(); if (a) a[2](p, frac(t), col); return p;
}

// ---- the Grid's language for the rest (29 Nov): timers, the scoreboard, scrolling text, art, one colour. As the Grid
// clock face: its faint lattice (every 4th dot), things written on every 2nd dot, two tones.
var GRIDFONT = {                 // 5 × 7 letters, row by row
  "A": "01110100011000110001111111000110001", "B": "11110100011000111110100011000111110", "C": "01110100011000010000100001000101110",
  "D": "11100100101000110001100011001011100", "E": "11111100001000011110100001000011111", "F": "11111100001000011110100001000010000",
  "G": "01110100011000010111100011000101111", "H": "10001100011000111111100011000110001", "I": "01110001000010000100001000010001110",
  "J": "00111000100001000010000101001001100", "K": "10001100101010011000101001001010001", "L": "10000100001000010000100001000011111",
  "M": "10001110111010110101100011000110001", "N": "10001100011100110101100111000110001", "O": "01110100011000110001100011000101110",
  "P": "11110100011000111110100001000010000", "Q": "01110100011000110001101011001001101", "R": "11110100011000111110101001001010001",
  "S": "01111100001000001110000010000111110", "T": "11111001000010000100001000010000100", "U": "10001100011000110001100011000101110",
  "V": "10001100011000110001100010101000100", "W": "10001100011000110101101011010101010", "X": "10001100010101000100010101000110001",
  "Y": "10001100011000101010001000010000100", "Z": "11111000010001000100010001000011111",
  "0": "01110100011001110101110011000101110", "1": "00100011000010000100001000010001110", "2": "01110100010000100010001000100011111",
  "3": "11111000100010000010000011000101110", "4": "00010001100101010010111110001000010", "5": "11111100001111000001000011000101110",
  "6": "00110010001000011110100011000101110", "7": "11111000010001000100010000100001000", "8": "01110100011000101110100011000101110",
  "9": "01110100011000101111000010001001100",
  " ": "00000000000000000000000000000000000", "!": "00100001000010000100001000000000100", "?": "01110100010000100010001000000000100",
  ".": "00000000000000000000000000110001100", ",": "00000000000000000000011000010001000", "'": "01100001000100000000000000000000000",
  "-": "00000000000000011111000000000000000", ":": "00000011000110000000011000110000000", "/": "00000000010001000100010001000000000",
  "&": "01100100101010001000101011001001101", "+": "00000001000010011111001000010000000", "#": "01010010101111101010111110101001010",
  "@": "01110100010000101101101011010101110", "(": "00010001000100001000010000010000010", ")": "01000001000001000010000100010001000",
  "\"": "01010010100101000000000000000000000", ";": "00000011000110000000011000010001000", "%": "11000110010001000100010001001100011",
  "=": "00000000001111100000111110000000000", "*": "00000001001010101110101010010000000", "_": "00000000000000000000000000000011111",
  "<": "00010001000100010000010000010000010", ">": "01000001000001000001000100010001000", "♥": "00000010101111111111011100010000000"
};
function gMMSS(secs) { secs = Math.max(0, Math.round(secs)); return [gTwo(Math.floor(secs / 60) % 100), gTwo(secs % 60)]; }
function gRing() {               // the lattice's outer dots, clockwise from the top left
  var r = [], i; for (i = 0; i < 8; i++) r.push([2 + i * 4, 2]); for (i = 1; i < 8; i++) r.push([30, 2 + i * 4]);
  for (i = 6; i >= 0; i--) r.push([2 + i * 4, 30]); for (i = 6; i >= 1; i--) r.push([2, 2 + i * 4]); return r;
}
// a countdown ("cd": the ring runs down with the time) or a stopwatch ("sw": the ring fills once a minute)
function gTimerFrame(kind, secs, total, col, col2) {
  var p = blank(), put = pen(p).put, t = gMMSS(secs), ring = gRing(), c2 = col2 || shade(col, 0.6);
  gLat(put, col);
  if (kind === "cd") { var left = total ? Math.ceil(secs / total * ring.length) : 0;
    ring.forEach(function (q, k) { if (k < left) put(q[0], q[1], k === left - 1 ? col : shade(col, 0.55)); }); }
  else { var at = Math.floor((secs % 60) / 60 * ring.length);
    ring.forEach(function (q, k) { if (k <= at) put(q[0], q[1], k === at ? col : shade(col, 0.4)); }); }
  gDigit(put, t[0][0], 10, 6, col, 2); gDigit(put, t[0][1], 18, 6, col, 2);
  gDigit(put, t[1][0], 10, 18, c2, 2); gDigit(put, t[1][1], 18, 18, c2, 2);
  return p;
}
function gScoreFrame(a, b, col, col2) {
  var p = blank(), put = pen(p).put, c2 = col2 || col;
  gLat(put, col, function (x) { return x > 12 && x < 20; });
  for (var y = 6; y <= 26; y += 2) put(16, y, shade(col, 0.3));
  [[String(a), 0, col], [String(b), 17, c2]].forEach(function (s) {
    var str = s[0], step = str.length > 2 ? 1 : 2, adv = step === 2 ? 7 : 4, w = str.length * adv - (adv - (2 * step + 1)), x0 = s[1] + ((15 - w) >> 1) + 1;
    for (var n = 0; n < str.length; n++) gDigit(put, str[n], x0 + n * adv, step === 2 ? 11 : 14, s[2], step);
  });
  return p;
}
// a scrolling message in the Grid typeface: 5 × 7 letters on every 2nd dot, gliding two dots a frame over the
// lattice. → { frames, step } (at most 300 frames: a long one moves further each frame)
function gTextFrames(str, col) {
  str = (str || " ").toUpperCase();
  var adv = 12, w = N * 2 + str.length * adv, on = {}, n, r, c;
  for (n = 0; n < str.length; n++) { var gl = GRIDFONT[str[n]] || GRIDFONT["?"];
    for (r = 0; r < 7; r++) for (c = 0; c < 5; c++) if (gl[r * 5 + c] === "1") on[(9 + r * 2) * w + N + n * adv + c * 2] = 1; }
  var step = 2; while ((w - N) / step > 300) step += 2;
  var frames = [];
  for (var off = 0; off + N <= w; off += step) {
    var p = blank(), put = pen(p).put; gLat(put, col, function (x, y) { return y > 6 && y < 24; });
    for (var y = 9; y <= 21; y += 2) for (var x = 0; x < N; x++) if (on[y * w + x + off]) put(x, y, col);
    frames.push(p);
  }
  return { frames: frames, step: step };
}
function gArtFrame(id, t, col) {         // an art loop seen through the lattice: only every 2nd dot lit
  var a = artFrame(id, t, col), p = blank(), put = pen(p).put;
  gLat(put, col);
  for (var y = 0; y < N; y += 2) for (var x = 0; x < N; x += 2) { var i = (y * N + x) * 4;
    if (a[i] + a[i + 1] + a[i + 2] > 12) put(x, y, [a[i], a[i + 1], a[i + 2]]); }
  return p;
}
function gGlow(col, t) {                 // one colour on every 2nd dot, a slow glow passing over (t: 0 → 1, a loop)
  var p = blank(), put = pen(p).put;
  for (var y = 0; y < N; y += 2) for (var x = 0; x < N; x += 2) {
    var w = 0.5 + 0.5 * Math.sin(TAU * (t - (x + y) / 64)), lat = x % 4 === 2 && y % 4 === 2;
    put(x, y, shade(col, Math.min(1, 0.3 + 0.55 * w + (lat ? 0.15 : 0))));
  }
  return p;
}
