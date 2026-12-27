"""キューブのモデルと解法(二段階アルゴリズム)。

状態は54文字の文字列。面の順は U R F D L B で、各面9マス。
文字は「その面のセンターと同じ色」という意味。
"""
import random
import time
from itertools import combinations, permutations
from math import comb
from pathlib import Path

import numpy as np

FACES = "URFDLB"
FACE_JA = {"U": "上", "R": "右", "F": "正面", "D": "下", "L": "左", "B": "後ろ"}
SOLVED = "".join(f * 9 for f in FACES)
MOVES = [f + s for f in FACES for s in ("", "2", "'")]

# ---------------------------------------------------------------- 3D幾何
NORMALS = {"U": (0, 1, 0), "R": (1, 0, 0), "F": (0, 0, 1),
           "D": (0, -1, 0), "L": (-1, 0, 0), "B": (0, 0, -1)}
_POS = {"U": lambda r, c: (c - 1, 1, r - 1), "R": lambda r, c: (1, 1 - r, 1 - c),
        "F": lambda r, c: (c - 1, 1 - r, 1), "D": lambda r, c: (c - 1, -1, 1 - r),
        "L": lambda r, c: (-1, 1 - r, c - 1), "B": lambda r, c: (1 - c, 1 - r, -1)}
STICKERS = [(_POS[f](r, c), NORMALS[f]) for f in FACES for r in range(3) for c in range(3)]
_INDEX = {s: i for i, s in enumerate(STICKERS)}


def _quarter(v, n):
    """ベクトル v を、面 n の外側から見て時計回りに90度回す。"""
    d = sum(a * b for a, b in zip(v, n))
    cr = (n[1] * v[2] - n[2] * v[1], n[2] * v[0] - n[0] * v[2], n[0] * v[1] - n[1] * v[0])
    return tuple(n[i] * d - cr[i] for i in range(3))


def _face_perm(face):
    n = NORMALS[face]
    perm = list(range(54))  # new[i] = old[perm[i]]
    for i, (p, nn) in enumerate(STICKERS):
        if sum(a * b for a, b in zip(p, n)) == 1:
            perm[_INDEX[(_quarter(p, n), _quarter(nn, n))]] = i
    return perm


PERMS = {}
for _f in FACES:
    _p = _face_perm(_f)
    _p2 = [_p[i] for i in _p]
    PERMS[_f], PERMS[_f + "2"], PERMS[_f + "'"] = _p, _p2, [_p2[i] for i in _p]

# スライス回転(中央の層)。標準規約: M は L、E は D、S は F と同じ向き。
# 値は「その手を時計回りと見る軸ベクトル」で、中央層(軸座標0)だけを回す。
SLICE_AXES = {"M": NORMALS["L"], "E": NORMALS["D"], "S": NORMALS["F"]}
SLICE_MOVES = [f + s for f in SLICE_AXES for s in ("", "2", "'")]
MANUAL_MOVES = MOVES + SLICE_MOVES  # 手動操作で使える手(解法の探索は MOVES のみ)


def _slice_perm(letter):
    n = SLICE_AXES[letter]
    perm = list(range(54))
    for i, (p, nn) in enumerate(STICKERS):
        if sum(a * b for a, b in zip(p, n)) == 0:
            perm[_INDEX[(_quarter(p, n), _quarter(nn, n))]] = i
    return perm


for _f in SLICE_AXES:
    _p = _slice_perm(_f)
    _p2 = [_p[i] for i in _p]
    PERMS[_f], PERMS[_f + "2"], PERMS[_f + "'"] = _p, _p2, [_p2[i] for i in _p]


def apply(state, moves):
    if isinstance(moves, str):
        moves = moves.split()
    for m in moves:
        state = "".join(state[i] for i in PERMS[m])
    return state


def inverse(moves):
    return [m[0] + {"": "'", "'": "", "2": "2"}[m[1:]] for m in reversed(moves)]


def _rotation_perms():
    """キューブ全体の回転24通りの置換。new[i] = old[perm[i]]。"""
    perms = []
    for axes in permutations(range(3)):
        # 軸の入れ替えの偶奇(行列式の符号の一部)
        parity = sum(axes[i] > axes[j] for i in range(3) for j in range(i + 1, 3)) % 2
        for signs in ((sx, sy, sz) for sx in (1, -1) for sy in (1, -1) for sz in (1, -1)):
            if (1 if parity == 0 else -1) * signs[0] * signs[1] * signs[2] != 1:
                continue  # 行列式 -1 は鏡像なので除く
            def rot(v):
                return tuple(signs[i] * v[axes[i]] for i in range(3))
            perm = list(range(54))
            for i, (p, nn) in enumerate(STICKERS):
                perm[_INDEX[(rot(p), rot(nn))]] = i
            perms.append(perm)
    return perms


_ROTATIONS = _rotation_perms()
_CENTERS = [i * 9 + 4 for i in range(6)]


def normalize_orientation(state):
    """センターが正位置に来るよう全体の向きをそろえた状態を返す。

    スライス回転でセンターが移動した状態は、そのままでは解法計算
    (to_cubies)ができない。全体回転24通りからセンターが
    U R F D L B の位置に来るものを選ぶ。既に正位置ならそのまま。
    """
    if all(state[_CENTERS[i]] == FACES[i] for i in range(6)):
        return state
    for perm in _ROTATIONS:
        rotated = "".join(state[i] for i in perm)
        if all(rotated[_CENTERS[i]] == FACES[i] for i in range(6)):
            return rotated
    raise CubeError("センターの色の並びが実物ではありえない配置です。入力を確認してください。")


# ---------------------------------------------------------------- パーツ表現
CORNERS = [(8, 9, 20), (6, 18, 38), (0, 36, 47), (2, 45, 11),
           (29, 26, 15), (27, 44, 24), (33, 53, 42), (35, 17, 51)]
EDGES = [(5, 10), (7, 19), (3, 37), (1, 46), (32, 16), (28, 25),
         (30, 43), (34, 52), (23, 12), (21, 41), (50, 39), (48, 14)]


class CubeError(ValueError):
    pass


def _parity(p):
    return sum(p[i] > p[j] for i in range(len(p)) for j in range(i + 1, len(p))) % 2


def to_cubies(state):
    """54文字 -> (cp, co, ep, eo)。ありえない状態なら CubeError。"""
    def find(slots, size, label):
        perm, ori = [], []
        solved = [tuple(SOLVED[i] for i in s) for s in slots]
        for slot in slots:
            cols = tuple(state[i] for i in slot)
            for j, ref in enumerate(solved):
                hit = [o for o in range(size) if all(cols[(o + k) % size] == ref[k] for k in range(size))]
                if hit:
                    perm.append(j)
                    ori.append(hit[0])
                    break
            else:
                where = "・".join(FACE_JA[FACES[i // 9]] for i in slot)
                raise CubeError(f"{where}の面にまたがる{label}の色の組み合わせが存在しません。入力を確認してください。")
        missing = set(range(len(slots))) - set(perm)
        if missing:
            raise CubeError(f"同じ{label}が2個入力されています。色の入力ミスがあります。")
        return perm, ori

    if len(state) != 54 or any(state.count(f) != 9 for f in FACES):
        raise CubeError("各色がちょうど9マスになるように入力してください。")
    cp, co = find(CORNERS, 3, "角パーツ")
    ep, eo = find(EDGES, 2, "辺パーツ")
    if sum(co) % 3:
        raise CubeError("角パーツが1個だけねじれた状態です。色の入力ミスか、実物の角がねじれています。")
    if sum(eo) % 2:
        raise CubeError("辺パーツが1個だけ裏返った状態です。色の入力ミスか、実物の辺が裏返っています。")
    if _parity(cp) != _parity(ep):
        raise CubeError("2個のパーツだけが入れ替わった状態です。色の入力ミスか、組み立て間違いです。")
    return cp, co, ep, eo


def from_cubies(cp, co, ep, eo):
    s = list(SOLVED)
    for slots, perm, ori, n in ((CORNERS, cp, co, 3), (EDGES, ep, eo, 2)):
        for i, slot in enumerate(slots):
            for k in range(n):
                s[slot[(ori[i] + k) % n]] = SOLVED[slots[perm[i]][k]]
    return "".join(s)


def random_state():
    """すべての状態が同じ確率で出るランダムな状態。"""
    cp, ep = random.sample(range(8), 8), random.sample(range(12), 12)
    if _parity(cp) != _parity(ep):
        ep[0], ep[1] = ep[1], ep[0]
    co = [random.randrange(3) for _ in range(7)]
    eo = [random.randrange(2) for _ in range(11)]
    co.append(-sum(co) % 3)
    eo.append(sum(eo) % 2)
    return from_cubies(cp, co, ep, eo)


def random_scramble(length=20):
    moves = []
    while len(moves) < length:
        m = random.choice(MOVES)
        if not moves or _allowed(FACES.index(moves[-1][0]), FACES.index(m[0])):
            moves.append(m)
    return moves


def _allowed(last, face):
    # 同じ面の連続と、向かい合う面の重複順(U D と D U)を省く
    return last is None or (face != last and face != last - 3)


# ---------------------------------------------------------------- 解法
MC = [to_cubies(apply(SOLVED, [m])) for m in MOVES]
P2 = [i for i, m in enumerate(MOVES) if m[0] in "UD" or m.endswith("2")]
SLICES = list(combinations(range(12), 4))
SLICE_ID = {c: i for i, c in enumerate(SLICES)}
SLICE_GOAL = SLICE_ID[(8, 9, 10, 11)]
TABLE_FILE = Path(__file__).with_name("tables.npz")
_T = None


def _perm_tables(n, mids, part):
    perms = list(permutations(range(n)))
    ids = {p: i for i, p in enumerate(perms)}
    out = np.zeros((len(perms), len(mids)), np.int32)
    for j, m in enumerate(mids):
        mv = part(MC[m])
        for i, p in enumerate(perms):
            out[i, j] = ids[tuple(p[k] for k in mv)]
    return out


def _ori_table(n, mod, pi, oi):
    size = mod ** (n - 1)
    out = np.zeros((size, 18), np.int32)
    for x in range(size):
        o, v = [], x
        for _ in range(n - 1):
            o.append(v % mod)
            v //= mod
        o.append(-sum(o) % mod)
        for m in range(18):
            new = [(o[MC[m][pi][i]] + MC[m][oi][i]) % mod for i in range(n - 1)]
            out[x, m] = sum(d * mod ** i for i, d in enumerate(new))
    return out


def _prune(a, b, goal_a, goal_b):
    """2つの座標を組にした「ゴールまでの最少手数」表を幅優先探索で作る。"""
    na, nb = len(a), len(b)
    dist = np.full(na * nb, 255, np.uint8)
    dist[goal_a * nb + goal_b] = 0
    d = 0
    while True:
        front = np.nonzero(dist == d)[0]
        if not front.size:
            return dist
        x, y = np.divmod(front, nb)
        for m in range(a.shape[1]):
            nxt = a[x, m] * nb + b[y, m]
            dist[nxt[dist[nxt] == 255]] = d + 1
        d += 1


def tables(progress=None):
    """計算用の表を用意する(初回だけ作成して tables.npz に保存)。"""
    global _T
    if _T:
        return _T
    say = progress or (lambda s: None)
    data = None
    if TABLE_FILE.exists():
        try:
            data = dict(np.load(TABLE_FILE))
        except Exception:
            data = None
    if data is None:
        say("初回のみ: 計算用の表を作成中(数十秒)…")
        twist = _ori_table(8, 3, 0, 1)
        flip = _ori_table(12, 2, 2, 3)
        sl = np.zeros((495, 18), np.int32)
        for i, c in enumerate(SLICES):
            for m in range(18):
                ep = MC[m][2]
                sl[i, m] = SLICE_ID[tuple(k for k in range(12) if ep[k] in c)]
        cperm = _perm_tables(8, P2, lambda c: c[0])
        eperm = _perm_tables(8, P2, lambda c: c[2][:8])
        sperm = _perm_tables(4, P2, lambda c: [e - 8 for e in c[2][8:]])
        data = dict(
            twist=twist, flip=flip, slice=sl, cperm=cperm, eperm=eperm, sperm=sperm,
            p_twist=_prune(twist, sl, 0, SLICE_GOAL), p_flip=_prune(flip, sl, 0, SLICE_GOAL),
            p_cperm=_prune(cperm, sperm, 0, 0), p_eperm=_prune(eperm, sperm, 0, 0))
        try:
            np.savez_compressed(TABLE_FILE, **data)
        except OSError:
            pass
    _T = {k: (v.tobytes() if k.startswith("p_") else v.tolist()) for k, v in data.items()}
    return _T


_PERM8 = {p: i for i, p in enumerate(permutations(range(8)))}
_PERM4 = {p: i for i, p in enumerate(permutations(range(4)))}


def solve(state, seconds=3.0, progress=None):
    """state を完成させる手順(手のリスト)を返す。seconds の間、短い手順を探し続ける。

    スライス回転でセンターがずれた状態は、まず全体の向きを正規化してから
    解く。返る手順は正規化後の向きが基準(完成状態は SOLVED)。
    """
    state = normalize_orientation(state)
    cp, co, ep, eo = to_cubies(state)
    if state == SOLVED:
        return []
    T = tables(progress)
    if progress:
        progress("手順を探しています…")
    twist_t, flip_t, slice_t = T["twist"], T["flip"], T["slice"]
    cperm_t, eperm_t, sperm_t = T["cperm"], T["eperm"], T["sperm"]
    p_twist, p_flip, p_cperm, p_eperm = T["p_twist"], T["p_flip"], T["p_cperm"], T["p_eperm"]
    face_of = [m // 3 for m in range(18)]
    best = [None, 31]  # [手順, 手数]
    start = time.time()
    path = []

    class Done(Exception):
        pass

    def check_time():
        if best[0] is not None and time.time() - start > seconds:
            raise Done

    def phase2(c, e, s, left, last, out):
        if left == 0:
            return c == 0 and e == 0 and s == 0
        for j, m in enumerate(P2):
            f = face_of[m]
            if not _allowed(last, f):
                continue
            c2, e2, s2 = cperm_t[c][j], eperm_t[e][j], sperm_t[s][j]
            if p_cperm[c2 * 24 + s2] >= left or p_eperm[e2 * 24 + s2] >= left:
                continue
            out.append(m)
            if phase2(c2, e2, s2, left - 1, f, out):
                return True
            out.pop()
        return False

    def try_phase2():
        check_time()
        a, b = cp, ep
        for m in path:
            a = [a[k] for k in MC[m][0]]
            b = [b[k] for k in MC[m][2]]
        c = _PERM8[tuple(a)]
        e = _PERM8[tuple(b[:8])]
        s = _PERM4[tuple(x - 8 for x in b[8:])]
        h = max(p_cperm[c * 24 + s], p_eperm[e * 24 + s])
        last = face_of[path[-1]] if path else None
        for d in range(h, min(best[1] - len(path), 13)):
            out = []
            if phase2(c, e, s, d, last, out):
                best[0], best[1] = path + out, len(path) + d
                return

    def phase1(tw, fl, sl, left, last):
        if left == 0:
            if tw == 0 and fl == 0 and sl == SLICE_GOAL and (not path or path[-1] not in P2):
                try_phase2()
            return
        for m in range(18):
            f = face_of[m]
            if not _allowed(last, f):
                continue
            t2, f2, s2 = twist_t[tw][m], flip_t[fl][m], slice_t[sl][m]
            if p_twist[t2 * 495 + s2] >= left or p_flip[f2 * 495 + s2] >= left:
                continue
            path.append(m)
            phase1(t2, f2, s2, left - 1, f)
            path.pop()

    tw = sum(o * 3 ** i for i, o in enumerate(co[:7]))
    fl = sum(o * 2 ** i for i, o in enumerate(eo[:11]))
    sl = SLICE_ID[tuple(i for i in range(12) if ep[i] >= 8)]
    try:
        for depth in range(0, 21):
            if depth >= best[1]:
                break
            check_time()
            phase1(tw, fl, sl, depth, None)
    except Done:
        pass
    if best[0] is None:
        raise RuntimeError("手順が見つかりませんでした。")
    result = [MOVES[m] for m in best[0]]
    assert apply(state, result) == SOLVED
    return result
