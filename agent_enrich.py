import json
import os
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
    """使用 Tavily 搜尋過去 24-72 小時的重大新聞與財報風險"""
    if not TAVILY_API_KEY:
        return "（未設定 TAVILY_API_KEY，略過即時新聞搜尋）"

    url = "https://api.tavily.com/search"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": f"{ticker} stock news earnings lawsuit downgrade guidance",
        "search_depth": "basic",
        "max_results": 3,
        "days": 3,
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
    """呼叫 LLM 產出白話操作劇本、風險標籤與 SEO FAQ（嚴格與定量數據對齊）"""
    ticker = signal["ticker"]
    spot = signal.get("spot_price")
    dcf = signal.get("dcf") or {}
    csp = signal.get("best_csp")

    val_method = dcf.get("valuation_method") or "DCF"
    is_eps_fallback = "EPS" in val_method
    val_term = "預估獲利（16 倍本益比）估算的參考價" if is_eps_fallback else "現金流折現（DCF）估算的合理價"

    if csp:
        csp_instruction = (
            f"參考 Put 合約：到期日 {csp.get('expiration')}、履約價 ${csp.get('strike')}、"
            f"純權利金年化 {csp.get('premium_yield_ann_pct')}%、加上短期美債利息後約 {csp.get('combined_yield_ann_pct')}%。"
            f"請用白話說明「用現金擔保賣出 Put 收權利金，跌破則低價接股」的邏輯。"
        )
    else:
        csp_instruction = (
            "【重要限制】今日無符合流動性/條件的賣 Put 合約 (best_csp 為空)。"
            "請絕對不要建議或編造任何履約價、到期日或年化報酬率，"
            "在 trade_thesis 中明確說明「今日無符合條件之選擇權合約，建議僅觀察股價變化或等待波動放大」。"
        )

    prompt = f"""你是一位擅長把複雜金融概念講成白話的美股分析師。請使用平易近人、一般投資人也看得懂的繁體中文，針對 {ticker} 產出結構化 JSON 分析。
（避免使用「認沽期權」「波動率溢價」「Theta 衰退」等生硬術語，請改用「賣出 Put 收權利金」等日常說法。）

已知定量數據：
- 現價：${spot}
- 估值方式：{val_method}（請務必稱此數字為「{val_term}」，若為 EPS 備援則絕對不可寫成「DCF」！）
- 估算合理價：${dcf.get('intrinsic_value')}
- 折價幅度（安全邊際）：{dcf.get('margin_of_safety_pct')}%
- {csp_instruction}

近期新聞摘要：
{news_text}

風險分級（risk_flag）嚴格定義（請勿過度警示）：
- "HIGH"：僅限「未來 7 天內有財報公布、重大訴訟、SEC/監管調查、下市或破產危機」。
- "MEDIUM"：一般分析師目標價/評等調整、短期股價波動、產業雜音、客戶集中度討論。
- "LOW"：近期無重大負面事件與財報干擾。

請嚴格回傳合法 JSON，不要包含 Markdown 程式碼區塊，欄位如下：
{{
  "risk_flag": "HIGH" | "MEDIUM" | "LOW",
  "risk_note": "簡短一句話白話說明風險或近期焦點",
  "trade_thesis": "2~3 句白話分析（必須與上述估值方式及有無 Put 合約完全一致）",
  "seo_faqs": [
    {{"q": "問題1", "a": "回答1"}},
    {{"q": "問題2", "a": "回答2"}}
  ]
}}"""

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": "你只輸出合法的 JSON 物件，不包含任何多餘文字或 Markdown 標記。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        parsed = json.loads(content)
        return {
            "risk_flag": str(parsed.get("risk_flag", "MEDIUM")).upper(),
            "risk_note": str(parsed.get("risk_note", "近期無重大異常摘要。")),
            "trade_thesis": str(parsed.get("trade_thesis", "暫無分析。")),
            "seo_faqs": parsed.get("seo_faqs", []) if isinstance(parsed.get("seo_faqs"), list) else [],
        }
    except Exception as e:
        print(f"   ⚠️ LLM 解析失敗 ({ticker}): {e}")
        return {
            "risk_flag": "MEDIUM",
            "risk_note": "AI 新聞風險解析暫時無法使用，請自行留意近期財報與新聞。",
            "trade_thesis": f"LLM 解析失敗：{str(e)[:120]}",
            "seo_faqs": [],
        }


def main():
    if not os.path.exists(INPUT_PATH):
        raise FileNotFoundError(f"找不到 {INPUT_PATH}，請先執行 fetch_and_calc.py")

    with open(INPUT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    top_5: List[Dict] = data.get("top_5_signals", [])
    print(f"[{datetime.now(timezone.utc).isoformat()}] 開始對 Top {len(top_5)} 標的進行 AI 新聞與劇本增強...")

    client = None
    if LLM_API_KEY:
        client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)
    else:
        print("⚠️ 未設定 LLM_API_KEY，將略過 LLM 增強。")

    enriched: List[Dict] = []
    for sig in top_5:
        t = sig["ticker"]
        print(f" -> 增強 {t} ...")
        news_text = fetch_recent_news(t)
        if client:
            ai_analysis = enrich_signal_with_llm(client, sig, news_text)
        else:
            ai_analysis = {
                "risk_flag": "MEDIUM",
                "risk_note": "未設定 LLM_API_KEY。",
                "trade_thesis": "請設定 LLM_API_KEY 以啟用 AI 交易劇本生成。",
                "seo_faqs": [],
            }
        item = dict(sig)
        item["recent_news"] = news_text
        item["ai_analysis"] = ai_analysis
        enriched.append(item)

    report = {
        "generated_at_utc": data.get("generated_at_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        "market_regime": data.get("market_regime"),
        "model_assumptions": data.get("model_assumptions", {}),
        "top_5_enriched": enriched,
        "all_watchlist": data.get("all_watchlist", []),
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"✅ 成功產出 {OUTPUT_PATH}（共 {len(enriched)} 檔）。")


if __name__ == "__main__":
    main()
