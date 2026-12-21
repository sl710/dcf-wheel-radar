import os
import json
import shutil
from datetime import datetime

INPUT_PATH = "data/daily_report.json"
OUT_DIR = "public"
STOCK_DIR = os.path.join(OUT_DIR, "stock")
API_DIR = os.path.join(OUT_DIR, "api", "v1")

SITE_URL = os.getenv("SITE_URL", "https://dcf-wheel-radar.vercel.app")


def ensure_dirs():
    os.makedirs(STOCK_DIR, exist_ok=True)
    os.makedirs(API_DIR, exist_ok=True)


def render_html_shell(title: str, description: str, body_html: str, json_ld: dict) -> str:
    ld_str = json.dumps(json_ld, ensure_ascii=False, indent=2)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta name="description" content="{description}" />
  <script src="https://cdn.tailwindcss.com"></script>
  <script type="application/ld+json">
  {ld_str}
  </script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen font-sans antialiased">
  <header class="border-b border-slate-800 bg-slate-900/60 backdrop-blur">
    <div class="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between">
      <a href="/index.html" class="text-lg font-bold tracking-tight text-emerald-400">
        DCF × Wheel 雷達站
      </a>
      <div class="text-xs text-slate-400 space-x-3">
        <a href="/llms.txt" class="hover:text-emerald-300">/llms.txt</a>
        <a href="/api/v1/latest.json" class="hover:text-emerald-300">JSON API</a>
      </div>
    </div>
  </header>
  <main class="max-w-5xl mx-auto px-4 py-8">
    {body_html}
  </main>
  <footer class="mt-12 pt-6 border-t border-slate-200 text-xs text-slate-500 text-center leading-relaxed">
  <p>
    <strong>免責聲明：</strong>本站所有數據、DCF 估值模型與 AI 生成之分析內容，均由自動化程式依據公開資訊產出，
    <strong>僅供量化研究、系統架構與 AI 應用技術展示之用，不構成任何投資建議或買賣邀約</strong>。
  </p>
  <p class="mt-1">資料來源僅供個人學習與技術展示；投資前請自行獨立評估風險。</p>
</footer>
</body>
</html>"""


def build_stock_page(item: dict, updated_at: str):
    t = item["ticker"]
    spot = item["spot_price"]
    dcf = item.get("dcf", {})
    csp = item.get("best_csp") or {}
    ai = item.get("ai_analysis", {})
    mos = dcf.get("margin_of_safety_pct")
    iv = dcf.get("intrinsic_value")
    risk_flag = ai.get("risk_flag", "UNKNOWN")
    risk_badge = (
        '<span class="px-2 py-1 text-xs rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">⚠️ 事件/財報風險</span>'
        if risk_flag != "LOW"
        else '<span class="px-2 py-1 text-xs rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">✅ 近期無重大利空</span>'
    )

    faqs = ai.get("seo_faqs", [])
    faq_html = "".join([
        f"""<div class="p-4 rounded-lg bg-slate-900 border border-slate-800">
              <h3 class="font-semibold text-slate-100 mb-1">{f.get('q', '')}</h3>
              <p class="text-sm text-slate-300 leading-relaxed">{f.get('a', '')}</p>
            </div>"""
        for f in faqs
    ])

    body = f"""
    <a href="/index.html" class="text-xs text-emerald-400 hover:underline">← 返回今日 Top 5 排行榜</a>
    <div class="mt-4 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-3xl font-bold text-white">{t} <span class="text-lg font-normal text-slate-400">現價 ${spot}</span></h1>
        <p class="text-xs text-slate-400 mt-1">資料更新時間 (UTC)：{updated_at}</p>
      </div>
      {risk_badge}
    </div>

    <div class="grid md:grid-cols-2 gap-4 mt-6">
      <div class="p-5 rounded-xl bg-slate-900 border border-slate-800">
        <h2 class="text-xs uppercase tracking-wider text-slate-400 mb-3">DCF 現金流折現估值</h2>
        <div class="text-2xl font-bold text-emerald-400">合理價 ${iv if iv is not None else 'N/A'}</div>
        <p class="text-sm text-slate-300 mt-1">安全邊際 (Margin of Safety)：<span class="font-semibold">{mos if mos is not None else 'N/A'}%</span></p>
        <p class="text-xs text-slate-500 mt-2">假設成長率 {dcf.get('assumed_growth_pct', 'N/A')}%｜WACC {dcf.get('wacc_pct', 'N/A')}%</p>
      </div>

      <div class="p-5 rounded-xl bg-slate-900 border border-slate-800">
        <h2 class="text-xs uppercase tracking-wider text-slate-400 mb-3">推薦 Cash-Secured Put (Wheel 起手式)</h2>
        <div class="text-2xl font-bold text-sky-400">${csp.get('strike', 'N/A')} Put <span class="text-sm font-normal text-slate-400">({csp.get('expiration', 'N/A')} / {csp.get('dte', 'N/A')} DTE)</span></div>
        <p class="text-sm text-slate-300 mt-1">權利金年化：<span class="font-semibold">{csp.get('premium_yield_ann_pct', 'N/A')}%</span>｜含 SGOV 綜合年化：<span class="font-semibold text-emerald-300">{csp.get('combined_yield_ann_pct', 'N/A')}%</span></p>
        <p class="text-xs text-slate-500 mt-2">損益兩平：${csp.get('breakeven', 'N/A')}（較現價折價 {csp.get('discount_to_spot_pct', 'N/A')}%）</p>
      </div>
    </div>

    <div class="mt-6 p-5 rounded-xl bg-slate-900 border border-slate-800">
      <h2 class="text-sm font-semibold text-emerald-400 mb-2">交易劇本 (Trade Thesis)</h2>
      <p class="text-sm text-slate-200 leading-relaxed">{ai.get('trade_thesis', '')}</p>
      <p class="text-xs text-slate-400 mt-3">風險提示：{ai.get('risk_note', '')}</p>
    </div>

    <section class="mt-8">
      <h2 class="text-lg font-bold mb-3">常見問題 (FAQ)</h2>
      <div class="space-y-3">{faq_html}</div>
    </section>
    """

    json_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "dateModified": updated_at,
        "mainEntity": [
            {
                "@type": "Question",
                "name": f.get("q", ""),
                "acceptedAnswer": {"@type": "Answer", "text": f.get("a", "")}
            }
            for f in faqs
        ]
    }

    html = render_html_shell(
        title=f"{t} DCF 合理價與 Wheel 選擇權策略分析",
        description=f"{t} 最新現價 ${spot}，DCF 合理價 ${iv}，推薦 Put 履約價 ${csp.get('strike')}。",
        body_html=body,
        json_ld=json_ld
    )
    with open(os.path.join(STOCK_DIR, f"{t.lower()}.html"), "w", encoding="utf-8") as f:
        f.write(html)


def build_index_page(data: dict):
    updated_at = data["generated_at_utc"]
    top_5 = data.get("top_5_enriched", [])

    cards_html = ""
    for rank, item in enumerate(top_5, start=1):
        t = item["ticker"]
        spot = item["spot_price"]
        dcf = item.get("dcf", {})
        csp = item.get("best_csp") or {}
        ai = item.get("ai_analysis", {})
        risk_flag = ai.get("risk_flag", "UNKNOWN")
        badge_cls = "bg-emerald-500/20 text-emerald-300" if risk_flag == "LOW" else "bg-rose-500/20 text-rose-300"
        badge_txt = "低風險" if risk_flag == "LOW" else "注意新聞"

        cards_html += f"""
        <a href="/stock/{t.lower()}.html" class="block p-5 rounded-xl bg-slate-900 border border-slate-800 hover:border-emerald-500/60 transition">
          <div class="flex items-center justify-between mb-2">
            <div class="flex items-center gap-3">
              <span class="text-xs font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">#{rank}</span>
              <h2 class="text-xl font-bold text-white">{t}</h2>
              <span class="text-sm text-slate-400">${spot}</span>
            </div>
            <span class="text-xs px-2 py-0.5 rounded {badge_cls}">{badge_txt}</span>
          </div>
          <div class="grid grid-cols-3 gap-2 text-xs my-3">
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400">DCF 合理價</div>
              <div class="text-sm font-semibold text-emerald-400">${dcf.get('intrinsic_value', 'N/A')}</div>
            </div>
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400">推薦 Put 履約價</div>
              <div class="text-sm font-semibold text-sky-400">${csp.get('strike', 'N/A')}</div>
            </div>
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400">含 SGOV 年化</div>
              <div class="text-sm font-semibold text-emerald-300">{csp.get('combined_yield_ann_pct', 'N/A')}%</div>
            </div>
          </div>
          <p class="text-xs text-slate-300 line-clamp-2">{ai.get('trade_thesis', '')}</p>
        </a>
        """

    body = f"""
    <div class="mb-8">
      <h1 class="text-3xl font-bold text-white">今日 Top 5 美股安全邊際 × Wheel 收租雷達</h1>
      <p class="text-sm text-slate-400 mt-2">更新時間 (UTC)：{updated_at}｜結合兩階段 DCF 估值與 30–45 DTE Cash-Secured Put 篩選。</p>
    </div>
    <div class="grid md:grid-cols-2 gap-4">
      {cards_html}
    </div>
    """

    json_ld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "Daily US Stock DCF & Wheel Strategy Radar",
        "description": "Automated daily screening of US equities combining DCF margin of safety and cash-secured put yields.",
        "dateModified": updated_at,
        "url": SITE_URL
    }

    html = render_html_shell(
        title="美股 DCF × Wheel 策略每日雷達站",
        description="每日自動掃描美股 DCF 合理價安全邊際與高勝率 Cash-Secured Put 收租標的。",
        body_html=body,
        json_ld=json_ld
    )
    with open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def build_aeo_files(data: dict):
    # 1. 唯讀 JSON API 鏡像
    shutil.copyfile(INPUT_PATH, os.path.join(API_DIR, "latest.json"))

    # 2. /llms.txt 給 AI Agent 爬蟲讀取
    assumptions = data.get("model_assumptions", {})
    updated_at = data.get("generated_at_utc", "")
    tickers = [x["ticker"] for x in data.get("top_5_enriched", [])]

    llms_txt = f"""# DCF × Wheel Strategy Daily Radar

> Automated daily US stock screener combining two-stage DCF valuation and Cash-Secured Put (Wheel strategy) yield optimization.

- Last Updated (UTC): {updated_at}
- Update Schedule: Daily at 23:00 UTC (07:00 CST / Taipei Time)
- Model Assumptions:
  - Risk-Free Rate: {assumptions.get('risk_free_rate_pct')}%
  - Default WACC: {assumptions.get('default_wacc_pct')}%
  - Terminal Growth: {assumptions.get('terminal_growth_pct')}%
  - SGOV Cash Collateral Yield: {assumptions.get('sgov_yield_pct')}%

## Machine-Readable Endpoints
- Latest Full Report JSON: {SITE_URL}/api/v1/latest.json

## Today's Top 5 Signals
""" + "\n".join([f"- [{t}]({SITE_URL}/stock/{t.lower()}.html)" for t in tickers])

    with open(os.path.join(OUT_DIR, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms_txt)


def main():
    if not os.path.exists(INPUT_PATH):
        print(f"❌ 找不到 {INPUT_PATH}，請先執行 agent_enrich.py")
        return

    ensure_dirs()
    with open(INPUT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    build_index_page(data)
    for item in data.get("top_5_enriched", []):
        build_stock_page(item, data["generated_at_utc"])
    build_aeo_files(data)

    print(f"✅ 網站建置完成！所有靜態網頁、/llms.txt 與 API 皆已輸出至 ./{OUT_DIR}/")


if __name__ == "__main__":
    main()

## Disclaimer
All data, DCF valuation models, and AI-generated summaries are automatically produced for technical demonstration and quantitative research only. Nothing on this site constitutes financial or investment advice.
