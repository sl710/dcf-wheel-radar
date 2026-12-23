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
    <div class="mb-5 px-4 py-2.5 rounded-xl border text-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 {cls}">
      <span><strong>市場波動指標 (^VIX)：{vix}</strong> — {label}</span>
      <span class="opacity-80">建議配置：80% 穩健月合約（1–2 個月到期）｜20% 保留現金等大跌</span>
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
    <meta name="robots" content="index, follow" />
    <meta name="theme-color" content="#020617" />
    <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230b1120'/%3E%3Ccircle cx='32' cy='32' r='22' fill='none' stroke='%2310b981' stroke-width='3' stroke-opacity='0.35'/%3E%3Ccircle cx='32' cy='32' r='13' fill='none' stroke='%2310b981' stroke-width='2.5' stroke-opacity='0.55'/%3E%3Cpath d='M16 40 L26 30 L34 36 L48 20' fill='none' stroke='%2334d399' stroke-width='4' stroke-linecap='round' stroke-linejoin='round'/%3E%3Ccircle cx='48' cy='20' r='4' fill='%2310b981'/%3E%3C/svg%3E" />
    <meta property="og:type" content="website" />
    <meta property="og:site_name" content="DCF × Wheel 雷達站" />
    <meta property="og:title" content="{title}" />
    <meta property="og:description" content="{description}" />
    <meta property="og:locale" content="zh_TW" />
    <meta property="og:image" content="{SITE_URL}/og-image.jpg" />
    <meta property="og:image:width" content="1200" />
    <meta property="og:image:height" content="630" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="twitter:image" content="{SITE_URL}/og-image.jpg" />
    <meta name="twitter:title" content="{title}" />
    <meta name="twitter:description" content="{description}" />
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
                '⚠️ 注意：此合約到期日不是當月第三個星期五（屬於週合約），週合約的買賣價差通常較大，成交時請留意滑價。'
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
          <p class="text-xs text-slate-400 mt-1">更新時間 (UTC)：{updated_at}｜估值方式：{val_method}｜折現率 (WACC)：{wacc_str}</p>
        </div>

        {exp_warning_html}

        <div class="grid md:grid-cols-4 gap-4 mb-6">
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">{val_label}</div>
            <div class="text-2xl font-bold text-emerald-400 mt-1">{iv_str}</div>
            <div class="text-xs text-slate-500 mt-1">折價空間：{mos_str}</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">參考 Put 履約價</div>
            <div class="text-2xl font-bold text-sky-400 mt-1">{strike_str}</div>
            <div class="text-xs text-slate-500 mt-1">到期：{exp_str}｜安全距離：{discount_str}</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400 whitespace-nowrap">權利金 / +美債年化</div>
            <div class="text-lg font-bold text-emerald-300 mt-1">{pure_yield_str} / {comb_yield_str}</div>
            <div class="text-xs text-slate-500 mt-1">後者假設以短期美債 ETF（約 4.5%）作擔保</div>
          </div>
          <div class="p-4 rounded-xl bg-slate-900 border border-slate-800">
            <div class="text-xs text-slate-400">獲利一半先平倉（參考價）</div>
            <div class="text-2xl font-bold text-amber-300 mt-1">{tp50_str}</div>
            <div class="text-xs text-slate-500 mt-1">常見紀律：賺 50% 或剩 21 天轉倉</div>
          </div>
        </div>

        <section class="p-5 rounded-xl bg-slate-900 border border-slate-800 mb-6">
          <h2 class="text-base font-bold text-white mb-2">白話操作劇本 (Trade Thesis)</h2>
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
            title=f"{t} 合理價估值與賣 Put 策略分析",
            description=f"{t} 最新現價 {spot_str}，{val_label} {iv_str}，參考 Put 履約價 {strike_str}。",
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
              <div class="text-slate-400 whitespace-nowrap">{val_label}</div>
              <div class="text-sm font-semibold text-emerald-400">{iv_str}</div>
            </div>
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400 whitespace-nowrap">推薦 Put 履約價</div>
              <div class="text-sm font-semibold text-sky-400">{strike_str}</div>
            </div>
            <div class="bg-slate-950/60 p-2 rounded">
              <div class="text-slate-400 whitespace-nowrap">權利金 / +美債</div>
              <div class="text-sm font-semibold text-emerald-300">{pure_yield_str} / {comb_yield_str}</div>
            </div>
          </div>
          <p class="text-xs text-slate-300 line-clamp-2">{ai.get('trade_thesis', '')}</p>
        </a>
        """

    methodology_html = """
    <details class="mb-6 rounded-xl bg-slate-900/80 border border-slate-800 p-4 text-xs text-slate-300">
      <summary class="cursor-pointer font-semibold text-emerald-400 select-none">
        ℹ️ 選股池與計算方法（點擊展開：怎麼挑股、怎麼算合理價與風險）
      </summary>
      <div class="grid md:grid-cols-3 gap-4 mt-4 pt-3 border-t border-slate-800 leading-relaxed">
        <div>
          <h3 class="font-bold text-white mb-1">1. 每天怎麼挑出 Top 5？</h3>
          <p class="text-slate-400">每天從 15 檔大型科技、半導體與高流動性美股觀察名單中，依 <strong>估值折價幅度 (55%) ＋ 賣 Put 年化權利金 (45%)</strong> 綜合評分取前 5 名。</p>
        </div>
        <div>
          <h3 class="font-bold text-white mb-1">2. 合理價怎麼算？</h3>
          <p class="text-slate-400">採用 5 年現金流折現（DCF）並計入公司現金與負債，折現率依財報動態計算。若缺少自由現金流資料（例如金融股），系統會改用「營業現金流扣資本支出」或「<strong>預估獲利 × 16 倍</strong>」作為參考價。</p>
        </div>
        <div>
          <h3 class="font-bold text-white mb-1">3. 選擇權篩選與常見紀律</h3>
          <p class="text-slate-400">採 100% 現金擔保不開槓桿原則：挑選 <strong>25–55 天到期（優先每月第三週五）</strong>、<strong>被跌破機率約 10%–30%（Delta）</strong>、未平倉量 ≥ 50 的合約。常見紀律為「獲利達 50% 先平倉」或「剩 21 天視情況轉倉」。<strong>「+美債」</strong>假設以短期美債 ETF（SGOV，約 4.5%）作為擔保品；若用一般現金帳戶，請只參考前面的純權利金年化。</p>
        </div>
      </div>
    </details>
    """

    body = f"""
    <div class="mb-6">
      <h1 class="text-3xl font-bold text-white">今日 Top 5 美股安全邊際 × Wheel 收租雷達</h1>
      <p class="text-sm text-slate-400 mt-2">更新時間 (UTC)：{updated_at}｜每天自動從 15 檔觀察美股中，挑出「價格相對划算」且「適合用現金收權利金」的前 5 名。</p>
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
        description="每天自動從 15 檔觀察美股中，挑出價格相對划算且適合用現金收權利金的前 5 名。",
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
