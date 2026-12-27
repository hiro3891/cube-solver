// UIと状態管理。描画・操作はすべてブラウザ側(Canvas)で完結し、
// サーバー往復は解法計算(/api/solve)と動画生成(/video)だけ。
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const C = window.Cube;
const canvas = $('#cube'), ctx = canvas.getContext('2d');
const sleep = ms => new Promise(r => setTimeout(r, ms));

// FREEMIUM / IS_PREMIUM はテンプレートから注入される
const freemium = typeof FREEMIUM !== 'undefined' && FREEMIUM;
const isPremium = typeof IS_PREMIUM !== 'undefined' && IS_PREMIUM;

const S = {
  scheme: { ...C.SCHEMES['世界配色'] }, state: C.SOLVED, start: C.SOLVED,
  moves: [], index: 0, history: [], view: [...C.MAIN_VIEW],
  speed: 'ふつう', keyMode: 'view', showGuide: true,
};
try {   // 前回の状態を復元(旧版のセッション保持と同等)
  const saved = JSON.parse(localStorage.getItem('cube-state') || 'null');
  if (saved && typeof saved.state === 'string' && saved.state.length === 54) Object.assign(S, saved);
} catch (e) { /* 壊れていたら初期状態 */ }
function persist() {
  try { localStorage.setItem('cube-state', JSON.stringify(S)); } catch (e) { /* 保存できなくても動く */ }
}

// ---------------------------------------------------------------- 描画
function resize() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = canvas.clientWidth;
  if (w) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(w * 9 / 16 * dpr); }
  draw();
}
let anim = null;   // {move, from, t0, dur, done}
function draw() {
  if (!canvas.width) return;
  const k = canvas.width / 1280;
  ctx.setTransform(k, 0, 0, k, 0, 0);
  let title, sub, note;
  if (anim && anim.titleMove) {   // 再生アニメーション中は回している手を表示
    title = anim.titleMove; sub = C.how(anim.titleMove);
    note = `${anim.noteIndex + 1} / ${S.moves.length} 手`;
  } else if (S.moves.length && S.index < S.moves.length) {
    const m = S.moves[S.index];
    title = m; sub = C.how(m); note = `${S.index + 1} / ${S.moves.length} 手`;
  } else if (S.moves.length) {
    title = '完成!'; sub = ''; note = `全${S.moves.length}手`;
  } else {
    const last = S.history.length ? S.history[S.history.length - 1][1] : '';
    title = last || 'CUBE';
    sub = last ? C.how(last) : (S.state === C.SOLVED ? 'そろっています' : '');
    note = '手動操作';
  }
  const guide = S.showGuide
    ? Object.fromEntries(Object.entries(faces()).map(([k2, v]) => [v, k2])) : null;
  C.drawFrame(ctx, {
    state: anim ? anim.from : S.state, scheme: S.scheme,
    move: anim ? anim.move : (S.moves[S.index] || null),
    t: anim ? C.ease(Math.min(1, (performance.now() - anim.t0) / anim.dur)) : 0,
    title, subtitle: sub, note, moves: S.moves, index: S.index, view: S.view, guide,
  });
}
function updateUI(message) {
  if (message !== undefined) $('#status').textContent = message;
  $('#prev').disabled = $('#rewind').disabled = S.index <= 0;
  $('#next').disabled = $('#play').disabled = S.index >= S.moves.length;
  $('#undo').disabled = !S.history.length;
  $('#speed').value = S.speed;
  $$('[name=key_mode]').forEach(r => { r.checked = r.value === S.keyMode; });
  $('#guide').checked = S.showGuide;
  persist();
  draw();
}

// ---------------------------------------------------------------- 入力の記号変換
function faces() {   // 入力の記号 -> 固定の面
  return S.keyMode === 'view' ? C.screenFaces(S.view)
    : Object.fromEntries([...C.FACES].map(f => [f, f]));
}
const SLICE_OF_FACE = { L: ['M', false], R: ['M', true], D: ['E', false],
                        U: ['E', true], F: ['S', false], B: ['S', true] };
const SLICE_BASE = { M: 'L', E: 'D', S: 'F' };
const flipSuffix = s => ({ '': "'", "'": '', '2': '2' })[s];
function sliceMove(letter, suffix) {
  const [base, flip] = SLICE_OF_FACE[faces()[SLICE_BASE[letter]]];
  return base + (flip ? flipSuffix(suffix) : suffix);
}
function shown(move) {   // 固定基準の手 -> 画面基準のラベル
  if (move[0] in C.SLICE_AXES)
    for (const letter of Object.keys(SLICE_BASE))
      for (const suffix of ['', "'", '2'])
        if (sliceMove(letter, suffix) === move) return letter + suffix;
  return Object.keys(faces()).find(k => faces()[k] === move[0]) + move.slice(1);
}

// ---------------------------------------------------------------- アニメーション
let queue = Promise.resolve();
function animate(move, durMs, titleMove = null, noteIndex = 0) {
  // 状態はアニメーション完了時に進める。連打はキューで順番に処理する
  const job = queue.then(() => new Promise(resolve => {
    anim = { move, from: S.state, t0: performance.now(), dur: durMs, titleMove, noteIndex };
    const tick = () => {
      draw();
      if (performance.now() - anim.t0 < anim.dur) requestAnimationFrame(tick);
      else { S.state = C.apply(S.state, [move]); anim = null; updateUI(); resolve(); }
    };
    requestAnimationFrame(tick);
  }));
  queue = job.catch(() => {});
  return job;
}
const turnMs = move => C.SPEEDS[S.speed][1] * 1000 * (move.endsWith('2') ? 1.4 : 1);

// ---------------------------------------------------------------- 操作
function setState(state, message) {
  stopPlay();
  Object.assign(S, { state, start: state, moves: [], index: 0, history: [] });
  updateUI(message);
}
function manual(move, label) {
  stopPlay();
  const cleared = S.moves.length > 0;
  S.moves = []; S.index = 0;
  S.history = [...S.history, [move, label || move]].slice(-200);
  updateUI(cleared ? '手で回したので解き方を消しました' : '');
  return animate(move, 220);   // 手動操作は速さ設定によらず軽快に
}
function manualInput(m) {   // ボタン/キー入力(画面基準の記号)
  const move = m[0] in C.SLICE_AXES ? sliceMove(m[0], m.slice(1))
    : faces()[m[0]] + m.slice(1);
  manual(move, m);
}
async function step() {
  if (S.index >= S.moves.length) return;
  const m = S.moves[S.index];
  const p = animate(m, turnMs(m), m, S.index);
  S.index++; updateUI();
  await p;
}
async function stepBack() {
  if (S.index <= 0) return;
  S.index--;
  const m = C.inverse([S.moves[S.index]])[0];
  updateUI();
  await animate(m, turnMs(m), S.moves[S.index], S.index);
}
let playing = false;
function stopPlay() { playing = false; $('#play').textContent = '▶ 再生'; }
async function play() {
  if (playing) return stopPlay();
  if (S.index >= S.moves.length) return;
  playing = true; $('#play').textContent = '⏸ 停止';
  while (playing && S.index < S.moves.length) {
    await step();
    if (playing && S.index < S.moves.length)
      await sleep((C.SPEEDS[S.speed][0] + C.SPEEDS[S.speed][2]) * 1000);
  }
  stopPlay();
}

async function solve() {
  stopPlay();
  await queue;
  $('#status').textContent = '手順を探しています…';
  try {
    const res = await fetch('/api/solve', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: S.state }),
    });
    const d = await res.json();
    if (!res.ok || d.error) { updateUI(d.error || '解法計算に失敗しました'); return; }
    const reoriented = d.state !== S.state;
    Object.assign(S, { state: d.state, start: d.state, moves: d.moves, index: 0, history: [] });
    updateUI((reoriented ? '真ん中を回したので向きをそろえました。' : '') +
             (d.moves.length ? `${d.moves.length}手でそろいます` : 'すでにそろっています'));
  } catch (e) {
    updateUI('通信に失敗しました。ページを再読み込みしてください');
  }
}

const ACTIONS = {
  random: () => setState(C.randomState(), 'ランダムな状態にしました'),
  scramble: () => {
    const seq = C.randomScramble();
    setState(C.apply(C.SOLVED, seq),
             '完成した実物をこの順に回すと同じ状態になります: ' + seq.join(' '));
  },
  reset: () => setState(C.SOLVED, '完成状態に戻しました'),
  solve,
  step: () => { stopPlay(); step(); },
  step_back: () => { stopPlay(); stepBack(); },
  rewind: () => { stopPlay(); if (S.moves.length) { S.state = S.start; S.index = 0; updateUI(''); } },
  undo: () => {
    if (!S.history.length) return;
    stopPlay();
    const m = C.inverse([S.history[S.history.length - 1][0]])[0];
    S.history = S.history.slice(0, -1);
    updateUI('');
    animate(m, 220);
  },
  reset_view: () => { S.view = [...C.MAIN_VIEW]; updateUI(); },
};
$$('[data-act]').forEach(b => { b.onclick = () => ACTIONS[b.dataset.act](); });
$$('[data-move]').forEach(b => { b.onclick = () => manualInput(b.dataset.move); });
$('#play').onclick = play;
$('#speed').onchange = e => { S.speed = e.target.value; updateUI(); };
$$('[name=key_mode]').forEach(r => { r.onchange = () => { S.keyMode = r.value; updateUI(); }; });
$('#guide').onchange = e => { S.showGuide = e.target.checked; updateUI(); };

document.addEventListener('keydown', e => {
  if ($('#editor').open || e.ctrlKey || e.metaKey || e.altKey || e.target.tagName === 'SELECT') return;
  const k = e.key.toLowerCase();
  if (k.length === 1 && 'urfdlbmes'.includes(k))
    manualInput(k.toUpperCase() + (e.shiftKey ? "'" : ''));
  else if (e.key === 'ArrowRight') ACTIONS.step();
  else if (e.key === 'ArrowLeft') ACTIONS.step_back();
  else if (e.key === ' ') play();
  else return;
  e.preventDefault();
});

// ---------------------------------------------------------------- ドラッグ
// マス上をはじく: その列を回す(真ん中も可)。何もない所: 視点を即時追従で回す
let drag = null;
const point = e => {
  const r = canvas.getBoundingClientRect();
  return [(e.clientX - r.left) * 1280 / r.width, (e.clientY - r.top) * 720 / r.height];
};
canvas.addEventListener('pointerdown', e => {
  e.preventDefault();
  canvas.setPointerCapture(e.pointerId);
  drag = { start: point(e), last: [e.clientX, e.clientY], acc: [0, 0], kind: null };
});
canvas.addEventListener('pointermove', e => {
  if (!drag) return;
  const dx = e.clientX - drag.last[0], dy = e.clientY - drag.last[1];
  drag.last = [e.clientX, e.clientY];
  if (drag.kind === 'view') {
    S.view = [(S.view[0] + dx * 0.5) % 360,
              Math.max(-80, Math.min(80, S.view[1] + dy * 0.5))];
    draw();
    return;
  }
  if (drag.kind) return;   // 回転済み
  drag.acc[0] += dx; drag.acc[1] += dy;
  if (Math.hypot(...drag.acc) < 18) return;
  const hit = C.pickSticker(drag.start[0], drag.start[1], S.view);
  if (hit) {
    drag.kind = 'turn';
    const move = C.flickMove(hit[0], hit[1], drag.acc[0], drag.acc[1]);
    if (move) manual(move, shown(move));
  } else {
    drag.kind = 'view';
    S.view = [(S.view[0] + drag.acc[0] * 0.5) % 360,
              Math.max(-80, Math.min(80, S.view[1] + drag.acc[1] * 0.5))];
    draw();
  }
});
const endDrag = () => { if (drag && drag.kind === 'view') persist(); drag = null; };
canvas.addEventListener('pointerup', endDrag);
canvas.addEventListener('pointercancel', endDrag);

// ---------------------------------------------------------------- 色の入力
const NAMES = Object.keys(C.COLORS);
const rgb = n => `rgb(${C.COLORS[n].join(',')})`;
let cells = [], brush = NAMES[0];
function drawEditor() {
  $('#palette').replaceChildren(...NAMES.map(n => {
    const b = document.createElement('button');
    b.style.background = rgb(n);
    b.textContent = `${n} ${cells.filter(c => c === n).length}`;
    b.className = n === brush ? 'on' : '';
    b.onclick = () => { brush = n; drawEditor(); };
    return b;
  }));
  $('#net').replaceChildren(...cells.map((c, i) => {
    const [fx, fy] = C.NET[C.FACES[Math.floor(i / 9)]];
    const b = document.createElement('button');
    b.style.gridColumn = fx + i % 3 + 1;
    b.style.gridRow = fy + Math.floor(i % 9 / 3) + 1;
    b.style.background = c ? rgb(c) : '#777';
    b.setAttribute('aria-label', `${C.FACES[Math.floor(i / 9)]}${i % 9 + 1} ${c || '未入力'}`);
    if (i % 9 === 4) b.className = 'center';
    b.onclick = () => { cells[i] = brush; drawEditor(); };
    return b;
  }));
}
const blank = center => Array.from({ length: 54 },
  (_, i) => i % 9 === 4 ? center(Math.floor(i / 9)) : null);
$('#openEditor').onclick = () => {
  stopPlay();
  cells = [...S.state].map(ch => S.scheme[ch]);
  $('#editError').textContent = '';
  drawEditor();
  $('#editor').showModal();
};
$('#clearNet').onclick = () => { cells = blank(f => cells[f * 9 + 4]); drawEditor(); };
$$('[data-preset]').forEach(b => {
  b.onclick = () => { cells = blank(f => C.SCHEMES[b.dataset.preset][C.FACES[f]]); drawEditor(); };
});
$('#closeNet').onclick = () => $('#editor').close();
$('#okNet').onclick = () => {
  const fail = msg => { $('#editError').textContent = msg; };
  if (cells.some(c => !c)) return fail('未入力のマスがあります。全部で54マス入力してください。');
  const centers = {};
  [...C.FACES].forEach((f, i) => { centers[f] = cells[i * 9 + 4]; });
  if (new Set(Object.values(centers)).size !== 6)
    return fail('中央の6マスは、すべて違う色にしてください。');
  if (freemium && !isPremium &&
      !Object.values(C.SCHEMES).some(sc => [...C.FACES].every(f => sc[f] === centers[f])))
    return fail('無料版の配色は世界配色と日本配色のみです');
  const faceOf = Object.fromEntries(Object.entries(centers).map(([f, c]) => [c, f]));
  const state = cells.map(c => faceOf[c]).join('');
  const err = C.validateState(state);
  if (err) return fail(err);
  S.scheme = centers;
  setState(state, '入力した状態にしました');
  $('#editor').close();
};

// ---------------------------------------------------------------- 動画
$('#video').onclick = async () => {
  stopPlay();
  const button = $('#video'), status = $('#videoStatus'), link = $('#videoLink');
  button.disabled = true; link.hidden = true; status.textContent = '準備中…';
  try {
    await queue;
    const res = await fetch('/video', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        state: S.moves.length ? S.start : S.state,
        moves: S.moves, scheme: S.scheme, speed: S.speed,
      }),
    });
    const start = await res.json();
    if (!res.ok) throw new Error(start.error);
    for (;;) {
      await sleep(1500);
      const s = await (await fetch(`/video/${start.id}`)).json();
      status.textContent = s.message;
      if (s.status === 'error') throw new Error(s.message);
      if (s.status === 'done') break;
    }
    status.textContent = '完成しました';
    link.href = `/video/${start.id}/file`; link.hidden = false; link.click();
  } catch (e) {
    status.textContent = e.message || '失敗しました';
  }
  button.disabled = false;
};

// ---------------------------------------------------------------- 初期化
new ResizeObserver(resize).observe(canvas);
updateUI(S.moves.length || S.state !== C.SOLVED ? '' :
         '「ランダム」か「手元のキューブ入力」から始めます');
