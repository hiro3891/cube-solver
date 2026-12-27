"""3Dキューブパズル解法ビューア(Web版)。  python app.py で起動。"""
import json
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

FREEMIUM = os.environ.get("FREEMIUM") == "1"               # 1 にすると無料版の制限が有効
FREE_SOLVES_PER_DAY = 3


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


def load():
    session.setdefault("is_premium", False)
    return session


# ---------------------------------------------------------------- 解法計算
def do_solve(s, state):
    """状態文字列を受け取り (正規化後の状態, 手順) を返す。無料版の回数制限もここで確認する。"""
    if not isinstance(state, str) or len(state) != 54 or any(c not in cube.FACES for c in state):
        raise UserError("不正なリクエストです")
    today = date.today().isoformat()
    day, used = s.get("solve_count", [today, 0])
    used = used if day == today else 0
    if FREEMIUM and not s["is_premium"] and used >= FREE_SOLVES_PER_DAY:
        raise UserError(f"無料版の解法計算は1日{FREE_SOLVES_PER_DAY}回までです")
    # スライス回転でセンターがずれている場合は、全体の向きをそろえてから解く
    state = cube.normalize_orientation(state)
    cube.to_cubies(state)   # 実物でありえない状態はここで弾く
    with _solve_lock:
        moves = cube.solve(state, seconds=2.0)
    s["solve_count"] = [today, used + 1]
    return state, moves



# ---------------------------------------------------------------- SEO/AEO(FAQ・構造化データ)
# FAQ は表示と FAQPage 構造化データで共用し、内容を一致させる
FAQ = [
    ("3×3キューブの解き方を計算してくれる無料ツールはありますか？",
     "このサイトがそのツールです。手元のキューブ（いわゆるルービックキューブ型の3×3キューブ）の色を入力すると、そろえる手順を計算して1手ずつ3D表示で再生できます。登録不要で、ブラウザだけで使えます。"),
    ("色を入力するだけで、そろえ方が分かりますか？",
     "はい。「手元のキューブ入力」で展開図に54マスの色を写して「解き方を計算」を押すと、手順が表示されます。各手には「右の列を上へ回す」のような日本語の説明が付くので、回転記号が読めなくても実物のキューブを同じように回せます。"),
    ("何手くらいでそろえられますか？",
     "二段階アルゴリズムで計算しており、ランダムに崩れた状態でもおおむね21手前後でそろう手順が得られます。手順は1手ずつ進めたり戻したり、自動再生したりできます。"),
    ("登録やインストールは必要ですか？",
     "不要です。アカウント登録なしで、スマホ・PCのブラウザからそのまま使えます。無料版では解法計算は1日3回までで、回数無制限・動画保存・自由配色はプレミアム版の機能です。"),
    ("スマホでも使えますか？",
     "はい。スマホのブラウザで動作し、マスをはじくドラッグ操作で列を回したり、視点を回したりできます。真ん中の列・段・面（M・E・S）もドラッグやキーで回せます。"),
    ("入力したのに解けない、エラーが出るのはなぜですか？",
     "色の写し間違いが一番多い原因です。各色が9マスずつになっているか、裏側の面を含めて確認してください。キューブを分解して組み直した場合など、物理的に解けない配置になっている場合もエラーになります。"),
    ("解法を動画で保存できますか？",
     "プレミアム版では、解法の再生をMP4動画として保存できます。自分の解法をSNSに投稿したり、後で見返したりするのに使えます。"),
    ("初心者でも使えますか？キューブのそろえ方の考え方も知りたいです。",
     "初心者向けに、層ごとにそろえる考え方を解説した「初心者ガイド」と、U・R・Fなどの「回転記号の読み方」ページを用意しています。まず解法ビューアで自分のキューブの手順を見て流れを体感するのがおすすめです。"),
]

def _json_ld(data):
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

def index_json_ld():
    url = SITE_URL + "/" if SITE_URL else "/"
    app_ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": SITE_NAME,
        "url": url,
        "applicationCategory": "UtilitiesApplication",
        "operatingSystem": "Web browser",
        "inLanguage": "ja",
        "description": "手元の3x3キューブの色を入力すると、そろえる手順を計算して1手ずつ3D表示で再生できる無料ツール。登録不要。",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "JPY"},
    }
    if SITE_URL:
        app_ld["image"] = SITE_URL + "/static/ogp.png"
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in FAQ
        ],
    }
    return [_json_ld(app_ld), _json_ld(faq_ld)]

def page_json_ld(page, title, description):
    url = f"{SITE_URL}/{page}" if SITE_URL else f"/{page}"
    home = SITE_URL + "/" if SITE_URL else "/"
    page_ld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": f"{title} | {SITE_NAME}",
        "url": url,
        "description": description,
        "inLanguage": "ja",
        "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": home},
    }
    crumbs_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": home},
            {"@type": "ListItem", "position": 2, "name": title, "item": url},
        ],
    }
    return [_json_ld(page_ld), _json_ld(crumbs_ld)]

# ---------------------------------------------------------------- ルート
@app.get("/")
def index():
    return render_template("index.html", speeds=list(render.SPEEDS),
                           face_ja=cube.FACE_JA, is_premium=load()["is_premium"],
                           faq=FAQ, json_ld=index_json_ld())



PAGES = {
    "guide": ("使い方｜キューブの色を入力して解き方を計算する方法", "手元の3x3キューブの色を入力して解き方を計算し、1手ずつ3D表示で再生する方法を説明します。登録不要・無料。"),
    "beginner": ("初心者向け解法ガイド｜3x3キューブのそろえ方", "3x3キューブをそろえる考え方（層ごとの手順）、つまずきやすいポイントを初心者向けに解説します。"),
    "notation": ("回転記号の読み方｜U・R・F・D・L・Bの意味", "キューブの手順で使う回転記号U・R・F・D・L・Bと、プライム・2の意味を説明します。"),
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
    return render_template("page.html", page=page, title=title, description=desc,
                           json_ld=page_json_ld(page, title, desc))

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
    lastmod = date.today().isoformat()
    urls = "".join(f"<url><loc>{SITE_URL}{p}</loc><lastmod>{lastmod}</lastmod></url>"
                   for p in paths)
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + urls + "</urlset>", mimetype="application/xml")

@app.get("/manifest.webmanifest")
def manifest():
    return jsonify(name=SITE_NAME, short_name="キューブ解法", start_url="/", display="standalone",
                   background_color="#181a20", theme_color="#181a20",
                   icons=[{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"}])

@app.post("/api/solve")
def api_solve():
    s = load()
    try:
        state, moves = do_solve(s, (request.get_json(silent=True) or {}).get("state"))
    except (UserError, cube.CubeError) as ex:
        return jsonify(error=str(ex)), 400
    s.modified = True
    return jsonify(state=state, moves=moves)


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
    d = request.get_json(silent=True) or {}
    state, moves = d.get("state"), d.get("moves") or []
    scheme, speed = d.get("scheme"), d.get("speed")
    if speed not in render.SPEEDS:
        speed = "ふつう"
    if not (isinstance(scheme, dict) and set(scheme) == set(cube.FACES)
            and all(v in render.COLORS for v in scheme.values())
            and len(set(scheme.values())) == 6):
        scheme = dict(render.SCHEMES["世界配色"])
    if not (isinstance(moves, list) and len(moves) <= 100
            and all(m in cube.MANUAL_MOVES for m in moves)):
        return jsonify(error="不正なリクエストです"), 400
    try:
        if moves:
            if not (isinstance(state, str) and len(state) == 54
                    and all(c in cube.FACES for c in state)):
                return jsonify(error="不正なリクエストです"), 400
        else:
            state, moves = do_solve(s, state)   # 手順がなければ解法計算から
            s.modified = True
    except (UserError, cube.CubeError) as ex:
        return jsonify(error=str(ex)), 400
    fd, path = tempfile.mkstemp(suffix=".mp4", prefix="cube_solve_")
    os.close(fd)
    key = secrets.token_urlsafe(12)
    job = _jobs[key] = dict(path=path, status="working", message="順番を待っています…", at=time.time())
    threading.Thread(target=_make_video, daemon=True,
                     args=(job, state, list(moves), dict(scheme), speed)).start()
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
