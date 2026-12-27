"""Pillow でキューブを描く。GUI と動画は同じ描画を使う。"""
import math
import os
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

import cube

COLORS = {
    "白": (245, 245, 245), "黄": (255, 215, 0), "赤": (205, 30, 45),
    "橙": (255, 125, 0), "青": (0, 90, 200), "緑": (0, 160, 75),
}
# 面の順 U R F D L B
SCHEMES = {
    "世界配色": dict(zip("URFDLB", ["白", "赤", "緑", "黄", "橙", "青"])),
    "日本配色": dict(zip("URFDLB", ["白", "赤", "緑", "青", "橙", "黄"])),
}

MAIN_VIEW = (-35.0, 28.0)          # 左右の角度, 上下の角度
BACK_VIEW = (145.0, -28.0)         # 反対側(下・後ろ・左が見える)
BG = (24, 26, 33)

# 持ち方を固定したまま回すときの言い方
HOW = {
    "R": "右の列を上(奥)へ回す", "R'": "右の列を下(手前)へ回す",
    "L": "左の列を下(手前)へ回す", "L'": "左の列を上(奥)へ回す",
    "U": "上の段を左へ回す", "U'": "上の段を右へ回す",
    "D": "下の段を右へ回す", "D'": "下の段を左へ回す",
    "F": "正面の面を時計回りに回す", "F'": "正面の面を反時計回りに回す",
    "B": "後ろの面を回す(上の列は左へ)", "B'": "後ろの面を回す(上の列は右へ)",
    # スライス回転。M は L、E は D、S は F と同じ向き
    "M": "真ん中の列を下(手前)へ回す", "M'": "真ん中の列を上(奥)へ回す",
    "E": "真ん中の段を右へ回す", "E'": "真ん中の段を左へ回す",
    "S": "真ん中の面を時計回りに回す", "S'": "真ん中の面を反時計回りに回す",
}
SLICE_JA = {"M": "真ん中の列", "E": "真ん中の段", "S": "真ん中の面"}


def how(move):
    if move.endswith("2"):
        name = SLICE_JA.get(move[0]) or f"{cube.FACE_JA[move[0]]}の面"
        return f"{name}を180度回す(2回)"
    return HOW[move]


_FONTS = [
    "C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/YuGothB.ttc", "C:/Windows/Fonts/msgothic.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
]


@lru_cache(maxsize=64)
def font(size):
    for p in _FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


# ---------------------------------------------------------------- 3D
def _rot_axis(v, n, ang):
    """v を軸 n の周りに ang ラジアン回す(右ねじ方向)。"""
    c, s = math.cos(ang), math.sin(ang)
    d = sum(a * b for a, b in zip(v, n)) * (1 - c)
    cr = (n[1] * v[2] - n[2] * v[1], n[2] * v[0] - n[0] * v[2], n[0] * v[1] - n[1] * v[0])
    return tuple(v[i] * c + cr[i] * s + n[i] * d for i in range(3))


def _camera(v, yaw, pitch):
    a, b = math.radians(yaw), math.radians(pitch)
    x, y, z = v
    x, z = x * math.cos(a) + z * math.sin(a), -x * math.sin(a) + z * math.cos(a)
    y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
    return x, y, z


def turn_angle(move):
    """その手の回転角(面の外側から見て時計回りが負)。"""
    return {"": -90, "'": 90, "2": -180}[move[1:]] * math.pi / 180


def draw_cube(d, state, scheme, center, scale, view, move=None, t=0.0):
    yaw, pitch = view
    cx, cy = center

    def proj(p):
        x, y, _ = _camera(p, yaw, pitch)
        return cx + x * scale, cy - y * scale

    axis = (cube.NORMALS.get(move[0]) or cube.SLICE_AXES[move[0]]) if move else None
    ang = turn_angle(move) * t if move else 0.0

    # 箱に分けて奥から描く。各グループは
    # (含む層の軸座標の集合, 回るか, 軸方向の範囲(下限, 上限), 奥行き判定用の中心)
    # 面の手: 回る層(軸座標1)+残り全部。スライス: 中央層(0)+両側の層の3分割。
    if move and t > 0:
        k = next(i for i in range(3) if axis[i])
        sign = axis[k]
        if move[0] in cube.SLICE_AXES:
            groups = [({v}, v == 0, (v - 0.5, v + 0.5), v) for v in (-1, 0, 1)]
        else:
            groups = [({1}, True, (0.5, 1.5), 1), ({0, -1}, False, (-1.5, 0.5), -0.5)]
        depth = _camera(axis, yaw, pitch)[2]
        groups.sort(key=lambda g: depth * g[3])
    else:
        groups = [(None, False, None, 0)]

    for layers, rotating, span, _center in groups:
        lo, hi = [-1.5] * 3, [1.5] * 3
        if span is not None:
            a, b = sorted(sign * v for v in span)  # 軸座標 -> 実際の座標成分
            lo[k], hi[k] = a, b

        def tf(p, rotate=rotating):
            return _rot_axis(p, axis, ang) if rotate else p

        # 黒い本体
        for i in range(3):
            for s in (-1, 1):
                n = [0, 0, 0]
                n[i] = s
                if _camera(tf(tuple(n)), yaw, pitch)[2] <= 1e-6:
                    continue
                u, v = [j for j in range(3) if j != i]
                pts = []
                for a, b in ((lo[u], lo[v]), (hi[u], lo[v]), (hi[u], hi[v]), (lo[u], hi[v])):
                    p = [0, 0, 0]
                    p[i], p[u], p[v] = (hi[i] if s > 0 else lo[i]), a, b
                    pts.append(proj(tf(tuple(p))))
                d.polygon(pts, fill=(12, 12, 14))
        # ステッカー
        for idx, (pos, nor) in enumerate(cube.STICKERS):
            if layers is not None and sum(a * b for a, b in zip(pos, axis)) not in layers:
                continue
            facing = _camera(tf(nor), yaw, pitch)[2]
            if facing <= 1e-6:
                continue
            i = next(j for j in range(3) if nor[j])
            u, v = [j for j in range(3) if j != i]
            pts = []
            r, cut = 0.44, 0.07
            for a, b in ((-r + cut, -r), (r - cut, -r), (r, -r + cut), (r, r - cut),
                         (r - cut, r), (-r + cut, r), (-r, r - cut), (-r, -r + cut)):
                p = [pos[0], pos[1], pos[2]]
                p[i] += 0.501 * nor[i]
                p[u] += a
                p[v] += b
                pts.append(proj(tf(tuple(p))))
            shade = 0.72 + 0.28 * min(1.0, facing * 1.3)
            col = tuple(int(c * shade) for c in COLORS[scheme[state[idx]]])
            d.polygon(pts, fill=col)


def draw_arrow(d, center, scale, view, move, width):
    """回す面の上に、回転方向の矢印を描く。"""
    yaw, pitch = view
    n = cube.NORMALS.get(move[0]) or cube.SLICE_AXES[move[0]]
    a = (0, 1, 0) if not n[1] else (0, 0, 1)
    b = (n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0])
    sweep = turn_angle(move) if move.endswith("2") else turn_angle(move) * 2.4
    sweep = math.copysign(min(abs(sweep), math.radians(250)), sweep)
    # 隠れている面の矢印は、キューブの外に離して描く
    # スライスは中央面の周りに、キューブを囲む大きな矢印を描く
    hidden = _camera(n, yaw, pitch)[2] <= 0
    if move[0] in cube.SLICE_AXES:
        dist, radius = 0, 2.0
    else:
        dist, radius = (2.35, 0.75) if hidden else (1.75, 1.05)
    pts = []
    for i in range(31):
        th = math.radians(90) - sweep / 2 + sweep * i / 30
        p = tuple(n[j] * dist + (a[j] * math.cos(th) + b[j] * math.sin(th)) * radius for j in range(3))
        x, y, _ = _camera(p, yaw, pitch)
        pts.append((center[0] + x * scale, center[1] - y * scale))
    (x0, y0), (x1, y1) = pts[-3], pts[-1]
    ux, uy = x1 - x0, y1 - y0
    norm = math.hypot(ux, uy) or 1
    ux, uy, h = ux / norm, uy / norm, width * 2.6
    head = [(x1 + ux * h, y1 + uy * h), (x1 - uy * h * 0.75, y1 + ux * h * 0.75),
            (x1 + uy * h * 0.75, y1 - ux * h * 0.75)]
    for w, col in ((width + width // 2, (20, 20, 20)), (width, (255, 60, 220))):
        d.line(pts, fill=col, width=w, joint="curve")
        d.polygon(head, fill=col, outline=(20, 20, 20))


def screen_faces(view):
    """今の視点で 上・右・正面…に見える面。{画面上の面: 固定の面}"""
    cam = {f: _camera(n, *view) for f, n in cube.NORMALS.items()}
    up = max(cam, key=lambda f: cam[f][1])
    un = cube.NORMALS[up]
    front = max((f for f in cam if sum(a * b for a, b in zip(cube.NORMALS[f], un)) == 0),
                key=lambda f: cam[f][2])
    fn = cube.NORMALS[front]
    right_n = (un[1] * fn[2] - un[2] * fn[1], un[2] * fn[0] - un[0] * fn[2], un[0] * fn[1] - un[1] * fn[0])
    face_of = {n: f for f, n in cube.NORMALS.items()}
    neg = lambda n: tuple(-v for v in n)
    return {"U": up, "D": face_of[neg(un)], "F": front, "B": face_of[neg(fn)],
            "R": face_of[right_n], "L": face_of[neg(right_n)]}


# 描画(1280x720 基準)上の、手前の図と反対側の図の (中心, 1マスの大きさ)
MAIN_AT, BACK_AT = ((390, 368), 88), ((1010, 250), 46)


def _inside(x, y, pts):
    hit = False
    for i, (x1, y1) in enumerate(pts):
        x2, y2 = pts[(i + 1) % len(pts)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def pick_sticker(x, y, view):
    """クリック位置のステッカー。戻り値は (番号, その図の視点) または None。"""
    for (center, scale), v in ((MAIN_AT, view), (BACK_AT, (view[0] + 180, -view[1]))):
        for idx, (pos, nor) in enumerate(cube.STICKERS):
            if _camera(nor, *v)[2] <= 0.05:
                continue
            i = next(j for j in range(3) if nor[j])
            a, b = [j for j in range(3) if j != i]
            pts = []
            for du, dv in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
                p = list(pos)
                p[i] += 0.5 * nor[i]
                p[a] += du
                p[b] += dv
                q = _camera(p, *v)
                pts.append((center[0] + q[0] * scale, center[1] - q[1] * scale))
            if _inside(x, y, pts):
                return idx, v
    return None


# 軸の番号 -> その軸のスライスの文字(中央層の手)
_SLICE_OF_AXIS = {0: "M", 1: "E", 2: "S"}


def flick_move(idx, view, dx, dy):
    """ステッカーを (dx, dy) 方向にはじいたときの手。中央の列はスライス回転。"""
    pos, nor = cube.STICKERS[idx]
    best, score = None, 0.0
    for a in range(3):
        if nor[a]:
            continue
        layer = pos[a]
        if layer:
            n = tuple(layer if i == a else 0 for i in range(3))
            letter = next(f for f, m in cube.NORMALS.items() if m == n)
        else:
            # スライスの軸ベクトル(M=左向き等)。"" はその軸から見て時計回りで、
            # 面の手と同じ score の符号判定がそのまま使える
            letter = _SLICE_OF_AXIS[a]
            n = cube.SLICE_AXES[letter]
        p = [pos[i] + 0.5 * nor[i] for i in range(3)]
        # 軸 n を時計回りに回すとき、点 p が動く向き
        vel = (-(n[1] * p[2] - n[2] * p[1]), -(n[2] * p[0] - n[0] * p[2]), -(n[0] * p[1] - n[1] * p[0]))
        q = _camera(vel, *view)
        s = (dx * q[0] - dy * q[1]) / (math.hypot(q[0], q[1]) or 1)
        if abs(s) > abs(score):
            score = s
            best = letter
    return best and best + ("" if score > 0 else "'")


def draw_guide(d, view, labels, S):
    """キューブの周りに「どのキーでどの面が回るか」を描く。labels は {固定の面: キー}。"""
    (cx, cy), scale = MAIN_AT
    pt = lambda p: (S(cx + _camera(p, *view)[0] * scale), S(cy - _camera(p, *view)[1] * scale))
    for face, key in labels.items():
        n = cube.NORMALS[face]
        visible = _camera(n, *view)[2] > 0.05
        x, y = pt(tuple(v * 2.5 for v in n))
        col = (255, 225, 90) if visible else (120, 128, 150)
        if visible:
            d.line([pt(tuple(v * 1.5 for v in n)), (x, y)], fill=col, width=S(3))
            # 時計回り(Shiftなし)の向きを示す小さな矢印
            a = (0, 1, 0) if not n[1] else (0, 0, 1)
            b = (n[1] * a[2] - n[2] * a[1], n[2] * a[0] - n[0] * a[2], n[0] * a[1] - n[1] * a[0])
            arc = [pt(tuple(n[j] * 1.53 + (a[j] * math.cos(th) + b[j] * math.sin(th)) * 0.34 for j in range(3)))
                   for th in (math.radians(200 - 13 * i) for i in range(21))]
            d.line(arc, fill=(20, 20, 20), width=S(9), joint="curve")
            d.line(arc, fill=(255, 255, 255), width=S(4), joint="curve")
            (x0, y0), (x1, y1) = arc[-3], arc[-1]
            L = math.hypot(x1 - x0, y1 - y0) or 1
            ux, uy, h = (x1 - x0) / L, (y1 - y0) / L, S(11)
            d.polygon([(x1 + ux * h, y1 + uy * h), (x1 - uy * h * .7, y1 + ux * h * .7),
                       (x1 + uy * h * .7, y1 - ux * h * .7)], fill=(255, 255, 255), outline=(20, 20, 20))
        r = S(24)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(40, 44, 58), outline=col, width=S(3))
        d.text((x, y), key, font=font(S(30)), fill=col, anchor="mm")
        d.text((x, y + r + S(2)), cube.FACE_JA[key] + ("" if visible else "(奥)"), font=font(S(17)),
               fill=col, anchor="ma", stroke_width=S(2), stroke_fill=BG)


# 展開図上の各面の左上(マス単位)
NET = {"U": (3, 0), "L": (0, 3), "F": (3, 3), "R": (6, 3), "B": (9, 3), "D": (3, 6)}


def draw_frame(state, scheme, move=None, t=0.0, title="", subtitle="", note="",
               moves=(), index=0, view=MAIN_VIEW, size=(1280, 720), ss=2, guide=None):
    """1フレーム分の画像を作る。moves[index] がこれから回す手。"""
    k = size[0] / 1280 * ss
    img = Image.new("RGB", (size[0] * ss, size[1] * ss), BG)
    d = ImageDraw.Draw(img)
    S = lambda v: int(round(v * k))
    P = lambda x, y: (S(x), S(y))
    text = lambda x, y, s, px, col=(235, 235, 240), anchor="la": d.text(P(x, y), s, font=font(S(px)), fill=col, anchor=anchor)

    text(40, 18, title, 64, (255, 225, 90))
    text(230, 36, subtitle, 34)
    text(1240, 30, note, 28, (160, 170, 190), "ra")

    c_main, sc_main = P(*MAIN_AT[0]), S(MAIN_AT[1])
    draw_cube(d, state, scheme, c_main, sc_main, view, move, t)
    back = (view[0] + 180, -view[1])
    c_back, sc_back = P(*BACK_AT[0]), S(BACK_AT[1])
    d.rounded_rectangle([P(800, 90), P(1220, 390)], radius=S(16), outline=(70, 76, 92), width=S(2))
    text(1010, 104, "反対側から見た図(下・後ろ・左)", 20, (160, 170, 190), "ma")
    draw_cube(d, state, scheme, c_back, sc_back, back, move, t)
    if move:
        draw_arrow(d, c_main, sc_main, view, move, S(11))
        draw_arrow(d, c_back, sc_back, back, move, S(6))

    if guide:
        draw_guide(d, view, guide, S)

    # 展開図
    cell, ox, oy = 23, 872, 400
    for fi, f in enumerate(cube.FACES):
        fx, fy = NET[f]
        for i in range(9):
            x, y = ox + (fx + i % 3) * cell, oy + (fy + i // 3) * cell
            d.rectangle([P(x, y), P(x + cell - 2, y + cell - 2)], fill=COLORS[scheme[state[fi * 9 + i]]])
    hold = f"持ち方: {scheme['U']}が上、{scheme['F']}が正面(ずっと固定)"
    text(40, 100, hold, 24, (150, 210, 255))

    # 手順一覧(2段まで。長いときは現在位置の周りを表示)
    if moves:
        per = 16
        first = max(0, (index // per) * per - (per if index // per else 0))
        for n, m in enumerate(moves[first:first + per * 2]):
            i = first + n
            x, y = 40 + (n % per) * 75, 612 + (n // per) * 50
            cur = i == index
            d.rounded_rectangle([P(x, y), P(x + 68, y + 42)], radius=S(8),
                                fill=(255, 225, 90) if cur else (52, 57, 72))
            col = (20, 20, 20) if cur else (110, 115, 130) if i < index else (235, 235, 240)
            text(x + 34, y + 21, m, 26, col, "mm")
    return img.reduce(ss) if ss > 1 else img


# ---------------------------------------------------------------- 動画
# (回す前に矢印を見せる秒数, 回転の秒数, 回した後の秒数)
SPEEDS = {"ゆっくり": (1.6, 1.2, 0.8), "ふつう": (1.0, 0.8, 0.4), "はやい": (0.4, 0.4, 0.15)}


def ease(t):
    return t * t * (3 - 2 * t)


def make_video(path, state, moves, scheme, speed="ゆっくり", fps=30, size=(1280, 720), progress=None):
    import imageio_ffmpeg

    before, turn, after = SPEEDS[speed]
    writer = imageio_ffmpeg.write_frames(str(path), size, fps=fps, codec="libx264",
                                         pix_fmt_out="yuv420p", macro_block_size=8)
    writer.send(None)

    def put(img, seconds):
        data = img.tobytes()
        for _ in range(max(1, round(seconds * fps))):
            writer.send(data)

    total = len(moves)
    try:
        put(draw_frame(state, scheme, title="START", subtitle="手元のキューブをこの状態・向きにします",
                       note=f"全{total}手", moves=moves, size=size), 4.0)
        cur = state
        for i, m in enumerate(moves):
            args = dict(title=m, subtitle=how(m), note=f"{i + 1} / {total} 手", moves=moves,
                        index=i, size=size)
            put(draw_frame(cur, scheme, move=m, **args), before)
            frames = max(2, round(turn * fps * (1.4 if m.endswith("2") else 1)))
            for n in range(1, frames):
                put(draw_frame(cur, scheme, move=m, t=ease(n / frames), **args), 1 / fps)
            cur = cube.apply(cur, [m])
            put(draw_frame(cur, scheme, **args), after)
            if progress:
                progress(i + 1, total)
        put(draw_frame(cur, scheme, title="完成!" if cur == cube.SOLVED else "END",
                       subtitle="おつかれさまでした", moves=moves, index=total, size=size), 4.0)
    finally:
        writer.close()
