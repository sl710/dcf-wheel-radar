import os
import json
from datetime import datetime, timezone
from typing import Dict, List
import requests
from openai import OpenAI

INPUT_PATH = "data/daily_signals.json"
OUTPUT_PATH = "data/daily_report.json"

LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")


def fetch_recent_news(ticker: str) -> str:
    """使用 Tavily 搜尋過去 24-48 小時的重大新聞與財報風險"""
    if not TAVILY_API_KEY:
        return "（未設定 TAVILY_API_KEY，略過即時新聞搜尋）"

    url = "https://api.tavily.com/search"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": f"{ticker} stock news earnings lawsuit downgrade guidance",
        "search_depth": "basic",
        "max_results": 3,
        "days": 3
    }
    try:
        res = requests.post(url, json=payload, timeout=10)
        res.raise_for_status()
        results = res.json().get("results", [])
        if not results:
            return "近期無重大異常新聞。"
        snippets = [f"- {r.get('title')}: {r.get('content', '')[:120]}" for r in results]
        return "\n".join(snippets)
    except Exception as e:
        return f"新聞抓取失敗：{e}"


def enrich_signal_with_llm(client: OpenAI, signal: Dict, news_text: str) -> Dict:
    """呼叫 LLM 產出白話交易劇本、風險標籤與 SEO FAQ"""
    ticker = signal["ticker"]
    spot = signal["spot_price"]
    dcf = signal.get("dcf", {})
    csp = signal.get("best_csp") or {}

    dcf = item.get("dcf") or {}
csp = item.get("best_csp")
val_method = dcf.get("valuation_method") or "DCF"
is_eps_fallback = "EPS" in val_method
val_term = "Forward EPS 估算參考價" if is_eps_fallback else "DCF 內在價值"

if csp:
    csp_instruction = (
        f"推薦 Put 合約：到期日 {csp.get('expiration')}、履約價 ${csp.get('strike')}、"
        f"純權利金年化 {csp.get('premium_yield_ann_pct')}%、含 SGOV 年化 {csp.get('combined_yield_ann_pct')}%。"
        f"請依據此數據撰寫 Wheel 收租與接股邏輯。"
    )
else:
    csp_instruction = (
        "【重要限制】今日無符合流動性/條件的 Cash-Secured Put 合約 (best_csp 為空)。"
        "請絕對不要建議或編造任何賣出 Put 的履約價、到期日或年化報酬率，"
        "在 trade_thesis 中明確說明「今日無符合條件之選擇權合約，建議僅觀察現股估值或等待波動率放大」。"
    )

prompt = f"""
你是一位專業、嚴謹的美股量化與選擇權分析師。請使用繁體中文，針對 {item['ticker']} 產出結構化 JSON 分析。

已知定量數據：
- 現價：${item.get('spot_price')}
- 估值方式：{val_method}（請務必稱此數字為「{val_term}」，若為 EPS 備援則絕對不可寫成「DCF」！）
- 估算合理價：${dcf.get('intrinsic_value')}
- 安全邊際：{dcf.get('margin_of_safety_pct')}%
- {csp_instruction}

風險分級（risk_flag）嚴格定義（請勿過度警示）：
- "HIGH"：僅限「未來 7 天內有財報公布、重大訴訟、SEC/監管調查、下市或破產危機」。
- "MEDIUM"：一般分析師目標價/評等調整、短期股價波動、產業雜音、客戶集中度討論。
- "LOW"：近期無重大負面事件與財報干擾。

請嚴格回傳合法 JSON，包含以下欄位：
{{
  "risk_flag": "HIGH" | "MEDIUM" | "LOW",
  "risk_note": "簡短一句話說明風險或近期焦點",
  "trade_thesis": "2~3 句簡潔分析（必須與上述估值方式及有無 Put 合約完全一致）",
  "seo_faqs": [
    {{"q": "問題1", "a": "回答1"}},
    {{"q": "問題2", "a": "回答2"}}
  ]
}}
"""

    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            response_format={"type": "json_object"}
        )
        content = resp.choices[0].message.content.strip()
        return json.loads(content)
    except Exception as e:
        return {
            "risk_flag": "UNKNOWN",
            "risk_note": f"LLM 解析失敗: {e}",
            "trade_thesis": "",
            "seo_faqs": []
        }


def main():
    if not os.path.exists(INPUT_PATH):
        print(f"❌ 找不到 {INPUT_PATH}，請先執行 fetch_and_calc.py")
        return
    if not LLM_API_KEY:
        print("❌ 請先設定環境變數 LLM_API_KEY（例如 export LLM_API_KEY='...'）")
        return

    with open(INPUT_PATH, "r", encoding="utf-8") as f:
        signals_data = json.load(f)

    client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)
    top_5 = signals_data.get("top_5_signals", [])
    enriched_list: List[Dict] = []

    print(f"開始為 Top {len(top_5)} 標的進行新聞排雷與 AI 轉譯...")
    for item in top_5:
        ticker = item["ticker"]
        print(f" -> 分析 {ticker} ...", end=" ")
        news = fetch_recent_news(ticker)
        enrichment = enrich_signal_with_llm(client, item, news)
        item["ai_analysis"] = enrichment
        enriched_list.append(item)
        print("完成")

    output_payload = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_assumptions": signals_data.get("model_assumptions", {}),
        "top_5_enriched": enriched_list
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 成功產出 {OUTPUT_PATH}！準備進入階段 3（靜態網站與 GitHub Actions 排程）。")


if __name__ == "__main__":
    main()
