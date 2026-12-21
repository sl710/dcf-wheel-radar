import json
import os

SITE_URL = os.getenv("SITE_URL", "https://dcf-wheel-radar.vercel.app").rstrip("/")
DATA_PATH = os.path.join("data", "daily_report.json")
PUBLIC_DIR = "public"
STOCK_DIR = os.path.join(PUBLIC_DIR, "stock")
API_DIR = os.path.join(PUBLIC_DIR, "api", "v1")


def render_html_shell(title: str, description: str, body_html: str, json_ld: dict | None = None) -> str:
    json_ld_tag = ""
    if json_ld:
        json_ld_tag = f'<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>'

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta name="description" content="{description}" />
  <script src="https://cdn.tailwindcss.com"></script>
  {json_ld_tag}
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen flex flex-col">
  <header class="border-b border-slate-800 bg-slate-950/80 backdrop-blur sticky top-0 z-10">
    <div class="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between">
      <a href="/" class="text-lg font-bold text-emerald-400 tracking-tight hover:text-emerald-300 transition">DCF × Wheel 雷達站</a>
      <nav class="flex items-center gap-4 text-xs text-slate-400">
        <a href="/llms.txt" class="hover:text-emerald-400 transition">llms.txt</a>
        <a href="/api/v1/latest.json" class="hover:text-emerald-400 transition">JSON API</a>
      </nav>
    </div>
  </header>

  <main class="max-w-5xl mx-auto px-4 py-8 flex-1 w-full">
    {body_html}
  </main>

  <footer class="mt-12 py-6 px-4 border-t border-slate-800 text-xs text-slate-500 text-center leading-relaxed">
    <p>
      <strong class="text-slate-400">免責聲明：</strong>本站所有數據、DCF 估值模型與 AI 生成之分析內容，均由自動化程式依據公開資訊產出，
      <strong class="text-slate-400">僅供量化研究、系統架構與 AI 應用技術展示之用，不構成任何投資建議或買賣邀約</strong>。
    </p>
    <p class="mt-1">資料來源僅供個人學習與技術展示；投資前請自行獨立評估風險。</p>
  </footer>
</body>
</html>
"""


def build_stock_pages(data: dict):
    os.makedirs(STOCK_DIR, exist_ok=True)
    updated_at = data["generated_at_utc"]
    top_5 = data.get("top_5_enriched", [])

    for item in top_5:
        t = item["ticker"]
        spot = item["spot_price"]
        dcf = item.get("dcf", {})
        iv = dcf.get("intrinsic_value", "N/A")
        csp = item.get("best_csp") or {}
        ai = item.get("ai_analysis", {})
        faqs = ai.get("seo_faqs", [])
        risk_flag = ai.get("risk_flag", "UNKNOWN")

        badge_cls = "bg-emerald-500/20 text-emerald-300" if risk_flag == "LOW" else "bg-rose-500/20 text-rose-300"
        badge_txt = "低風險" if risk_flag == "LOW" else "注意新聞"

        faqs_html = "".join(
            f"""
            <div class="p-4 rounded-lg bg-slate-900 border border-slate-800">
              <h3 class="text-sm font-semibold text-white mb-1">{f.get('q', '')}</h3>
              <p class="text-xs text-slate-300 leading-relaxed">{f.get('a', '')}</p>
            </div>
            """
            for f in faqs
        )

        body = f"""
        <div class="mb-6">
          <a href="/" class="text-xs text-emerald-400 hover:underline">← 返回今日 Top 5 雷達</a>
          <div class="flex items-center gap-3 mt-3">
            <h1 class="text-3xl font-bold text-white">{t}</h1>
            <span class="text-lg text-slate-300">${spot}</span>
            <span class="text-xs px-2.5 py-0.5 rounded {badge_cls}">{badge_txt}</span>
          </div>
          <p class="text-xs text-slate-400 mt-1">更新時間 (UTC)：{updated_at}</p>
        </div>

        <div class="grid md:grid-cols-3 gap-4 mb-6">
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">DCF 合理價</div>
            <div class="text-2xl font-bold text-emerald-400 mt-1">${iv}</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">推薦 Put 履約價</div>
            <div class="text-2xl font-bold text-sky-400 mt-1">${csp.get('strike', 'N/A')}</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">含 SGOV 年化報酬</div>
            <div class="text-2xl font-bold text-emerald-300 mt-1">{csp.get('combined_yield_ann_pct', 'N/A')}%</div>
          </div>
        </div>

        <section class="p-5 rounded-xl bg-slate-900 border border-slate-800 mb-6">
          <h2 class="text-base font-bold text-white mb-2">交易劇本 (Trade Thesis)</h2>
          <p class="text-sm text-slate-300 leading-relaxed">{ai.get('trade_thesis', '暫無分析')}</p>
        </section>

        <section class="space-y-3">
          <h2 class="text-base font-bold text-white">常見問題 (FAQ)</h2>
          {faqs_html or '<p class="text-xs text-slate-400">暫無 FAQ 資料。</p>'}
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
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": f.get("a", ""),
                    },
                }
                for f in faqs
            ],
        }

        html = render_html_shell(
            title=f"{t} DCF 合理價與 Wheel 選擇權策略分析",
            description=f"{t} 最新現價 ${spot}，DCF 合理價 ${iv}，推薦 Put 履約價 ${csp.get('strike')}。",
            body_html=body,
            json_ld=json_ld,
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
        "@type": "WebSite",
        "name": "DCF × Wheel Strategy Daily Radar",
        "url": SITE_URL,
        "dateModified": updated_at,
    }

    html = render_html_shell(
        title="今日 Top 5 美股安全邊際 × Wheel 收租雷達",
        description="結合兩階段 DCF 估值與 30–45 DTE Cash-Secured Put 篩選的每日自動化美股雷達。",
        body_html=body,
        json_ld=json_ld,
    )
    os.makedirs(PUBLIC_DIR, exist_ok=True)
    with open(os.path.join(PUBLIC_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def build_aeo_files(data: dict):
    os.makedirs(API_DIR, exist_ok=True)
    updated_at = data["generated_at_utc"]
    top_5 = data.get("top_5_enriched", [])
    tickers = [item["ticker"] for item in top_5]

    with open(os.path.join(API_DIR, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    llms_txt = f"""# DCF × Wheel Strategy Daily Radar

> Automated daily US stock valuation (2-stage DCF) and Cash-Secured Put (Wheel strategy) radar.
> Last updated (UTC): {updated_at}

## Endpoints
- [Latest JSON API]({SITE_URL}/api/v1/latest.json)
- [Homepage]({SITE_URL}/)

## Today's Top 5 Signals
""" + "\n".join([f"- [{t}]({SITE_URL}/stock/{t.lower()}.html)" for t in tickers]) + """

## Disclaimer
All data, DCF valuation models, and AI-generated summaries are automatically produced for technical demonstration and quantitative research only. Nothing on this site constitutes financial or investment advice.
"""

    with open(os.path.join(PUBLIC_DIR, "llms.txt"), "w", encoding="utf-8") as f:
        f.write(llms_txt)


def main():
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    build_stock_pages(data)
    build_index_page(data)
    build_aeo_files(data)
    print(f"Static site and AEO files built successfully in '{PUBLIC_DIR}/'.")


if __name__ == "__main__":
    main()
