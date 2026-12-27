const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const img = $('#cube');
const sleep = ms => new Promise(r => setTimeout(r, ms));
let info = {}, playing = false, chain = Promise.resolve(), pending = 0;

// リクエストは1つずつ順番に送る(Cookieのセッションが上書きし合わないように)
function send(body) {
  pending++;
  const job = chain.then(async () => {
    const res = await fetch('/api', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    for (const frame of data.frames) { img.src = frame; await sleep(data.turn * 1000 / (data.frames.length + 1)); }
    img.src = data.image;
    update(data);
    return data;
  }).catch(() => { stop(); $('#status').textContent = '通信に失敗しました。ページを再読み込みしてください'; return null; })
    .finally(() => { pending--; });
  chain = job;
  return job;
}
function update(d) {
  info = d;
  $('#status').textContent = d.error || d.message || $('#status').textContent;
  $('#prev').disabled = $('#rewind').disabled = d.index <= 0;
  $('#next').disabled = $('#play').disabled = d.index >= d.total;
  $('#undo').disabled = !d.can_undo;
  $('#speed').value = d.speed;
  $$('[name=key_mode]').forEach(r => { r.checked = r.value === d.key_mode; });
  $('#guide').checked = d.show_guide;
}
function stop() { playing = false; $('#play').textContent = '▶ 再生'; }
async function play() {
  if (playing) return stop();
  if (info.index >= info.total) return;
  playing = true; $('#play').textContent = '⏸ 停止';
  while (playing) {
    const d = await send({ type: 'step' });
    if (!d || d.error || d.index >= d.total) break;
    await sleep(d.delay * 1000);
  }
  stop();
}
function act(body) {
  stop();
  if (body.type === 'solve') $('#status').textContent = '手順を探しています…';
  if (pending < 4) send(body);       // 連打でたまりすぎないようにする
}

$$('[data-act]').forEach(b => { b.onclick = () => act({ type: b.dataset.act }); });
$$('[data-move]').forEach(b => { b.onclick = () => act({ type: 'manual', move: b.dataset.move }); });
$('#play').onclick = play;
$('#speed').onchange = e => send({ type: 'options', speed: e.target.value });
$$('[name=key_mode]').forEach(r => { r.onchange = () => send({ type: 'options', key_mode: r.value }); });
$('#guide').onchange = e => send({ type: 'options', show_guide: e.target.checked });

document.addEventListener('keydown', e => {
  if ($('#editor').open || e.ctrlKey || e.metaKey || e.altKey || e.target.tagName === 'SELECT') return;
  const k = e.key.toLowerCase();
  if (k.length === 1 && 'urfdlbmes'.includes(k)) act({ type: 'manual', move: k.toUpperCase() + (e.shiftKey ? "'" : '') });
  else if (e.key === 'ArrowRight') act({ type: 'step' });
  else if (e.key === 'ArrowLeft') act({ type: 'step_back' });
  else if (e.key === ' ') play();
  else return;
  e.preventDefault();
});

// ドラッグ。座標はサーバーの描画基準(1280x720)に直して送る
let drag = null;
const point = e => { const r = img.getBoundingClientRect(); return [(e.clientX - r.left) * 1280 / r.width, (e.clientY - r.top) * 720 / r.height]; };
img.addEventListener('pointerdown', e => {
  e.preventDefault(); img.setPointerCapture(e.pointerId);
  const p = point(e);
  drag = { start: p, last: [e.clientX, e.clientY], acc: [0, 0], kind: null, busy: false };
});
img.addEventListener('pointermove', e => {
  if (!drag) return;
  const d = drag, p = point(e);
  d.acc[0] += e.clientX - d.last[0]; d.acc[1] += e.clientY - d.last[1];
  d.last = [e.clientX, e.clientY];
  if (d.kind === null) {
    if (d.busy || Math.hypot(...d.acc) < 18) return;
    d.busy = true; stop();
    send({ type: 'drag', x: d.start[0], y: d.start[1], dx: d.acc[0], dy: d.acc[1] }).then(r => {
      d.kind = r ? r.kind : 'turn'; d.busy = false;
      if (d.kind === 'view') flushView(d);
    });
    d.acc = [0, 0];
  } else if (d.kind === 'view') flushView(d);
});
// 視点の回転は、前の応答が返ってから、たまった分をまとめて送る。
// サーバー描画が重いので送信は80ms間隔に間引く(ドラッグ終了時は残りを必ず送る)
let lastViewAt = 0, viewTimer = null;
function flushView(d, force = false) {
  if (d.busy || (!d.acc[0] && !d.acc[1])) return;
  const wait = 80 - (Date.now() - lastViewAt);
  if (wait > 0 && !force) {
    if (!viewTimer) viewTimer = setTimeout(() => { viewTimer = null; flushView(d); }, wait);
    return;
  }
  if (viewTimer) { clearTimeout(viewTimer); viewTimer = null; }
  const [dx, dy] = d.acc; d.acc = [0, 0]; d.busy = true; lastViewAt = Date.now();
  send({ type: 'view', dx, dy }).then(() => { d.busy = false; flushView(d); });
}
const endDrag = () => { if (drag && drag.kind === 'view') flushView(drag, true); drag = null; };
img.addEventListener('pointerup', endDrag);
img.addEventListener('pointercancel', endDrag);

// ---- 色の入力 ----
const FACES = 'URFDLB', NAMES = Object.keys(COLORS), rgb = n => `rgb(${COLORS[n]})`;
let cells = [], brush = NAMES[0];
function drawEditor() {
  $('#palette').replaceChildren(...NAMES.map(n => {
    const b = document.createElement('button');
    b.style.background = rgb(n); b.textContent = `${n} ${cells.filter(c => c === n).length}`;
    b.className = n === brush ? 'on' : '';
    b.onclick = () => { brush = n; drawEditor(); };
    return b;
  }));
  $('#net').replaceChildren(...cells.map((c, i) => {
    const [fx, fy] = NET[FACES[Math.floor(i / 9)]], b = document.createElement('button');
    b.style.gridColumn = fx + i % 3 + 1; b.style.gridRow = fy + Math.floor(i % 9 / 3) + 1;
    b.style.background = c ? rgb(c) : '#777';
    b.setAttribute('aria-label', `${FACES[Math.floor(i / 9)]}${i % 9 + 1} ${c || '未入力'}`);
    if (i % 9 === 4) b.className = 'center';
    b.onclick = () => { cells[i] = brush; drawEditor(); };
    return b;
  }));
}
const blank = center => Array.from({ length: 54 }, (_, i) => i % 9 === 4 ? center(Math.floor(i / 9)) : null);
$('#openEditor').onclick = () => { stop(); cells = [...info.cells]; $('#editError').textContent = ''; drawEditor(); $('#editor').showModal(); };
$('#clearNet').onclick = () => { cells = blank(f => cells[f * 9 + 4]); drawEditor(); };
$$('[data-preset]').forEach(b => { b.onclick = () => { cells = blank(f => SCHEMES[b.dataset.preset][FACES[f]]); drawEditor(); }; });
$('#closeNet').onclick = () => $('#editor').close();
$('#okNet').onclick = async () => {
  const d = await send({ type: 'set', cells });
  if (d && !d.error) $('#editor').close();
  else $('#editError').textContent = d ? d.error : '通信に失敗しました';
};

// ---- 動画 ----
$('#video').onclick = async () => {
  stop();
  const button = $('#video'), status = $('#videoStatus'), link = $('#videoLink');
  button.disabled = true; link.hidden = true; status.textContent = '準備中…';
  try {
    await chain;
    const res = await fetch('/video', { method: 'POST' }), start = await res.json();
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
  } catch (e) { status.textContent = e.message || '失敗しました'; }
  button.disabled = false;
};

send({ type: 'init' }).then(() => { if (!info.message) $('#status').textContent = '「ランダム」か「手元のキューブ入力」から始めます'; });
