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

    prompt = f"""你是一位資深美股基本面與選擇權分析師。請根據以下「確定性數據」與「近期新聞」，產出結構化的繁體中文 JSON 報告。
嚴格遵守：不要捏造任何沒出現的數字，語氣冷靜專業、適合散戶與 AI Agent 直接讀取。

【股票數據】
- 代號: {ticker}
- 現價: ${spot}
- DCF 合理價: ${dcf.get('intrinsic_value')} (安全邊際: {dcf.get('margin_of_safety_pct')}%)
- 推薦 Cash-Secured Put: 到期日 {csp.get('expiration')} ({csp.get('dte')} DTE), 履約價 ${csp.get('strike')}, 損益兩平 ${csp.get('breakeven')}, 權利金年化 {csp.get('premium_yield_ann_pct')}%, 含 SGOV 綜合年化 {csp.get('combined_yield_ann_pct')}%

【近期新聞】
{news_text}

請只回傳純 JSON（不要包含 Markdown ```json 標記），欄位如下：
{{
  "risk_flag": "LOW" 或 "HIGH_EARNINGS_OR_NEWS",
  "risk_note": "一句話總結新聞/財報風險（無風險則寫近期無重大利空干擾）",
  "trade_thesis": "用 2~3 句白話說明為什麼這檔符合 DCF 安全邊際 + Wheel 收租邏輯",
  "seo_faqs": [
    {{"q": "{ticker} 目前股價被低估嗎？", "a": "根據模型數據回答..."}},
    {{"q": "操作 {ticker} Wheel 策略要注意什麼？", "a": "結合履約價折價與新聞風險回答..."}}
  ]
}}"""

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
