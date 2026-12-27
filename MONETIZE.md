# 収益化ガイド(登録料ゼロ構成)

この版は、初期費用なしで収益化できる形に改修済みです。コードを触らず、環境変数を設定するだけで有効化できます。

## 追加・変更したもの
- 解説ページ: /guide(使い方) /beginner(初心者ガイド) /notation(回転記号)
- 必須ページ: /about(運営者情報) /privacy(プライバシーポリシー) /contact(お問い合わせ)
- /premium: プレミアム案内とライセンスキー解除フォーム
- SEO: title/description/canonical/OGP、/robots.txt、/sitemap.xml
- PWA: /manifest.webmanifest、アイコン、Service Worker(ホーム画面に追加可能)
- AdSense: 環境変数を入れると広告コードと /ads.txt が自動で出る
- アフィリエイト枠(PR表記付き)、X/LINEシェアボタン

## 環境変数(Renderの Environment で設定)
| 変数 | 内容 |
|---|---|
| FREEMIUM | `1` で無料版制限を有効化(解法1日3回・動画保存不可・配色2種) |
| SITE_URL | 公開URL。例 `https://cube-solver.onrender.com`(末尾スラッシュなし) |
| SITE_NAME | サイト名(省略可) |
| OPERATOR_NAME | 運営者名(省略時 gdgsks) |
| CONTACT_EMAIL | お問い合わせ先メール(公開されます。専用アドレス推奨) |
| ADSENSE_PUB_ID | 例 `ca-pub-1234567890123456` |
| ADSENSE_SLOT_TOP / _SIDE / _VIDEO | 広告ユニットのスロットID(3枠分) |
| AFFILIATE_URL | Amazon/楽天等のアフィリエイトリンク |
| AFFILIATE_LABEL | リンク文言(省略可) |
| PREMIUM_BUY_URL | Stripe Payment Link / Lemon Squeezy等の購入ページURL |
| PREMIUM_KEYS | ライセンスキーをカンマ区切りで。例 `key-aaaa,key-bbbb` |

## 手順(すべて初期費用ゼロ)
1. GitHubにこのフォルダを置き、Renderで New > Blueprint からデプロイ(plan: free)。
   - 無料プランは15分無アクセスで停止し、復帰に約1分かかる。まず反応を見る用途には十分。
2. Renderの環境変数に FREEMIUM=1、SITE_URL、CONTACT_EMAIL を設定して再デプロイ。
3. Google AdSenseに登録し、サイトを追加して審査を受ける。
   - 審査用に解説ページとプライバシーポリシーを用意済み。合格後に ADSENSE_PUB_ID とスロットIDを設定。
   - 注意: 無料サブドメイン(onrender.com)では審査に通らない場合がある。その場合は
     Cloudflare Pages等への静的化移行か、独自ドメイン取得(年1,000円前後)を検討。
4. Amazonアソシエイト等に登録し、キューブ商品のアフィリエイトリンクを AFFILIATE_URL に設定。
5. プレミアム販売: Stripe Payment Link(初期費用なし・売れた分だけ手数料)等で商品を作り、
   PREMIUM_BUY_URL に設定。購入者には PREMIUM_KEYS に登録したキーを渡す
   (Stripeの「購入後のメッセージ」やメールで送る運用)。
   - キーはCookieに解除状態を保存する簡易方式。共有されると無効化できないため、
     価格は低め(数百円)にし、キーは定期的に入れ替える運用が無難。
6. 集客: 解法動画(MP4)をX/YouTubeショートに投稿してサイトへ誘導。
   解説ページは検索流入用。記事を増やすほどAdSense審査・収益に有利。

## 注意
- 「ルービックキューブ」は商標。サイト名・タイトルでは「3Dキューブパズル」等の表現を維持すること。
- 広告・アフィリエイトにはPR表記が必要(枠に表示済み)。
- 収益はアクセス数に比例する。まず公開して反応を見るのが先。
