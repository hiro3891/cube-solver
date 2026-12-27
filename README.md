# 3Dキューブパズル解法ビューア(Web版)

## ローカルで起動
    pip install -r requirements.txt
    python app.py
ブラウザで http://localhost:5000 を開きます。

## Render.com にデプロイ
このフォルダの中身を GitHub のリポジトリに置き、Render で New > Blueprint からそのリポジトリを選びます。
render.yaml の設定が使われます。worker は必ず 1 にしてください(動画の作成状況をメモリで持つため)。

## 環境変数
- SECRET_KEY   セッションの署名鍵(render.yaml で自動生成)
- FREEMIUM=1   無料版の制限を有効にする(解法1日3回、動画保存不可、配色は2種類)。未設定なら制限なし
- ANIM_FRAMES  1手のアニメーションの枚数(既定4。遅いときは 1 や 0 にする)

## 補足
- 回数制限は Cookie で数えるため、Cookie を消すと元に戻ります。有料版の判定には、
  is_premium を立てる仕組み(決済とログイン)が別途必要です。
- fonts/cube-jp.otf は Noto Sans CJK JP Bold から必要な文字を抜き出したもの(SIL OFL 1.1)。
  画面に新しい漢字を足したら作り直してください。
