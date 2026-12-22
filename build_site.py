import json
import os

SITE_URL = os.getenv("SITE_URL", "https://dcf-wheel-radar.vercel.app").rstrip("/")
DATA_PATH = os.path.join("data", "daily_report.json")
PUBLIC_DIR = "public"
STOCK_DIR = os.path.join(PUBLIC_DIR, "stock")
API_DIR = os.path.join(PUBLIC_DIR, "api", "v1")


def get_items(data: dict) -> list:
    return (
        data.get("top_5_enriched")
        or data.get("top_5_signals")
        or data.get("top_5")
        or data.get("results")
        or []
    )


def safe_money(val, fallback="資料待補") -> str:
    if val is None or val == "" or str(val).lower() in ("none", "nan", "n/a"):
        return fallback
    try:
        return f"${float(val):.2f}"
    except (ValueError, TypeError):
        return fallback


def safe_pct(val, fallback="不適用") -> str:
    if val is None or val == "" or str(val).lower() in ("none", "nan", "n/a"):
        return fallback
    try:
        return f"{float(val):.1f}%"
    except (ValueError, TypeError):
        return fallback


def get_risk_badge(ai_data: dict) -> tuple[str, str]:
    if not isinstance(ai_data, dict):
        return "bg-amber-500/20 text-amber-300 border border-amber-500/30", "中性關注"

    level = str(ai_data.get("risk_level", "")).lower().strip()
    news_flag = ai_data.get("has_major_risk")
    if news_flag is None:
        news_flag = ai_data.get("risk_flag")
    flag_upper = str(news_flag or "").upper()

    if level in ("high", "red", "高", "高風險") or news_flag is True or "HIGH" in flag_upper:
        return "bg-rose-500/20 text-rose-300 border border-rose-500/30", "高風險警示"
    if level in ("low", "green", "低", "無異常") or news_flag is False or "LOW" in flag_upper:
        return "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30", "無重大異常"
    return "bg-amber-500/20 text-amber-300 border border-amber-500/30", "中性關注"


def get_vix_banner_html(data: dict) -> str:
    mr = data.get("market_regime") or {}
    vix = mr.get("vix")
    label = mr.get("label") or "VIX 情緒指標"
    regime = mr.get("regime", "UNKNOWN")
    if vix is None:
        return ""
    cls = (
        "bg-rose-500/15 border-rose-500/30 text-rose-300"
        if regime == "HIGH_FEAR"
        else ("bg-amber-500/15 border-amber-500/30 text-amber-300" if regime == "GREED" else "bg-sky-500/15 border-sky-500/30 text-sky-300")
    )
    return f"""
    <div class="mb-5 px-4 py-2.5 rounded-xl border text-xs flex items-center justify-between {cls}">
      <span><strong>市場情緒濾網 (^VIX)：{vix}</strong> — {label}</span>
      <span class="opacity-75">80% 常規 30–45 DTE / 20% 恐慌子彈</span>
    </div>
    """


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
    updated_at = data.get("generated_at_utc", "")
    top_5 = get_items(data)

    for item in top_5:
        t = item["ticker"]
        spot_str = safe_money(item.get("spot_price"))
        dcf = item.get("dcf") or {}
        csp = item.get("best_csp") or {}
        ai = item.get("ai_analysis") or {}
        faqs = ai.get("seo_faqs") or []

        iv_str = safe_money(dcf.get("intrinsic_value"), "資料待補")
        val_method = dcf.get("valuation_method") or "DCF"
        val_label = "DCF 合理價" if "DCF" in val_method else ("參考估值 (EPS)" if "EPS" in val_method else "估值狀態")
        mos_str = safe_pct(dcf.get("margin_of_safety_pct"), "不適用")
        wacc_str = safe_pct(dcf.get("wacc_pct"), "9.5%")

        strike_str = safe_money(csp.get("strike"), "無符合條件") if csp else "無符合條件"
        pure_yield_str = safe_pct(csp.get("premium_yield_ann_pct"), "不適用") if csp else "不適用"
        comb_yield_str = safe_pct(csp.get("combined_yield_ann_pct"), "不適用") if csp else "不適用"
        discount_str = safe_pct(csp.get("discount_to_spot_pct"), "—") if csp else "—"
        exp_str = csp.get("expiration", "—") if csp else "—"
        tp50_str = safe_money(csp.get("take_profit_50_price"), "—") if csp else "—"

        exp_warning_html = ""
        if csp and csp.get("is_monthly_exp") is False:
            exp_warning_html = (
                '<div class="mb-5 p-3 rounded-lg bg-amber-500/15 border border-amber-500/30 text-xs text-amber-200">'
                '⚠️ 注意：此合約到期日非當月第三個星期五（非標準月結算日），請留意週合約可能存在較大的買賣價差與流動性折價風險。'
                '</div>'
            )

        badge_cls, badge_txt = get_risk_badge(ai)
        risk_note = (
            ai.get("risk_note")
            or ai.get("risk_summary")
            or ai.get("news_summary")
            or "近期無重大異常摘要。"
        )

        faqs_html = "".join(
            f"""
            <div class="p-4 rounded-lg bg-slate-900 border border-slate-800">
              <h3 class="text-sm font-semibold text-white mb-1">{f.get('q', '')}</h3>
              <p class="text-xs text-slate-300 leading-relaxed">{f.get('a', '')}</p>
            </div>
            """
            for f in faqs if isinstance(f, dict)
        )

        body = f"""
        <div class="mb-6">
          <a href="/" class="text-xs text-emerald-400 hover:underline">← 返回今日 Top 5 雷達</a>
          <div class="flex items-center gap-3 mt-3">
            <h1 class="text-3xl font-bold text-white">{t}</h1>
            <span class="text-lg text-slate-300">{spot_str}</span>
            <span class="text-xs px-2.5 py-0.5 rounded-full font-semibold {badge_cls}">{badge_txt}</span>
          </div>
          <p class="text-xs text-slate-400 mt-1">更新時間 (UTC)：{updated_at}｜估值方式：{val_method}｜WACC：{wacc_str}</p>
        </div>

        {exp_warning_html}

        <div class="grid md:grid-cols-4 gap-4 mb-6">
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">{val_label}</div>
            <div class="text-2xl font-bold text-emerald-400 mt-1">{iv_str}</div>
            <div class="text-xs text-slate-500 mt-1">安全邊際：{mos_str}</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">推薦 Put 履約價</div>
            <div class="text-2xl font-bold text-sky-400 mt-1">{strike_str}</div>
            <div class="text-xs text-slate-500 mt-1">到期：{exp_str}｜折價：{discount_str}</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-slate-400 whitespace-nowrap">權利金 / +美債</div>
            <div class="text-lg font-bold text-emerald-300 mt-1">{pure_yield_str} / {comb_yield_str}</div>
            <div class="text-xs text-slate-500 mt-1">假設 100% SGOV (4.5%) 擔保</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">50% 止盈買回目標</div>
            <div class="text-2xl font-bold text-amber-300 mt-1">{tp50_str}</div>
            <div class="text-xs text-slate-500 mt-1">Tastytrade 原則 / DTE 21 轉倉</div>
          </div>
        </div>

        <section class="p-5 rounded-xl bg-slate-900 border border-slate-800 mb-6">
          <h2 class="text-base font-bold text-white mb-2">交易劇本 (Trade Thesis)</h2>
          <p class="text-sm text-slate-300 leading-relaxed">{ai.get('trade_thesis', '暫無分析')}</p>
        </section>

        <section class="p-5 rounded-xl bg-slate-900 border border-slate-800 mb-6">
          <h2 class="text-base font-bold text-white mb-2">新聞風險提示</h2>
          <p class="text-sm text-slate-300 leading-relaxed">{risk_note}</p>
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
                    "acceptedAnswer": {"@type": "Answer", "text": f.get("a", "")},
                }
                for f in faqs if isinstance(f, dict)
            ],
        }

        html = render_html_shell(
            title=f"{t} DCF 合理價與 Wheel 選擇權策略分析",
            description=f"{t} 最新現價 {spot_str}，{val_label} {iv_str}，推薦 Put 履約價 {strike_str}。",
            body_html=body,
            json_ld=json_ld,
        )
        with open(os.path.join(STOCK_DIR, f"{t.lower()}.html"), "w", encoding="utf-8") as f:
            f.write(html)


def build_index_page(data: dict):
    updated_at = data.get("generated_at_utc", "")
    top_5 = get_items(data)
    cards_html = ""

    for rank, item in enumerate(top_5, start=1):
        t = item["ticker"]
        spot_str = safe_money(item.get("spot_price"))
        dcf = item.get("dcf") or {}
        csp = item.get("best_csp") or {}
        ai = item.get("ai_analysis") or {}

        val_method = dcf.get("valuation_method") or "DCF"
        val_label = "DCF 合理價" if "DCF" in val_method else ("參考估值 (EPS)" if "EPS" in val_method else "估值狀態")
        iv_str = safe_money(dcf.get("intrinsic_value"), "資料待補")
        strike_str = safe_money(csp.get("strike"), "無符合條件") if csp else "無符合條件"
        pure_yield_str = safe_pct(csp.get("premium_yield_ann_pct"), "不適用") if csp else "不適用"
        comb_yield_str = safe_pct(csp.get("combined_yield_ann_pct"), "不適用") if csp else "不適用"

        badge_cls, badge_txt = get_risk_badge(ai)

        cards_html += f"""
        <a href="/stock/{t.lower()}.html" class="block p-5 rounded-xl bg-slate-900 border border-slate-800 hover:border-emerald-500/60 transition">
          <div class="flex items-center justify-between mb-2">
            <div class="flex items-center gap-3">
              <span class="text-xs font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">#{rank}</span>
              <h2 class="text-xl font-bold text-white">{t}</h2>
              <span class="text-sm text-slate-400">{spot_str}</span>
            </div>
            <span class="text-xs px-2.5 py-0.5 rounded-full font-semibold {badge_cls}">{badge_txt}</span>
          </div>
          <div class="grid grid-cols-3 gap-2 text-xs my-3">
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400">{val_label}</div>
              <div class="text-sm font-semibold text-emerald-400">{iv_str}</div>
            </div>
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400">推薦 Put 履約價</div>
              <div class="text-sm font-semibold text-sky-400">{strike_str}</div>
            </div>
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400">純權利金 / 含 SGOV</div>
              <div class="text-sm font-semibold text-emerald-300">{pure_yield_str} / {comb_yield_str}</div>
            </div>
          </div>
          <p class="text-xs text-slate-300 line-clamp-2">{ai.get('trade_thesis', '')}</p>
        </a>
        """

    methodology_html = """
    <details class="mb-6 rounded-xl bg-slate-900/80 border border-slate-800 p-4 text-xs text-slate-300">
      <summary class="cursor-pointer font-semibold text-emerald-400 select-none">
        ℹ️ 選股池與量化模型方法論（點擊展開：DCF / WACC / Wheel 篩選與出場紀律）
      </summary>
      <div class="grid md:grid-cols-3 gap-4 mt-4 pt-3 border-t border-slate-800 leading-relaxed">
        <div>
          <h3 class="font-bold text-white mb-1">1. 選股池與排序邏輯</h3>
          <p class="text-slate-400">每日掃描 15 檔高品質觀察池（大型科技、半導體與高流動性標的），依 <strong>DCF 安全邊際 (55%) ＋ Wheel 年化權利金 (45%)</strong> 綜合評分取 Top 5。</p>
        </div>
        <div>
          <h3 class="font-bold text-white mb-1">2. 兩階段 DCF 與備援機制</h3>
          <p class="text-slate-400">5 年預測自由現金流＋2.5% 永久成長終值，並計入現金與總負債。依財報動態計算 <strong>WACC</strong>（缺值退回 CAPM）。若遇金融股或 FCF 缺漏，自動降級為 <strong>OCF−CapEx → Forward EPS × 16x</strong>。</p>
        </div>
        <div>
          <h3 class="font-bold text-white mb-1">3. Wheel Put 篩選與風控</h3>
          <p class="text-slate-400">採 100% 現金/SGOV 擔保原則：<strong>25–55 DTE</strong>（優先標準月結算日）、<strong>Delta -0.30 ~ -0.10</strong>、未平倉量 ≥ 50。建議遵循 Tastytrade <strong>獲利 50% 平倉 / DTE 21 轉倉</strong> 紀律。<strong>「+美債」</strong>假設以短期美債 ETF（SGOV，基準年化 4.5%）作為 100% 擔保品；若使用一般現金帳戶，請僅參考前者（純權利金年化）。</p>
        </div>
      </div>
    </details>
    """

    body = f"""
    <div class="mb-6">
      <h1 class="text-3xl font-bold text-white">今日 Top 5 美股安全邊際 × Wheel 收租雷達</h1>
      <p class="text-sm text-slate-400 mt-2">更新時間 (UTC)：{updated_at}｜結合兩階段 DCF（動態 WACC / 3 層 FCF 備援）與 25–55 DTE Cash-Secured Put 篩選。</p>
    </div>
    {get_vix_banner_html(data)}
    {methodology_html}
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
        description="結合兩階段 DCF 估值與 25–55 DTE Cash-Secured Put 篩選的每日自動化美股雷達。",
        body_html=body,
        json_ld=json_ld,
    )
    os.makedirs(PUBLIC_DIR, exist_ok=True)
    with open(os.path.join(PUBLIC_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


def build_aeo_files(data: dict):
    os.makedirs(API_DIR, exist_ok=True)
    updated_at = data.get("generated_at_utc", "")
    top_5 = get_items(data)
    tickers = [item["ticker"] for item in top_5]

    with open(os.path.join(API_DIR, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    llms_txt = f"""# DCF × Wheel Strategy Daily Radar

> Automated daily US stock valuation (2-stage DCF with dynamic WACC & 3-tier FCF fallback) and Cash-Secured Put (Wheel strategy) radar.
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
