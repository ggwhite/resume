# Resume — 網頁版履歷

## 專案概述
張育誠的網頁版履歷：捲動敘事式單頁網站，旁邊的 three.js 舞台把每一段故事「演出來」；另有一頁式、可機器讀取的 PDF（英文／繁中）。
Repo: git@github.com:ggwhite/resume.git

## 技術棧
- Vue 3（`<script setup>`）+ Vite
- three.js（動態 import，首屏文字不等它）
- vue-router 4（history mode；build 時每條公開路由預先產生靜態 HTML，瀏覽器再 hydrate）
- 手寫 CSS（`src/styles/site.css`），不使用 Tailwind
- 字型：Bricolage Grotesque／Hanken Grotesk／JetBrains Mono（@fontsource-variable，自架）；中文用系統字型

## 指令
```bash
npm run dev      # 開發模式
npm run build    # 打包輸出至 docs/，並預先產生每條路由的靜態頁（scripts/prerender.mjs）
npm run preview  # 預覽 production build
npm run pdf      # 重新產生兩份 PDF（自己啟動 dev server，寫入 public/ 並複製到 docs/）
npm run og       # 重新產生連結預覽圖 public/og.{en,zh-tw}.png（文字與 site.hero 同步）
npm run test:scenes # 檢查每個場景的封包都走完全程（改 src/gl/scenes.js 後一律跑）
```

## PDF 產生
- `npm run pdf` 需要 Python Playwright（`pip install playwright && playwright install chromium`）。
- 從 dev server 的 `/pdf`、`/pdf/zh-tw`（不在正式 build 裡）產生 `public/WhiteChang-Resume.{en,zh-tw}.pdf`，並複製到 `docs/`。
- 腳本一律檢查：每份剛好 1 頁；以 PDFKit（`scripts/pdf-text.swift`）抽出的文字去掉空白後必須與頁面文字完全相同（順序一致），且英數單字不可被拆開。任一項不過就 exit 1。
- PDF 版面（`src/views/ResumePdf.vue`）NEVER 加 letter-spacing、逐字 span、canvas／WebGL 文字、多欄；一律單欄、照 DOM 順序、系統字型。
- 中文 PDF 一律用 Heiti TC，NEVER 改回 PingFang TC（Chromium 會把文字層順序打亂）。
- 電話只印在 PDF（`shared.js` 的 `phone`，只有 `ResumePdf.vue` 引用）；NEVER 放回 `contact`、網站或聊天內容。
- PDF 會印出來的欄位（about／competencies／pdfHighlights）一律用中性詞，全份只保留一次「線上遊戲平台」；要附已確認的成果，停掉的 POC 放最後。
- PDF 只印「紀錄」欄位（about／competencies／aiWorkflow／experience＋pdfHighlights／project／education），不印 `site` 的創意文案。
- 內容超過一頁時調 `ResumePdf.vue` 的字級／間距，或縮短 `pdfHighlights`。

## 部署流程
1. 內容有改：`npm run pdf`
2. `npm run build`
3. `git add docs public && git commit && git push`

GitHub Pages 從 `master` branch 的 `/docs` 資料夾提供服務。Production base path: `/resume/`
`public/portfolio/` 會原樣複製到 `docs/portfolio/`，路徑不可變動。
`public/google812824f80a8126a3.html`（使用中的帳戶）與 `public/google0dbb6642faacdb3a.html`（舊帳戶）是 Google Search Console 的擁有權驗證檔，NEVER 移除使用中的那一個。

## 目錄結構
```
src/
  data/
    shared.js        # 聯絡方式、程式語言技能、開源 repo 連結與 star 數
    en.js            # 英文內容：site（網站語氣、故事段落、場景標籤）＋紀錄欄位＋pdfHighlights
    zh-tw.js         # 中文內容，結構與 en.js 相同
  views/
    Site.vue         # 互動網站（/、/zh-tw/），只渲染資料
    ResumePdf.vue    # PDF 專用一頁式版面（/pdf、/pdf/zh-tw，只在 dev server）
  components/
    RepoDemo.vue     # 開源卡片裡的 demo：打字終端機、Jarvis README 示範錄影、遮罩切換、角色流程
    Flight.vue       # 導覽模式的飛行：掛上 scrub engine（同一個 lazy chunk），文案取 site.flight
  flight/
    base.js          # FLIGHT_BASE：片段與海報的路徑（唯一開關）
    scrub-engine.js  # 捲動對應影片時間的引擎（複製自 snacky-isle-site，ES module＋destroy＋prefetch）
  gl/
    scenes.js        # 故事場景：每個場景是一張小圖（節點＋連線）加一段迴圈腳本
    field.js         # three.js 引擎：粒子畫出場景、封包、投影 DOM 標籤與字幕、對齊 DOM slot
    portrait.js      # 大頭照的 WebGL 平面（全彩、切片進場、指標漣漪）
  styles/site.css    # 網站樣式、動態、reduced-motion 與無 WebGL fallback
  assets/
    photo.jpg        # 大頭照原檔與 PDF 用圖（全彩、已裁切、已去除 metadata）
    portrait.webp    # 網站用的縮圖，由 photo.jpg 產生：cwebp -q 82 -resize 560 700；換照片時兩個一起換。NEVER 把未裁切的原始照片加回 repo
scripts/
  generate-pdf.py    # PDF 產生與檢查
  prerender.mjs      # build 最後一步：每條路由的靜態 HTML＋title／canonical／hreflang／OG／JSON-LD（文字取 site.seo）
  generate-og.py     # 連結預覽圖
  pdf-text.swift     # 以 PDFKit 抽出 PDF 文字
```

## 場景怎麼接到內容
- 文字段落（`.step`）或區塊加 `data-scene="<key>"`；引擎取「閱讀線以上最後一個」當作目前場景，畫進最近的 `[data-stage-root]` 裡的 `.stage-slot`。
- 場景定義在 `gl/scenes.js`（節點、連線、`play(a, t)` 腳本）；標籤與字幕文字在兩個語言檔的 `site.scenes.<key>`。
- 場景一律要「演出那一段寫的事」：標籤用畫面上那段文字裡的名詞，腳本只表現來源裡有的事實（例：POC 停在 POC、Redis 事件的結果是「敏感狀態改存 process 記憶體＋Docker 隔離」）。NEVER 放純裝飾、沒有意義的形狀。
- 重複的封包一律用 `scenes.js` 的 `stream()`（只發射走得完的封包），NEVER 直接用 `% 1` 循環，否則換段時封包會在半路消失；故意停在半路的寫進該場景的 `holds`。
- 新增故事：`scenes.js` 加場景 → 兩個語言檔加 `site.scenes.<key>` → `Site.vue`（或資料的 steps／chapters）加一段 `data-scene`。
- 目前場景：words（hero，粒子逐一拼出 `site.hero.words` 的技術名稱）、race＋index（強項 1 的故事）、tamper／inject／migrate（強項 2）、delegate＋guard（強項 3）、timeline／poc／hash（經歷）、handshake（聯絡）、dust（無圖）。
- 故事場景的腳本順序一律跟文字一樣：先演「原本的情況」，再演「出了什麼事」，最後演「怎麼解／結果」；字幕（`caps`）逐段對應。
- 飛行（`Flight.vue`）只出現在導覽模式（`/tour/`、`/zh-tw/tour/`），是比喻層（夜裡的玩具港口小鎮）：事實一律只放在 `site.flight` 的 DOM 文案（每句重述 `src/data` 已有的欄位），影片本身 NEVER 帶文字；片段與海報從 `production/` 重新產生（站點、時間窗見 `production/WORLD.md`），NEVER 手改 `public/flight/`。
- 故事站（gate／port／workshop／lighthouse）用 `beats: [b1, b2, b3]` 取代 `body`：b1＝情況、b2＝問題、b3＝做法＋結果（lighthouse：問題、Jarvis、memory-mcp），每句白話、重述該故事的 `head`／`tldr`／`detail` 或 `oss.lines`，結果只用已確認的成果；兩個語言檔結構一致。時間合約：影片把每個站點片段等分三段演同一個故事（`production/WORLD.md` 的站點時間窗），引擎依片段的 `currentTime / duration` 落在第幾個三分之一顯示第幾個 beat（不看原始捲動，`linger` 下也同步）；改站點時間窗或三段演法時，beats 一律跟著對。reduced-motion 三句一起顯示。hero／pier 維持單一 `body`。
- 兩種模式由網址決定，預設是一般履歷：一般履歷 NEVER 載入飛行 chunk（`Flight.vue` 用 `defineAsyncComponent`），導覽模式 NEVER 載入 three.js。nav 的「Resume | Tour」切換、hero 的導覽按鈕、語言切換的路徑在 `site.modes`（`resumeTo`／`tourTo`）與 `site.langSwitch`（`to`／`tourTo`）；切語言保留模式、切模式保留語言。切換模式用 View Transitions 淡入淡出（reduced-motion 或不支援時直接切換），由 `router.js` 處理。

## 資料維護原則
- **履歷內容一律放 `src/data/`**；component 只負責渲染。
- 英文版與中文版保持同步、內容對等。
- `site` 的創意文案只能換說法（框架、節奏、標題、比喻），每一句都要對得上紀錄欄位、`~/ob/求職/面試故事/` 已核可的故事或 repo README 的事實；數字、職稱、日期、成果 NEVER 自行編造。
- 網站訊息結構（`site`）：hero＝職稱＋一句白話價值＋3 個佐證 chip＋行動按鈕；`bring`＝三個強項，每個強項一句白話＋故事當佐證。
- 每個故事一律兩層：白話層（`head`＝用白話寫的結果、`tldr`＝一句話，HR 與主管看得懂，NEVER 出現 collection／keyspace／SCAN 這類術語）＋工程細節層（`detail`：情況 → 問題 → 做法 → 結果，收在「工程細節」裡，可以用術語）。每個故事一定要有結果；結果只寫使用者確認過的事實。
- NEVER 在標題或副標講頁面本身（「畫面會跟著文字演」這類）。
- 標題、hero、圖上的標籤一律用中性詞（服務、使用者、平台、發放）；NEVER 出現 Lobby、玩家、獎勵、博弈這類產業色彩的詞。公司名稱與日期照實保留，遊戲相關細節只留在工作經歷紀錄（experience）裡。
- NEVER 寫「帶領／主導團隊」、NEVER 提內部專案代號；微服務／gRPC 整合與 HMAC 防竄改架構一律寫「做到 POC」。
- GitHub star 數以 `gh api repos/ggwhite/<repo>` 為準，改在 `shared.js` 的 `repos`；不到 10 顆的不顯示（memory-mcp、Jarvis 用測試數／功能當佐證）。
- 開源 demo（`RepoDemo.vue`）的指令、範例值、分頁與角色名稱一律取自各 repo README；NEVER 編造輸出或數據。Jarvis 錄影只用 repo README 的示範 session，說明要保留「非即時資料」字樣。
- 聯絡方式只用 `shared.js` 的 `contact`。

## 聊天（Ask my resume）
- 後端是 `chat/` 的 Cloudflare Worker（`chat/src/chat.js`：驗證、CORS、限流、system prompt、呼叫 Claude）；前端是 `src/components/AskResume.vue`，文案在兩個語言檔的 `site.ask`（建議問題一律能從紀錄欄位回答，en／zh 同步）。
- 回答一律只來自 `src/data/`：`chat/build-context.mjs` 把兩個語言檔寫成 `chat/src/context.json` 放進 system prompt。NEVER 在 system prompt 或 Worker 裡另寫履歷事實。
- `src/data/` 改了 → 在 `chat/` 跑 `npm run deploy`（會先重建 context.json）；只 build 網站不會更新聊天知道的內容。
- 只有 build 時設定 `VITE_CHAT_URL`（`.env.production`，Worker 網址不是機密）才會出現按鈕；只在一般履歷路由，導覽模式與 PDF／列印 NEVER 出現。
- API key 只存在 Wrangler secret `ANTHROPIC_API_KEY`；NEVER 寫進 repo、`wrangler.toml`、`.dev.vars` 或前端。本機測試一律 `.dev.vars` 設 `MOCK=1`，localhost origin 也只放 `.dev.vars`（`wrangler.toml` 只允許 GitHub Pages）。部署步驟見 `chat/README.md`。
- `build-context.mjs` 會把紀錄欄位的產業用詞改成中性詞，留下任何禁用詞（玩家、獎勵、博弈、Lobby、gaming、casino、player、reward、帶領、主導）就失敗；資料新增這類詞時在它的 `NEUTRAL` 補規則，NEVER 刪掉檢查。

## 動態與效能規則
- 一律尊重 `prefers-reduced-motion`：不跑動畫迴圈，場景只畫定格（`still` 時間點），大頭照用 `<img>`，demo 顯示最終狀態。
- 沒有 WebGL 時不下載 three.js、隱藏舞台欄；NEVER 讓 console 出現錯誤。
- pixel ratio 上限：桌機 2、手機 1.5；fps 低於約 42 自動降低。分頁隱藏時暫停。
- 窄螢幕：舞台固定在畫面上方，canvas 以 scissor 只畫在舞台範圍內，粒子不可跑到內文後面。
- 內容文字一律是真的 DOM 文字，NEVER 只畫在 canvas。唯一例外是 hero 的粒子字（裝飾、`aria-hidden`，同樣的技術名稱在 hero 職稱列與內文都有）。小字（編號、頁尾）保留深色底。

## 路由
| 路由 | 說明 |
|---|---|
| `/`（`/en`、`/legacy` 會轉址到這裡） | 英文版（一般履歷，預設） |
| `/zh-tw/`（`/legacy/zh-tw` 會轉址到這裡） | 中文版（一般履歷） |
| `/tour/` `/zh-tw/tour/` | 導覽模式（只有飛行，看完接回一般履歷） |
| `/pdf` `/pdf/zh-tw` | PDF 專用版面（只在 dev server，不進正式 build） |

- 網站在 `/resume/` 下；舊的 `/resume/#/…` 連結由 `index.html` 的小段 script 轉到對應路徑，NEVER 移除（已寄出的履歷還在用）。
- `Site.vue`、`RepoDemo.vue`、`Flight.vue` 也會在 server 端執行：`window`／`matchMedia` 只能在 `onMounted` 或事件裡讀，第一次 render 要和靜態 HTML 相同。

## 注意事項
- 容器化遷移的期間是 2026/06–2026/11（8 個平台切換到正式環境、各自在排定維護時段、沒有 rollback）；NEVER 寫平台名稱、主機，NEVER 寫「零事故」。
- 允許的成果數字：重複領取完全停止；查詢從幾分鐘降到幾百毫秒；竄改路徑關上（NEVER 寫成系統整體變安全）。NEVER 自行換算倍數。
- `photo.jpg`／`portrait.webp` 是個人照片；照片一律全彩，畫面裡不可有其他人。未裁切的原始照片已從歷史移除，NEVER 再加回來。
- `site.css` 會在 PDF 路由一起載入，PDF 版面的 class 名稱不可與它重複（例：`.contact` 曾撞名）。
