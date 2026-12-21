# DCF × Wheel Radar（全自動美股估值與選擇權雷達）

一個**零人工介入、極低成本**的自動化美股量化研究與 AEO（AI Engine Optimization）資訊站。  
每天台北時間早上 **07:00**（UTC 23:00）由 GitHub Actions 自動執行，完成「數據抓取與量化計算 → LLM 新聞排雷與劇本生成 → 靜態網站與 `/llms.txt` 建置 → 自動部署至 Vercel」的完整閉環。

- **Live Demo**：https://dcf-wheel-radar.vercel.app
- **AI 爬蟲導覽 (AEO)**：https://dcf-wheel-radar.vercel.app/llms.txt
- **JSON API 端點**：https://dcf-wheel-radar.vercel.app/api/v1/latest.json

---

## 核心架構與執行流程

```text
GitHub Actions (每日 UTC 23:00 Cron 排程)
  │
  ├── 1. fetch_and_calc.py   → 抓取美股財報與選擇權鏈 (yfinance)，計算兩階段 DCF 與 Black-Scholes Put Delta
  ├── 2. agent_enrich.py     → 串接 Tavily 搜尋近期重大新聞 + LLM (Groq) 產出繁體中文交易劇本、風險標籤與 FAQ
  ├── 3. build_site.py       → 生成 Tailwind 靜態網頁、Schema.org JSON-LD、/llms.txt 與唯讀 JSON API
  └── 4. Git Commit & Push   → 自動提交最新資料與網站至 main 分支，觸發 Vercel 即時部署
```

---

## 專案檔案說明

| 檔案 / 目錄 | 職責 |
| :--- | :--- |
| `fetch_and_calc.py` | 量化核心：兩階段 DCF 合理價計算、Cash-Secured Put (Wheel 起手式) 篩選與綜合年化報酬率排序 |
| `agent_enrich.py` | AI 轉譯層：透過 Tavily 檢索過去 3 天新聞風險，交由 LLM 輸出結構化 JSON（交易劇本、風險標籤、SEO FAQ） |
| `build_site.py` | 發布層：產出響應式首頁、個股專頁（`/stock/*.html`）、`/llms.txt` 與 `/api/v1/latest.json` |
| `.github/workflows/daily_radar.yml` | 自動化排程：定義每日 Cron 執行環境與自動 `git push` 權限 |
| `data/` | 每日產出的中繼與最終報告 JSON（`daily_signals.json`、`daily_report.json`） |
| `public/` | 由 `build_site.py` 建置、供 Vercel 直接託管的靜態網站與 API 輸出目錄 |

---

## 本地執行與環境變數

所有敏感金鑰均透過 **GitHub Encrypted Secrets** 注入，程式碼內無寫死任何 API Key：

| 變數名稱 | 說明 | 必填 |
| :--- | :--- | :--- |
| `LLM_API_KEY` | OpenAI 相容 API 金鑰（目前使用 Groq） | 是 |
| `LLM_BASE_URL` | API 端點（例如 `https://api.groq.com/openai/v1`） | 是 |
| `LLM_MODEL` | 模型 ID（例如 `openai/gpt-oss-120b`） | 是 |
| `TAVILY_API_KEY` | 用於檢索近期財報／訴訟風險的搜尋 API Key | 選填 |
| `SITE_URL` | 正式網域（預設 `https://dcf-wheel-radar.vercel.app`） | 選填 |

---

## 免責聲明

本專案所有數據、估值模型與 AI 生成之分析內容，均由自動化程式依據公開資訊產出，**僅供量化研究、系統架構與 AI 應用技術展示之用，不構成任何投資建議或買賣邀約**。
