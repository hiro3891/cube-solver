// キューブのモデル・幾何・描画(Canvas 2D)。
// cube.py / render.py のロジックを数式レベルでそのまま移植したもの。
// ブラウザでは window.Cube、node では module.exports として使える(単体テスト用)。
(function (global) {
'use strict';

// ---------------------------------------------------------------- モデル
const FACES = 'URFDLB';
const FACE_JA = { U: '上', R: '右', F: '正面', D: '下', L: '左', B: '後ろ' };
const SOLVED = [...FACES].map(f => f.repeat(9)).join('');
const MOVES = [...FACES].flatMap(f => ['', '2', "'"].map(s => f + s));

const NORMALS = { U: [0, 1, 0], R: [1, 0, 0], F: [0, 0, 1],
                  D: [0, -1, 0], L: [-1, 0, 0], B: [0, 0, -1] };
const POS = {
  U: (r, c) => [c - 1, 1, r - 1], R: (r, c) => [1, 1 - r, 1 - c],
  F: (r, c) => [c - 1, 1 - r, 1], D: (r, c) => [c - 1, -1, 1 - r],
  L: (r, c) => [-1, 1 - r, c - 1], B: (r, c) => [1 - c, 1 - r, -1],
};
const STICKERS = [];
for (const f of FACES) for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++)
  STICKERS.push([POS[f](r, c), NORMALS[f]]);
const INDEX = new Map(STICKERS.map((s, i) => [s[0].join(',') + '|' + s[1].join(','), i]));

function quarter(v, n) {
  // ベクトル v を、面 n の外側から見て時計回りに90度回す(cube._quarter)
  const d = v[0] * n[0] + v[1] * n[1] + v[2] * n[2];
  const cr = [n[1] * v[2] - n[2] * v[1], n[2] * v[0] - n[0] * v[2], n[0] * v[1] - n[1] * v[0]];
  return [0, 1, 2].map(i => n[i] * d - cr[i]);
}
function layerPerm(n, layer) {
  const perm = [...Array(54).keys()];           // new[i] = old[perm[i]]
  STICKERS.forEach(([p, nn], i) => {
    if (p[0] * n[0] + p[1] * n[1] + p[2] * n[2] === layer)
      perm[INDEX.get(quarter(p, n).join(',') + '|' + quarter(nn, n).join(','))] = i;
  });
  return perm;
}
const SLICE_AXES = { M: NORMALS.L, E: NORMALS.D, S: NORMALS.F };
const SLICE_MOVES = Object.keys(SLICE_AXES).flatMap(f => ['', '2', "'"].map(s => f + s));
const MANUAL_MOVES = MOVES.concat(SLICE_MOVES);

const PERMS = {};
for (const f of FACES) addPerms(f, layerPerm(NORMALS[f], 1));
for (const f of Object.keys(SLICE_AXES)) addPerms(f, layerPerm(SLICE_AXES[f], 0));
function addPerms(f, p) {
  const p2 = p.map(i => p[i]);
  PERMS[f] = p; PERMS[f + '2'] = p2; PERMS[f + "'"] = p2.map(i => p[i]);
}

function apply(state, moves) {
  if (typeof moves === 'string') moves = moves.split(/\s+/).filter(Boolean);
  for (const m of moves) state = PERMS[m].map(i => state[i]).join('');
  return state;
}
function inverse(moves) {
  return moves.slice().reverse().map(m => m[0] + { '': "'", "'": '', '2': '2' }[m.slice(1)]);
}

// ランダムな状態(cube.random_state と同等: パーツの置換+向き、偶奇・向き和を調整)
const CORNERS = [[8, 9, 20], [6, 18, 38], [0, 36, 47], [2, 45, 11],
                 [29, 26, 15], [27, 44, 24], [33, 53, 42], [35, 17, 51]];
const EDGES = [[5, 10], [7, 19], [3, 37], [1, 46], [32, 16], [28, 25],
               [30, 43], [34, 52], [23, 12], [21, 41], [50, 39], [48, 14]];
function shuffle(n) {
  const a = [...Array(n).keys()];
  for (let i = n - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
function parity(p) {
  let s = 0;
  for (let i = 0; i < p.length; i++) for (let j = i + 1; j < p.length; j++) if (p[i] > p[j]) s++;
  return s % 2;
}
function randomState() {
  const cp = shuffle(8), ep = shuffle(12);
  if (parity(cp) !== parity(ep)) [ep[0], ep[1]] = [ep[1], ep[0]];
  const co = Array.from({ length: 7 }, () => Math.floor(Math.random() * 3));
  const eo = Array.from({ length: 11 }, () => Math.floor(Math.random() * 2));
  co.push((3 - co.reduce((a, b) => a + b, 0) % 3) % 3);
  eo.push(eo.reduce((a, b) => a + b, 0) % 2);
  const s = [...SOLVED];
  for (const [slots, perm, ori] of [[CORNERS, cp, co], [EDGES, ep, eo]])
    slots.forEach((slot, i) => slot.forEach((_, k) => {
      s[slot[(ori[i] + k) % slot.length]] = SOLVED[slots[perm[i]][k]];
    }));
  return s.join('');
}
function randomScramble(length = 20) {
  const moves = [];
  while (moves.length < length) {
    const m = MOVES[Math.floor(Math.random() * MOVES.length)];
    const last = moves.length ? FACES.indexOf(moves[moves.length - 1][0]) : null;
    const face = FACES.indexOf(m[0]);
    if (last === null || (face !== last && face !== last - 3)) moves.push(m);
  }
  return moves;
}

// ---------------------------------------------------------------- 描画
const COLORS = {
  '白': [245, 245, 245], '黄': [255, 215, 0], '赤': [205, 30, 45],
  '橙': [255, 125, 0], '青': [0, 90, 200], '緑': [0, 160, 75],
};
const SCHEMES = {
  '世界配色': { U: '白', R: '赤', F: '緑', D: '黄', L: '橙', B: '青' },
  '日本配色': { U: '白', R: '赤', F: '緑', D: '青', L: '橙', B: '黄' },
};
const MAIN_VIEW = [-35, 28];
const BG = 'rgb(24,26,33)';
// (回す前に矢印を見せる秒数, 回転の秒数, 回した後の秒数) render.SPEEDS と同じ
const SPEEDS = { 'ゆっくり': [1.6, 1.2, 0.8], 'ふつう': [1.0, 0.8, 0.4], 'はやい': [0.4, 0.4, 0.15] };

const HOW = {
  R: '右の列を上(奥)へ回す', "R'": '右の列を下(手前)へ回す',
  L: '左の列を下(手前)へ回す', "L'": '左の列を上(奥)へ回す',
  U: '上の段を左へ回す', "U'": '上の段を右へ回す',
  D: '下の段を右へ回す', "D'": '下の段を左へ回す',
  F: '正面の面を時計回りに回す', "F'": '正面の面を反時計回りに回す',
  B: '後ろの面を回す(上の列は左へ)', "B'": '後ろの面を回す(上の列は右へ)',
  M: '真ん中の列を下(手前)へ回す', "M'": '真ん中の列を上(奥)へ回す',
  E: '真ん中の段を右へ回す', "E'": '真ん中の段を左へ回す',
  S: '真ん中の面を時計回りに回す', "S'": '真ん中の面を反時計回りに回す',
};
const SLICE_JA = { M: '真ん中の列', E: '真ん中の段', S: '真ん中の面' };
function how(move) {
  if (move.endsWith('2')) return (SLICE_JA[move[0]] || FACE_JA[move[0]] + 'の面') + 'を180度回す(2回)';
  return HOW[move];
}

function rotAxis(v, n, ang) {
  const c = Math.cos(ang), s = Math.sin(ang);
  const d = (v[0] * n[0] + v[1] * n[1] + v[2] * n[2]) * (1 - c);
  const cr = [n[1] * v[2] - n[2] * v[1], n[2] * v[0] - n[0] * v[2], n[0] * v[1] - n[1] * v[0]];
  return [0, 1, 2].map(i => v[i] * c + cr[i] * s + n[i] * d);
}
function camera(v, yaw, pitch) {
  const a = yaw * Math.PI / 180, b = pitch * Math.PI / 180;
  let [x, y, z] = v;
  [x, z] = [x * Math.cos(a) + z * Math.sin(a), -x * Math.sin(a) + z * Math.cos(a)];
  [y, z] = [y * Math.cos(b) - z * Math.sin(b), y * Math.sin(b) + z * Math.cos(b)];
  return [x, y, z];
}
function turnAngle(move) {
  return { '': -90, "'": 90, '2': -180 }[move.slice(1)] * Math.PI / 180;
}
const ease = t => t * t * (3 - 2 * t);

function poly(ctx, pts, fill) {
  ctx.beginPath();
  pts.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
}

function drawCube(ctx, state, scheme, center, scale, view, move = null, t = 0) {
  const [yaw, pitch] = view, [cx, cy] = center;
  const proj = p => { const [x, y] = camera(p, yaw, pitch); return [cx + x * scale, cy - y * scale]; };
  const axis = move ? (NORMALS[move[0]] || SLICE_AXES[move[0]]) : null;
  const ang = move ? turnAngle(move) * t : 0;

  let groups;   // [含む層の軸座標(Set|null), 回るか, 軸方向の範囲, 奥行き判定用の中心]
  if (move && t > 0) {
    var k = [0, 1, 2].find(i => axis[i]);
    var sign = axis[k];
    if (move[0] in SLICE_AXES)
      groups = [-1, 0, 1].map(v => [new Set([v]), v === 0, [v - 0.5, v + 0.5], v]);
    else
      groups = [[new Set([1]), true, [0.5, 1.5], 1], [new Set([0, -1]), false, [-1.5, 0.5], -0.5]];
    const depth = camera(axis, yaw, pitch)[2];
    groups.sort((a, b) => depth * a[3] - depth * b[3]);
  } else groups = [[null, false, null, 0]];

  for (const [layers, rotating, span] of groups) {
    const lo = [-1.5, -1.5, -1.5], hi = [1.5, 1.5, 1.5];
    if (span) { const [a, b] = span.map(v => sign * v).sort((x, y) => x - y); lo[k] = a; hi[k] = b; }
    const tf = p => rotating ? rotAxis(p, axis, ang) : p;
    // 黒い本体
    for (let i = 0; i < 3; i++) for (const s of [-1, 1]) {
      const n = [0, 0, 0]; n[i] = s;
      if (camera(tf(n), yaw, pitch)[2] <= 1e-6) continue;
      const [u, v] = [0, 1, 2].filter(j => j !== i);
      const pts = [[lo[u], lo[v]], [hi[u], lo[v]], [hi[u], hi[v]], [lo[u], hi[v]]].map(([a, b]) => {
        const p = [0, 0, 0]; p[i] = s > 0 ? hi[i] : lo[i]; p[u] = a; p[v] = b;
        return proj(tf(p));
      });
      poly(ctx, pts, 'rgb(12,12,14)');
    }
    // ステッカー
    STICKERS.forEach(([pos, nor], idx) => {
      if (layers && !layers.has(pos[0] * axis[0] + pos[1] * axis[1] + pos[2] * axis[2])) return;
      const facing = camera(tf(nor), yaw, pitch)[2];
      if (facing <= 1e-6) return;
      const i = [0, 1, 2].find(j => nor[j]);
      const [u, v] = [0, 1, 2].filter(j => j !== i);
      const r = 0.44, cut = 0.07;
      const pts = [[-r + cut, -r], [r - cut, -r], [r, -r + cut], [r, r - cut],
                   [r - cut, r], [-r + cut, r], [-r, r - cut], [-r, -r + cut]].map(([a, b]) => {
        const p = [...pos]; p[i] += 0.501 * nor[i]; p[u] += a; p[v] += b;
        return proj(tf(p));
      });
      const shade = 0.72 + 0.28 * Math.min(1, facing * 1.3);
      const col = COLORS[scheme[state[idx]]].map(c => Math.floor(c * shade));
      poly(ctx, pts, `rgb(${col.join(',')})`);
    });
  }
}

function drawArrow(ctx, center, scale, view, move, width) {
  const [yaw, pitch] = view;
  const n = NORMALS[move[0]] || SLICE_AXES[move[0]];
  const a = n[1] ? [0, 0, 1] : [0, 1, 0];
  const b = [n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0]];
  let sweep = move.endsWith('2') ? turnAngle(move) : turnAngle(move) * 2.4;
  sweep = Math.sign(sweep) * Math.min(Math.abs(sweep), 250 * Math.PI / 180);
  const hidden = camera(n, yaw, pitch)[2] <= 0;
  const [dist, radius] = move[0] in SLICE_AXES ? [0, 2.0] : hidden ? [2.35, 0.75] : [1.75, 1.05];
  const pts = [];
  for (let i = 0; i <= 30; i++) {
    const th = Math.PI / 2 - sweep / 2 + sweep * i / 30;
    const p = [0, 1, 2].map(j => n[j] * dist + (a[j] * Math.cos(th) + b[j] * Math.sin(th)) * radius);
    const [x, y] = camera(p, yaw, pitch);
    pts.push([center[0] + x * scale, center[1] - y * scale]);
  }
  const [x0, y0] = pts[pts.length - 3], [x1, y1] = pts[pts.length - 1];
  let ux = x1 - x0, uy = y1 - y0;
  const norm = Math.hypot(ux, uy) || 1; ux /= norm; uy /= norm;
  const h = width * 2.6;
  const head = [[x1 + ux * h, y1 + uy * h], [x1 - uy * h * 0.75, y1 + ux * h * 0.75],
                [x1 + uy * h * 0.75, y1 - ux * h * 0.75]];
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  for (const [w, col] of [[width + Math.floor(width / 2), 'rgb(20,20,20)'], [width, 'rgb(255,60,220)']]) {
    ctx.beginPath();
    pts.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    ctx.strokeStyle = col; ctx.lineWidth = w; ctx.stroke();
    poly(ctx, head, col);
  }
}

function screenFaces(view) {
  const cam = {};
  for (const f of FACES) cam[f] = camera(NORMALS[f], ...view);
  const up = [...FACES].reduce((m, f) => cam[f][1] > cam[m][1] ? f : m);
  const un = NORMALS[up];
  const front = [...FACES].filter(f => NORMALS[f][0] * un[0] + NORMALS[f][1] * un[1] + NORMALS[f][2] * un[2] === 0)
    .reduce((m, f) => cam[f][2] > cam[m][2] ? f : m);
  const fn = NORMALS[front];
  const rightN = [un[1] * fn[2] - un[2] * fn[1], un[2] * fn[0] - un[0] * fn[2], un[0] * fn[1] - un[1] * fn[0]];
  const faceOf = n => [...FACES].find(f => NORMALS[f].join() === n.join());
  const neg = n => n.map(v => -v);
  return { U: up, D: faceOf(neg(un)), F: front, B: faceOf(neg(fn)),
           R: faceOf(rightN), L: faceOf(neg(rightN)) };
}

// 描画(1280x720 基準)上の、手前の図と反対側の図の (中心, 1マスの大きさ)
const MAIN_AT = [[390, 368], 88], BACK_AT = [[1010, 250], 46];

function inside(x, y, pts) {
  let hit = false;
  pts.forEach(([x1, y1], i) => {
    const [x2, y2] = pts[(i + 1) % pts.length];
    if ((y1 > y) !== (y2 > y) && x < (x2 - x1) * (y - y1) / (y2 - y1) + x1) hit = !hit;
  });
  return hit;
}
function pickSticker(x, y, view) {
  for (const [[center, scale], v] of [[MAIN_AT, view], [BACK_AT, [view[0] + 180, -view[1]]]]) {
    for (let idx = 0; idx < 54; idx++) {
      const [pos, nor] = STICKERS[idx];
      if (camera(nor, ...v)[2] <= 0.05) continue;
      const i = [0, 1, 2].find(j => nor[j]);
      const [a, b] = [0, 1, 2].filter(j => j !== i);
      const pts = [[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]].map(([du, dv]) => {
        const p = [...pos]; p[i] += 0.5 * nor[i]; p[a] += du; p[b] += dv;
        const q = camera(p, ...v);
        return [center[0] + q[0] * scale, center[1] - q[1] * scale];
      });
      if (inside(x, y, pts)) return [idx, v];
    }
  }
  return null;
}

const SLICE_OF_AXIS = { 0: 'M', 1: 'E', 2: 'S' };
function flickMove(idx, view, dx, dy) {
  const [pos, nor] = STICKERS[idx];
  let best = null, score = 0;
  for (let a = 0; a < 3; a++) {
    if (nor[a]) continue;
    const layer = pos[a];
    let letter, n;
    if (layer) {
      n = [0, 1, 2].map(i => i === a ? layer : 0);
      letter = [...FACES].find(f => NORMALS[f].join() === n.join());
    } else {
      letter = SLICE_OF_AXIS[a];
      n = SLICE_AXES[letter];
    }
    const p = pos.map((v, i) => v + 0.5 * nor[i]);
    const vel = [-(n[1] * p[2] - n[2] * p[1]), -(n[2] * p[0] - n[0] * p[2]), -(n[0] * p[1] - n[1] * p[0])];
    const q = camera(vel, ...view);
    const s = (dx * q[0] - dy * q[1]) / (Math.hypot(q[0], q[1]) || 1);
    if (Math.abs(s) > Math.abs(score)) { score = s; best = letter; }
  }
  return best && best + (score > 0 ? '' : "'");
}

function drawGuide(ctx, view, labels) {
  // labels は {固定の面: キー}
  const [[cx, cy], scale] = MAIN_AT;
  const pt = p => { const [x, y] = camera(p, ...view); return [cx + x * scale, cy - y * scale]; };
  for (const [face, key] of Object.entries(labels)) {
    const n = NORMALS[face];
    const visible = camera(n, ...view)[2] > 0.05;
    const [x, y] = pt(n.map(v => v * 2.5));
    const col = visible ? 'rgb(255,225,90)' : 'rgb(120,128,150)';
    if (visible) {
      const [lx, ly] = pt(n.map(v => v * 1.5));
      ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(x, y);
      ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.stroke();
      const a = n[1] ? [0, 0, 1] : [0, 1, 0];
      const b = [n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0]];
      const arc = [];
      for (let i = 0; i <= 20; i++) {
        const th = (200 - 13 * i) * Math.PI / 180;
        arc.push(pt([0, 1, 2].map(j => n[j] * 1.53 + (a[j] * Math.cos(th) + b[j] * Math.sin(th)) * 0.34)));
      }
      ctx.lineJoin = 'round'; ctx.lineCap = 'round';
      for (const [w, c] of [[9, 'rgb(20,20,20)'], [4, 'rgb(255,255,255)']]) {
        ctx.beginPath();
        arc.forEach(([px, py], i) => i ? ctx.lineTo(px, py) : ctx.moveTo(px, py));
        ctx.strokeStyle = c; ctx.lineWidth = w; ctx.stroke();
      }
      const [x0, y0] = arc[arc.length - 3], [x1, y1] = arc[arc.length - 1];
      const L = Math.hypot(x1 - x0, y1 - y0) || 1, ux = (x1 - x0) / L, uy = (y1 - y0) / L, h = 11;
      poly(ctx, [[x1 + ux * h, y1 + uy * h], [x1 - uy * h * .7, y1 + ux * h * .7],
                 [x1 + uy * h * .7, y1 - ux * h * .7]], 'rgb(255,255,255)');
    }
    const r = 24;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = 'rgb(40,44,58)'; ctx.fill();
    ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.stroke();
    ctx.fillStyle = col; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = 'bold 30px "Noto Sans JP", Meiryo, "Hiragino Sans", sans-serif';
    ctx.fillText(key, x, y);
    ctx.font = 'bold 17px "Noto Sans JP", Meiryo, "Hiragino Sans", sans-serif';
    ctx.textBaseline = 'top';
    const label = FACE_JA[key] + (visible ? '' : '(奥)');
    ctx.lineWidth = 4; ctx.strokeStyle = BG; ctx.strokeText(label, x, y + r + 2);
    ctx.fillText(label, x, y + r + 2);
  }
}

const NET = { U: [3, 0], L: [0, 3], F: [3, 3], R: [6, 3], B: [9, 3], D: [3, 6] };

// 1280x720 の座標系で1フレーム描く(render.draw_frame と同じ配置)
function drawFrame(ctx, o) {
  const { state, scheme, move = null, t = 0, title = '', subtitle = '', note = '',
          moves = [], index = 0, view = MAIN_VIEW, guide = null } = o;
  ctx.fillStyle = BG;
  ctx.fillRect(0, 0, 1280, 720);
  const font = px => `bold ${px}px "Noto Sans JP", Meiryo, "Hiragino Sans", sans-serif`;
  const text = (x, y, s, px, col = 'rgb(235,235,240)', align = 'left') => {
    ctx.font = font(px); ctx.fillStyle = col; ctx.textAlign = align; ctx.textBaseline = 'top';
    ctx.fillText(s, x, y);
  };
  text(40, 18, title, 64, 'rgb(255,225,90)');
  text(230, 36, subtitle, 34);
  text(1240, 30, note, 28, 'rgb(160,170,190)', 'right');

  drawCube(ctx, state, scheme, MAIN_AT[0], MAIN_AT[1], view, move, t);
  const back = [view[0] + 180, -view[1]];
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(800, 90, 420, 300, 16); else ctx.rect(800, 90, 420, 300);
  ctx.strokeStyle = 'rgb(70,76,92)'; ctx.lineWidth = 2; ctx.stroke();
  text(1010, 104, '反対側から見た図(下・後ろ・左)', 20, 'rgb(160,170,190)', 'center');
  drawCube(ctx, state, scheme, BACK_AT[0], BACK_AT[1], back, move, t);
  if (move) {
    drawArrow(ctx, MAIN_AT[0], MAIN_AT[1], view, move, 11);
    drawArrow(ctx, BACK_AT[0], BACK_AT[1], back, move, 6);
  }
  if (guide) drawGuide(ctx, view, guide);

  // 展開図
  const cell = 23, ox = 872, oy = 400;
  [...FACES].forEach((f, fi) => {
    const [fx, fy] = NET[f];
    for (let i = 0; i < 9; i++) {
      const c = COLORS[scheme[state[fi * 9 + i]]];
      ctx.fillStyle = `rgb(${c.join(',')})`;
      ctx.fillRect(ox + (fx + i % 3) * cell, oy + (fy + Math.floor(i / 3)) * cell, cell - 2, cell - 2);
    }
  });
  text(40, 100, `持ち方: ${scheme.U}が上、${scheme.F}が正面(ずっと固定)`, 24, 'rgb(150,210,255)');

  // 手順一覧(2段まで。長いときは現在位置の周りを表示)
  if (moves.length) {
    const per = 16;
    const first = Math.max(0, Math.floor(index / per) * per - (Math.floor(index / per) ? per : 0));
    moves.slice(first, first + per * 2).forEach((m, n) => {
      const i = first + n;
      const x = 40 + (n % per) * 75, y = 612 + Math.floor(n / per) * 50;
      const cur = i === index;
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x, y, 68, 42, 8); else ctx.rect(x, y, 68, 42);
      ctx.fillStyle = cur ? 'rgb(255,225,90)' : 'rgb(52,57,72)';
      ctx.fill();
      ctx.font = font(26);
      ctx.fillStyle = cur ? 'rgb(20,20,20)' : i < index ? 'rgb(110,115,130)' : 'rgb(235,235,240)';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(m, x + 34, y + 21);
    });
  }
}

// 実物でありえる状態か(cube.to_cubies の検査)。問題なければ null、あれば理由
function validateState(state) {
  if (typeof state !== 'string' || state.length !== 54 ||
      [...FACES].some(f => [...state].filter(c => c === f).length !== 9))
    return '各色がちょうど9マスになるように入力してください。';
  const check = (slots, label) => {
    const perm = [], ori = [];
    const solved = slots.map(s => s.map(i => SOLVED[i]).join(''));
    for (const slot of slots) {
      const cols = slot.map(i => state[i]).join('');
      let found = false;
      for (let j = 0; j < solved.length && !found; j++)
        for (let o = 0; o < slot.length; o++)
          if ([...cols].every((_, k) => cols[(o + k) % slot.length] === solved[j][k])) {
            perm.push(j); ori.push(o); found = true; break;
          }
      if (!found)
        return slot.map(i => FACE_JA[FACES[Math.floor(i / 9)]]).join('・') +
               `の面にまたがる${label}の色の組み合わせが存在しません。入力を確認してください。`;
    }
    if (new Set(perm).size !== slots.length)
      return `同じ${label}が2個入力されています。色の入力ミスがあります。`;
    return { perm, ori };
  };
  const c = check(CORNERS, '角パーツ');
  if (typeof c === 'string') return c;
  const e = check(EDGES, '辺パーツ');
  if (typeof e === 'string') return e;
  if (c.ori.reduce((a, b) => a + b, 0) % 3)
    return '角パーツが1個だけねじれた状態です。色の入力ミスか、実物の角がねじれています。';
  if (e.ori.reduce((a, b) => a + b, 0) % 2)
    return '辺パーツが1個だけ裏返った状態です。色の入力ミスか、実物の辺が裏返っています。';
  if (parity(c.perm) !== parity(e.perm))
    return '2個のパーツだけが入れ替わった状態です。色の入力ミスか、組み立て間違いです。';
  return null;
}

const api = { FACES, FACE_JA, SOLVED, MOVES, MANUAL_MOVES, NORMALS, SLICE_AXES, STICKERS, PERMS,
              apply, inverse, randomState, randomScramble, validateState,
              COLORS, SCHEMES, MAIN_VIEW, SPEEDS,
              how, camera, rotAxis, turnAngle, ease, drawCube, drawArrow, screenFaces,
              pickSticker, flickMove, drawGuide, drawFrame, NET, MAIN_AT, BACK_AT };
if (typeof module !== 'undefined' && module.exports) module.exports = api;
global.Cube = api;
})(typeof window !== 'undefined' ? window : globalThis);
