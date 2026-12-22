# DCF × Wheel Radar（全自動美股估值與選擇權雷達）

一個**零人工介入、極低成本**的自動化美股量化研究與 AEO（AI Engine Optimization）資訊站。
每天台北時間早上 **07:00**（UTC 23:00）由 GitHub Actions 自動執行，完成「數據抓取與量化計算 → LLM 新聞排雷與白話劇本生成 → 靜態網站與 `/llms.txt` 建置 → 重大異常檢查與 Email 推播 → 自動部署至 Vercel」的完整閉環。

- **Live Demo**：[https://dcf-wheel-radar.vercel.app](https://dcf-wheel-radar.vercel.app)
- **AI 爬蟲導覽 (AEO)**：[https://dcf-wheel-radar.vercel.app/llms.txt](https://dcf-wheel-radar.vercel.app/llms.txt)
- **JSON API 端點**：[https://dcf-wheel-radar.vercel.app/api/v1/latest.json](https://dcf-wheel-radar.vercel.app/api/v1/latest.json)

## 核心架構與執行流程

```text
GitHub Actions (每日 UTC 23:00 Cron 排程)
  │
  ├── 1. fetch_and_calc.py   → 抓取 ^VIX 與美股財報／選擇權鏈 (yfinance)，計算動態 WACC、兩階段 DCF（3 層 FCF 備援）與 Cash-Secured Put 條件
  ├── 2. agent_enrich.py     → 串接 Tavily 搜尋近期重大新聞 + LLM (Groq) 產出與定量數據一致的白話交易劇本、風險分級與 FAQ
  ├── 3. build_site.py       → 生成 Tailwind 靜態網頁（白話化 UX、三級風險標籤、方法論折疊區）、JSON-LD、/llms.txt 與 JSON API
  ├── 4. check_health.py     → 低噪音健康檢查（僅通報開天窗與 API／成本異常），有重大錯誤時透過 Gmail SMTP 寄信通知
  └── 5. Git Commit & Push   → 自動提交最新資料與網站至 main 分支，觸發 Vercel 即時部署
```

## 專案檔案說明

| 檔案 / 目錄 | 職責 |
| :--- | :--- |
| `fetch_and_calc.py` | 量化核心：抓取 `^VIX` 市場波動濾網、動態 WACC / 3 層 FCF 備援（缺值降級 Forward EPS）、流動性（OI ≥ 50）與月結算日檢查，並計算綜合排序 |
| `agent_enrich.py` | AI 轉譯層：透過 Tavily 檢索過去 3 天新聞風險，交由 LLM 輸出結構化 JSON，並強制約束文案與估值方式／有無 Put 合約完全一致 |
| `build_site.py` | 發布層：產出響應式首頁、個股專頁（`/stock/*.html`）、`/llms.txt` 與 `/api/v1/latest.json`，含全站白話化呈現、紅／黃／綠三級風險分色、方法論折疊區與免責強化 |
| `check_health.py` | 監控層：採低噪音原則，僅在核心報告遺失、首頁開天窗（< 3 檔）或觸發 API／額度錯誤時透過 Gmail SMTP 發送異常通知信 |
| `.github/workflows/daily_radar.yml` | 自動化排程：定義每日 Cron 執行環境、Secrets 注入與自動 `git push` 權限 |
| `data/` | 每日產出的中繼與最終報告 JSON（`daily_signals.json`、`daily_report.json`） |
| `public/` | 由 `build_site.py` 建置、供 Vercel 直接託管的靜態網站與 API 輸出目錄 |

## 本地執行與環境變數

所有敏感金鑰均透過 **GitHub Encrypted Secrets** 注入，程式碼內無寫死任何 API Key：

| 變數名稱 | 說明 | 必填 |
| :--- | :--- | :---: |
| `LLM_API_KEY` | OpenAI 相容 API 金鑰（目前使用 Groq） | 是 |
| `LLM_BASE_URL` | API 端點（例如 `[https://api.groq.com/openai/v1](https://api.groq.com/openai/v1)`） | 是 |
| `LLM_MODEL` | 模型 ID（例如 `llama-3.3-70b-versatile`） | 是 |
| `TAVILY_API_KEY` | 用於檢索近期財報／訴訟風險的搜尋 API Key | 選填 |
| `SITE_URL` | 正式網域（預設 `[https://dcf-wheel-radar.vercel.app](https://dcf-wheel-radar.vercel.app)`） | 選填 |
| `ALERT_EMAIL_USER` | 異常通知寄件用 Gmail 地址 | 選填 |
| `ALERT_EMAIL_PASS` | Gmail 16 位「應用程式密碼」（不含空格） | 選填 |
| `ALERT_EMAIL_TO` | 異常通知收件信箱（預設同 `ALERT_EMAIL_USER`） | 選填 |

## 免責聲明

本專案所有數據、估值模型與 AI 生成之分析內容，均由自動化程式依據公開資訊產出，**僅供量化研究、系統架構與 AI 應用技術展示之用，不構成任何投資建議或買賣邀約**。
