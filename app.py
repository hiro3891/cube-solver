"""3Dキューブパズル解法ビューア(Web版)。  python app.py で起動。"""
import base64
import io
import os
import secrets
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, render_template, request, send_file, session, url_for

import cube
import render

# 同梱フォントを最優先にする(render.py は変更せず、候補リストに足すだけ)
render._FONTS.insert(0, str(Path(__file__).with_name("fonts") / "cube-jp.otf"))
render.font.cache_clear()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

SIZE = (960, 540)
ANIM_FRAMES = int(os.environ.get("ANIM_FRAMES", "4"))      # 1手の途中の絵の枚数
FREEMIUM = os.environ.get("FREEMIUM") == "1"               # 1 にすると無料版の制限が有効
FREE_SOLVES_PER_DAY = 3
HISTORY_LIMIT = 200                                        # Cookie の容量(約4KB)に収める


# ---------------------------------------------------------------- 収益化設定(環境変数)
SITE_NAME = os.environ.get("SITE_NAME", "3Dキューブパズル解法ビューア")
SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")          # 例 https://cube-solver.onrender.com
ADSENSE_PUB_ID = os.environ.get("ADSENSE_PUB_ID", "")
GA_MEASUREMENT_ID = os.environ.get("GA_MEASUREMENT_ID", "")          # 例 G-XXXXXXXXXX          # 例 ca-pub-1234567890123456
ADSENSE_SLOT_TOP = os.environ.get("ADSENSE_SLOT_TOP", "")
ADSENSE_SLOT_SIDE = os.environ.get("ADSENSE_SLOT_SIDE", "")
ADSENSE_SLOT_VIDEO = os.environ.get("ADSENSE_SLOT_VIDEO", "")
AFFILIATE_URL = os.environ.get("AFFILIATE_URL", "")            # Amazon/楽天等のアフィリエイトリンク
AFFILIATE_LABEL = os.environ.get("AFFILIATE_LABEL", "おすすめのキューブを見る")
PREMIUM_KEYS = {k.strip() for k in os.environ.get("PREMIUM_KEYS", "").split(",") if k.strip()}
PREMIUM_BUY_URL = os.environ.get("PREMIUM_BUY_URL", "")        # Stripe Payment Link / Lemon Squeezy 等
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "")
OPERATOR_NAME = os.environ.get("OPERATOR_NAME", "gdgsks")

@app.context_processor
def inject_site():
    return dict(site_name=SITE_NAME, site_url=SITE_URL, adsense_pub_id=ADSENSE_PUB_ID, ga_measurement_id=GA_MEASUREMENT_ID,
                slot_top=ADSENSE_SLOT_TOP, slot_side=ADSENSE_SLOT_SIDE, slot_video=ADSENSE_SLOT_VIDEO,
                affiliate_url=AFFILIATE_URL, affiliate_label=AFFILIATE_LABEL,
                premium_buy_url=PREMIUM_BUY_URL, contact_email=CONTACT_EMAIL,
                operator_name=OPERATOR_NAME, freemium=FREEMIUM)

_solve_lock = threading.Lock()
_video_lock = threading.Lock()
_jobs = {}   # 動画の作成状況(gunicorn は worker 1 で動かすこと)


class UserError(Exception):
    pass


def defaults():
    return dict(scheme=dict(render.SCHEMES["世界配色"]), state=cube.SOLVED, start=cube.SOLVED,
                moves=[], index=0, history=[], view=list(render.MAIN_VIEW), speed="ふつう",
                key_mode="view", show_guide=True, is_premium=False)


def load():
    for k, v in defaults().items():
        session.setdefault(k, v)
    return session


# ---------------------------------------------------------------- 描画
def faces(s):
    """入力の記号 -> 固定の面"""
    if s["key_mode"] == "view":
        return render.screen_faces(tuple(s["view"]))
    return {f: f for f in cube.FACES}


# 固定の面 -> その面と同じ向きのスライス(向きが逆の面は反転フラグ付き)
_SLICE_OF_FACE = {"L": ("M", False), "R": ("M", True),
                  "D": ("E", False), "U": ("E", True),
                  "F": ("S", False), "B": ("S", True)}
# 画面上のスライスキー -> 基準にする画面の面(M は左、E は下、S は正面と同じ向き)
_SLICE_BASE = {"M": "L", "E": "D", "S": "F"}


def _flip_suffix(suffix):
    return {"": "'", "'": "", "2": "2"}[suffix]


def slice_move(s, letter, suffix):
    """画面基準のスライスキー(m/e/s)を、固定の面基準の手に直す。"""
    base, flip = _SLICE_OF_FACE[faces(s)[_SLICE_BASE[letter]]]
    return base + (_flip_suffix(suffix) if flip else suffix)


def shown(s, move):
    if move[0] in cube.SLICE_AXES:
        for letter in _SLICE_BASE:
            for suffix in ("", "'", "2"):
                if slice_move(s, letter, suffix) == move:
                    return letter + suffix
    return next(k for k, v in faces(s).items() if v == move[0]) + move[1:]


def jpeg(s, move=None, t=0.0):
    moves, index = s["moves"], s["index"]
    if move is None and index < len(moves):
        move = moves[index]
    if moves and index < len(moves):
        m = moves[index]
        title, sub, note = m, render.how(m), f"{index + 1} / {len(moves)} 手"
    elif moves:
        title, sub, note = "完成!", "", f"全{len(moves)}手"
    else:
        last = s["history"][-1][1] if s["history"] else ""
        title = last or "CUBE"
        sub = render.how(last) if last else ("そろっています" if s["state"] == cube.SOLVED else "")
        note = "手動操作"
    guide = {v: k for k, v in faces(s).items()} if s["show_guide"] else None
    img = render.draw_frame(s["state"], s["scheme"], move=move, t=t, title=title, subtitle=sub,
                            note=note, moves=moves, index=index, view=tuple(s["view"]),
                            size=SIZE, ss=1, guide=guide)
    buf = io.BytesIO()
    img.quantize(colors=256).save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def turn_frames(s, move):
    return [jpeg(s, move, render.ease(i / (ANIM_FRAMES + 1))) for i in range(1, ANIM_FRAMES + 1)]


# ---------------------------------------------------------------- 操作
def set_state(s, state):
    s.update(state=state, start=state, moves=[], index=0, history=[])


def manual(s, move, label=None):
    if move not in cube.MANUAL_MOVES:
        raise UserError("不明な操作です")
    cleared = bool(s["moves"])
    s.update(moves=[], index=0)
    frames = turn_frames(s, move)
    s["history"] = (s["history"] + [[move, label or move]])[-HISTORY_LIMIT:]
    s["state"] = cube.apply(s["state"], [move])
    return frames, "手で回したので解き方を消しました" if cleared else ""


def do_solve(s):
    """解法を計算して手順を返す。無料版の回数制限もここで確認する。"""
    today = date.today().isoformat()
    day, used = s.get("solve_count", [today, 0])
    used = used if day == today else 0
    if FREEMIUM and not s["is_premium"] and used >= FREE_SOLVES_PER_DAY:
        raise UserError(f"無料版の解法計算は1日{FREE_SOLVES_PER_DAY}回までです")
    # スライス回転でセンターがずれている場合は、全体の向きをそろえた状態に
    # 置き換えてから解く(見た目は同じキューブが正しい向きに回っただけ)
    s["state"] = cube.normalize_orientation(s["state"])
    with _solve_lock:
        moves = cube.solve(s["state"], seconds=2.0)
    s["solve_count"] = [today, used + 1]
    return moves


def set_cells(s, cells):
    if not isinstance(cells, list) or len(cells) != 54 or any(c not in render.COLORS for c in cells):
        raise UserError(f"未入力のマスがあります。全部で54マス入力してください。")
    centers = {f: cells[i * 9 + 4] for i, f in enumerate(cube.FACES)}
    if len(set(centers.values())) != 6:
        raise UserError("中央の6マスは、すべて違う色にしてください。")
    if FREEMIUM and not s["is_premium"] and centers not in render.SCHEMES.values():
        raise UserError("無料版の配色は世界配色と日本配色のみです")
    face_of = {color: f for f, color in centers.items()}
    state = "".join(face_of[c] for c in cells)
    cube.to_cubies(state)
    s["scheme"] = centers
    set_state(s, state)


def handle(s, d):
    """1つの操作を実行し、(アニメーションの絵, メッセージ, 追加情報) を返す。"""
    kind = d.get("type")
    frames, message, extra = [], "", {}
    if kind == "random":
        set_state(s, cube.random_state())
        message = "ランダムな状態にしました"
    elif kind == "scramble":
        seq = cube.random_scramble()
        set_state(s, cube.apply(cube.SOLVED, seq))
        message = "完成した実物をこの順に回すと同じ状態になります: " + " ".join(seq)
    elif kind == "reset":
        set_state(s, cube.SOLVED)
        message = "完成状態に戻しました"
    elif kind == "solve":
        before = s["state"]
        moves = do_solve(s)
        s.update(start=s["state"], moves=moves, index=0, history=[])
        message = f"{len(moves)}手でそろいます" if moves else "すでにそろっています"
        if s["state"] != before:
            message = "真ん中を回したので向きをそろえました。" + message
    elif kind == "step":
        if s["index"] < len(s["moves"]):
            m = s["moves"][s["index"]]
            frames = turn_frames(s, m)
            s["state"] = cube.apply(s["state"], [m])
            s["index"] += 1
    elif kind == "step_back":
        if s["index"] > 0:
            m = cube.inverse([s["moves"][s["index"] - 1]])[0]
            s["index"] -= 1
            frames = turn_frames(s, m)
            s["state"] = cube.apply(s["state"], [m])
    elif kind == "rewind":
        if s["moves"]:
            s.update(state=s["start"], index=0)
    elif kind == "manual":
        m = str(d.get("move", ""))
        if m[1:] not in ("", "'", "2") or (m[:1] not in cube.FACE_JA and m[:1] not in cube.SLICE_AXES):
            raise UserError("不明な操作です")
        move = slice_move(s, m[0], m[1:]) if m[0] in cube.SLICE_AXES else faces(s)[m[0]] + m[1:]
        frames, message = manual(s, move, m)
    elif kind == "undo":
        if s["history"]:
            m = cube.inverse([s["history"][-1][0]])[0]
            frames = turn_frames(s, m)
            s["history"] = s["history"][:-1]
            s["state"] = cube.apply(s["state"], [m])
    elif kind == "drag":          # ドラッグの出だし: マス上なら回転、それ以外は視点
        x, y, dx, dy = (float(d[k]) for k in ("x", "y", "dx", "dy"))
        hit = render.pick_sticker(x, y, tuple(s["view"]))
        if hit:
            extra["kind"] = "turn"
            move = render.flick_move(hit[0], hit[1], dx, dy)
            if move:
                frames, message = manual(s, move, shown(s, move))
        else:
            extra["kind"] = "view"
            rotate(s, dx, dy)
    elif kind == "view":
        rotate(s, float(d["dx"]), float(d["dy"]))
    elif kind == "reset_view":
        s["view"] = list(render.MAIN_VIEW)
    elif kind == "set":
        set_cells(s, d.get("cells"))
        message = "入力した状態にしました"
    elif kind == "options":
        if d.get("speed") in render.SPEEDS:
            s["speed"] = d["speed"]
        if d.get("key_mode") in ("view", "fixed"):
            s["key_mode"] = d["key_mode"]
        if "show_guide" in d:
            s["show_guide"] = bool(d["show_guide"])
    elif kind != "init":
        raise UserError("不明な操作です")
    return frames, message, extra


def rotate(s, dx, dy):
    yaw, pitch = s["view"]
    s["view"] = [(yaw + dx * 0.5) % 360, max(-80.0, min(80.0, pitch + dy * 0.5))]


# ---------------------------------------------------------------- ルート
@app.get("/")
def index():
    return render_template("index.html", colors=render.COLORS, schemes=render.SCHEMES,
                           speeds=list(render.SPEEDS), face_ja=cube.FACE_JA, net=render.NET)



PAGES = {
    "guide": ("使い方", "手元のキューブを入力して解き方を計算し、1手ずつ再生する方法を説明します。"),
    "beginner": ("初心者向け解法ガイド", "3x3キューブをそろえる考え方、記号の読み方、つまずきやすいポイントを解説します。"),
    "notation": ("回転記号の読み方", "U・R・F・D・L・Bとプライム、2の意味を図解感覚で説明します。"),
    "about": ("運営者情報", "このサイトの運営者と目的について。"),
    "privacy": ("プライバシーポリシー", "Cookie、広告、アフィリエイトに関する取り扱いについて。"),
    "contact": ("お問い合わせ", "不具合報告やご意見の送り先について。"),
    "premium": ("プレミアム版", "解法回数無制限、動画保存、自由配色が使えるプレミアム版の案内と解除方法。"),
}

@app.get("/<page>")
def static_page(page):
    if page not in PAGES:
        return ("見つかりません", 404)
    title, desc = PAGES[page]
    return render_template("page.html", page=page, title=title, description=desc)

@app.post("/premium/unlock")
def premium_unlock():
    key = (request.form.get("key") or "").strip()
    s = load()
    if key and key in PREMIUM_KEYS:
        s["is_premium"] = True
        s.modified = True
        return redirect(url_for("static_page", page="premium", unlocked=1))
    return redirect(url_for("static_page", page="premium", error=1))

@app.get("/ads.txt")
def ads_txt():
    if not ADSENSE_PUB_ID:
        return Response("", mimetype="text/plain")
    pub = ADSENSE_PUB_ID.replace("ca-", "")
    return Response(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", mimetype="text/plain")

@app.get("/robots.txt")
def robots_txt():
    lines = ["User-agent: *", "Allow: /"]
    if SITE_URL:
        lines.append(f"Sitemap: {SITE_URL}/sitemap.xml")
    return Response("\n".join(lines) + "\n", mimetype="text/plain")

@app.get("/sitemap.xml")
def sitemap_xml():
    paths = ["/"] + [f"/{p}" for p in PAGES]
    urls = "".join(f"<url><loc>{SITE_URL}{p}</loc></url>" for p in paths)
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + urls + "</urlset>", mimetype="application/xml")

@app.get("/manifest.webmanifest")
def manifest():
    return jsonify(name=SITE_NAME, short_name="キューブ解法", start_url="/", display="standalone",
                   background_color="#181a20", theme_color="#181a20",
                   icons=[{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"}])

@app.post("/api")
def api():
    s = load()
    frames, message, extra, error = [], "", {}, ""
    try:
        frames, message, extra = handle(s, request.get_json(silent=True) or {})
    except (UserError, cube.CubeError) as ex:
        error = str(ex)
    except (KeyError, ValueError, TypeError):
        error = "不正なリクエストです"
    s.modified = True
    return jsonify(image=jpeg(s), frames=frames, message=message, error=error,
                   cells=[s["scheme"][c] for c in s["state"]], index=s["index"], total=len(s["moves"]),
                   can_undo=bool(s["history"]), speed=s["speed"], key_mode=s["key_mode"],
                   show_guide=s["show_guide"], delay=sum(render.SPEEDS[s["speed"]][0::2]),
                   turn=render.SPEEDS[s["speed"]][1], **extra)


def _make_video(job, state, moves, scheme, speed):
    with _video_lock:      # 同時に作るのは1本だけ(メモリとCPUの節約)
        try:
            job["message"] = "動画を作成中…"
            render.make_video(job["path"], state, moves, scheme, speed,
                              progress=lambda i, n: job.update(message=f"動画を作成中… {i} / {n} 手"))
            job["status"] = "done"
        except Exception:
            app.logger.exception("video")
            job.update(status="error", message="動画の作成に失敗しました")


def _clean_jobs():
    for key, job in list(_jobs.items()):
        if time.time() - job["at"] > 1800 and job["status"] != "working":
            Path(job["path"]).unlink(missing_ok=True)
            _jobs.pop(key, None)


@app.post("/video")
def video():
    s = load()
    if FREEMIUM and not s["is_premium"]:
        return jsonify(error="動画保存は有料版の機能です"), 403
    _clean_jobs()
    if sum(j["status"] == "working" for j in _jobs.values()) >= 3:
        return jsonify(error="混み合っています。しばらくしてからお試しください"), 429
    try:
        if s["moves"]:
            state, moves = s["start"], s["moves"]
        else:
            moves = do_solve(s)  # 向きの正規化で state が変わることがあるので後で読む
            state = s["state"]
    except (UserError, cube.CubeError) as ex:
        return jsonify(error=str(ex)), 400
    fd, path = tempfile.mkstemp(suffix=".mp4", prefix="cube_solve_")
    os.close(fd)
    key = secrets.token_urlsafe(12)
    job = _jobs[key] = dict(path=path, status="working", message="順番を待っています…", at=time.time())
    threading.Thread(target=_make_video, daemon=True,
                     args=(job, state, list(moves), dict(s["scheme"]), s["speed"])).start()
    return jsonify(id=key)


@app.get("/video/<key>")
def video_status(key):
    job = _jobs.get(key)
    if not job:
        return jsonify(status="error", message="動画が見つかりません。もう一度保存してください"), 404
    return jsonify(status=job["status"], message=job["message"])


@app.get("/video/<key>/file")
def video_file(key):
    job = _jobs.get(key)
    if not job or job["status"] != "done":
        return jsonify(error="動画がありません"), 404
    return send_file(job["path"], as_attachment=True, download_name="cube_solve.mp4", mimetype="video/mp4")


if __name__ == "__main__":
    print("計算用の表を準備しています…")
    cube.tables(print)
    app.run(port=int(os.environ.get("PORT", "5000")), threaded=True)
