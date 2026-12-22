import json
import os
from datetime import datetime, timezone
from pathlib import Path

# ==========================================
# 1. 基本設定
# ==========================================
SITE_URL = os.getenv("SITE_URL", "https://dcf-wheel-radar.vercel.app").rstrip("/")
INPUT_CANDIDATES = [
    Path("data/daily_report.json"),
    Path("data/daily_signals.json"),
]
OUTPUT_DIR = Path("public")


def load_data() -> dict:
    for p in INPUT_CANDIDATES:
        if p.exists():
            with p.open("r", encoding="utf-8") as f:
                return json.load(f)
    raise FileNotFoundError("找不到 data/daily_report.json 或 data/daily_signals.json")


def get_items(data: dict) -> list:
    """兼容各種 JSON 輸出鍵名（優先讀取 top_5_enriched）"""
    return (
        data.get("top_5_enriched")
        or data.get("top_5_signals")
        or data.get("top_5")
        or data.get("results")
        or data.get("all_watchlist")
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


def get_risk_badge(ai_data: dict) -> tuple[str, str, str]:
    """
    回傳 (標籤文字, 文字色, 背景色)
    消除全紅燈警示疲勞，改為紅/黃/綠三級分色。
    """
    if not isinstance(ai_data, dict):
        return "中性關注", "#fbbf24", "rgba(245, 158, 11, 0.16)"

    level = str(ai_data.get("risk_level", "")).lower().strip()
    news_flag = ai_data.get("has_major_risk")
    if news_flag is None:
        news_flag = ai_data.get("risk_flag")

    if level in ("high", "red", "高", "高風險") or news_flag is True:
        return "高風險警示", "#f87171", "rgba(239, 68, 68, 0.16)"
    if level in ("low", "green", "低", "無異常") or news_flag is False:
        return "無重大異常", "#34d399", "rgba(16, 185, 129, 0.16)"
    return "中性關注", "#fbbf24", "rgba(245, 158, 11, 0.16)"


# ==========================================
# 2. 共用樣式
# ==========================================
BASE_CSS = """
:root {
  --bg: #0b1020;
  --card: #131a2e;
  --card-inner: #0f1628;
  --border: #24304d;
  --text: #e5ecff;
  --muted: #93a4c9;
  --accent: #34d399;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
}
a { color: inherit; text-decoration: none; }
.container { max-width: 1120px; margin: 0 auto; padding: 24px 20px 64px; }
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 1px solid var(--border);
  padding-bottom: 14px;
  margin-bottom: 24px;
}
.brand { font-size: 1.25rem; font-weight: 800; color: var(--accent); letter-spacing: 0.02em; }
.nav-links a { margin-left: 16px; color: var(--muted); font-size: 0.92rem; }
.nav-links a:hover { color: var(--text); }
.subtitle { color: var(--muted); font-size: 0.92rem; margin: 6px 0 22px; }
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(460px, 1fr));
  gap: 18px;
}
@media (max-width: 600px) { .grid { grid-template-columns: 1fr; } }
.card {
  display: block;
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 20px;
  transition: transform 0.15s ease, border-color 0.15s ease;
}
.card:hover { transform: translateY(-2px); border-color: #3b4f7d; }
.card-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.ticker-group { display: flex; align-items: baseline; gap: 10px; }
.rank { color: var(--muted); font-size: 0.95rem; font-weight: 700; }
.ticker { font-size: 1.4rem; font-weight: 800; }
.spot { color: var(--muted); font-size: 0.98rem; }
.badge {
  font-size: 0.78rem;
  font-weight: 700;
  padding: 4px 10px;
  border-radius: 999px;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-bottom: 14px;
}
.metric-box {
  background: var(--card-inner);
  border: 1px solid #1d2742;
  border-radius: 10px;
  padding: 10px 12px;
}
.metric-label { font-size: 0.78rem; color: var(--muted); margin-bottom: 2px; }
.metric-val { font-size: 1.05rem; font-weight: 700; }
.thesis {
  color: #cbd5f0;
  font-size: 0.9rem;
  margin: 0;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.panel {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 22px;
  margin-bottom: 18px;
}
.faq-item { border-top: 1px solid var(--border); padding: 12px 0; }
.faq-item:first-child { border-top: none; padding-top: 0; }
.faq-q { font-weight: 700; margin-bottom: 4px; }
.faq-a { color: #cbd5f0; margin: 0; font-size: 0.94rem; }
footer {
  margin-top: 36px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 0.82rem;
}
"""


def render_index(data: dict) -> str:
    updated_at = data.get("generated_at_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    items = get_items(data)
    cards_html = []

    for idx, item in enumerate(items, start=1):
        ticker = item.get("ticker", "UNKNOWN")
        spot_str = safe_money(item.get("spot_price"), "資料待補")
        dcf = item.get("dcf") or {}
        csp = item.get("best_csp") or {}
        ai = item.get("ai_analysis") or {}

        dcf_val = dcf.get("intrinsic_value")
        val_method = dcf.get("valuation_method") or "DCF"
        dcf_label = "DCF 合理價" if "DCF" in val_method else ("參考估值 (EPS)" if "EPS" in val_method else "估值狀態")
        dcf_str = safe_money(dcf_val, "資料待補")

        strike_str = safe_money(csp.get("strike"), "無符合條件") if csp else "無符合條件"
        yield_str = safe_pct(csp.get("combined_yield_ann_pct"), "不適用") if csp else "不適用"

        badge_text, badge_fg, badge_bg = get_risk_badge(ai)
        thesis = ai.get("trade_thesis") or "暫無 AI 交易劇本，請檢視定量數據與最新財報。"

        cards_html.append(f"""
        <a class="card" href="stock/{ticker.lower()}.html">
          <div class="card-top">
            <div class="ticker-group">
              <span class="rank">#{idx}</span>
              <span class="ticker">{ticker}</span>
              <span class="spot">{spot_str}</span>
            </div>
            <span class="badge" style="color:{badge_fg}; background:{badge_bg};">{badge_text}</span>
          </div>
          <div class="metrics">
            <div class="metric-box">
              <div class="metric-label">{dcf_label}</div>
              <div class="metric-val" style="color:{'#34d399' if dcf_val else '#93a4c9'};">{dcf_str}</div>
            </div>
            <div class="metric-box">
              <div class="metric-label">推薦 Put 履約價</div>
              <div class="metric-val">{strike_str}</div>
            </div>
            <div class="metric-box">
              <div class="metric-label">含 SGOV 年化</div>
              <div class="metric-val">{yield_str}</div>
            </div>
          </div>
          <p class="thesis">{thesis}</p>
        </a>
        """)

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>今日 Top 5 美股安全邊際 × Wheel 收租雷達</title>
  <style>{BASE_CSS}</style>
</head>
<body>
  <div class="container">
    <header>
      <a class="brand" href="index.html">DCF × Wheel 雷達站</a>
      <nav class="nav-links">
        <a href="llms.txt">llms.txt</a>
        <a href="api/v1/latest.json">JSON API</a>
      </nav>
    </header>
    <h1>今日 Top 5 美股安全邊際 × Wheel 收租雷達</h1>
    <p class="subtitle">更新時間 (UTC)：{updated_at}｜結合兩階段 DCF（動態 WACC / 3 層 FCF 備援）與 25–55 DTE Cash-Secured Put 篩選。</p>
    <div class="grid">
      {''.join(cards_html)}
    </div>
    <footer>
      免責聲明：本網站僅供量化研究、系統架構與 AI 應用技術展示，不構成任何投資建議。
    </footer>
  </div>
</body>
</html>
"""


def render_stock_page(item: dict, updated_at: str) -> str:
    ticker = item.get("ticker", "UNKNOWN")
    spot_str = safe_money(item.get("spot_price"))
    dcf = item.get("dcf") or {}
    csp = item.get("best_csp") or {}
    ai = item.get("ai_analysis") or {}

    dcf_str = safe_money(dcf.get("intrinsic_value"), "資料待補")
    mos_str = safe_pct(dcf.get("margin_of_safety_pct"), "不適用")
    wacc_str = safe_pct(dcf.get("wacc_pct"), "9.5%")
    method_str = dcf.get("valuation_method") or "DCF"

    strike_str = safe_money(csp.get("strike"), "無符合條件") if csp else "無符合條件"
    exp_str = csp.get("expiration", "—") if csp else "—"
    yield_str = safe_pct(csp.get("combined_yield_ann_pct"), "不適用") if csp else "不適用"

    badge_text, badge_fg, badge_bg = get_risk_badge(ai)
    thesis = ai.get("trade_thesis") or "暫無 AI 交易劇本。"
    risk_summary = (
        ai.get("risk_note")
        or ai.get("risk_summary")
        or ai.get("news_summary")
        or "近期無重大異常摘要。"
    )
    faqs = ai.get("seo_faqs") or []

    faq_html = "".join(
        f'<div class="faq-item"><div class="faq-q">{f.get("q", "")}</div><p class="faq-a">{f.get("a", "")}</p></div>'
        for f in faqs if isinstance(f, dict)
    ) or '<p class="faq-a">暫無常見問題資料。</p>'

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{ticker} DCF × Wheel 分析 | 雷達站</title>
  <style>{BASE_CSS}</style>
</head>
<body>
  <div class="container">
    <header>
      <a class="brand" href="../index.html">← DCF × Wheel 雷達站</a>
      <nav class="nav-links">
        <a href="../llms.txt">llms.txt</a>
        <a href="../api/v1/latest.json">JSON API</a>
      </nav>
    </header>
    <div style="display:flex; align-items:center; gap:12px; margin-bottom:6px;">
      <h1 style="margin:0;">{ticker} — {spot_str}</h1>
      <span class="badge" style="color:{badge_fg}; background:{badge_bg};">{badge_text}</span>
    </div>
    <p class="subtitle">更新時間 (UTC)：{updated_at}｜估值方式：{method_str}｜WACC：{wacc_str}</p>

    <div class="metrics" style="margin-bottom:20px;">
      <div class="metric-box"><div class="metric-label">合理價</div><div class="metric-val" style="color:#34d399;">{dcf_str}</div></div>
      <div class="metric-box"><div class="metric-label">安全邊際</div><div class="metric-val">{mos_str}</div></div>
      <div class="metric-box"><div class="metric-label">Put 履約價 / 到期</div><div class="metric-val">{strike_str} ({exp_str})</div></div>
    </div>

    <div class="panel">
      <h2 style="margin-top:0;">交易劇本 (Trade Thesis)</h2>
      <p style="margin-bottom:0; color:#cbd5f0;">{thesis}</p>
    </div>

    <div class="panel">
      <h2 style="margin-top:0;">新聞風險摘要</h2>
      <p style="margin-bottom:0; color:#cbd5f0;">{risk_summary}</p>
      <p style="margin-top:10px; color:#93a4c9; font-size:0.88rem;">含 SGOV 預估年化殖利率：{yield_str}</p>
    </div>

    <div class="panel">
      <h2 style="margin-top:0;">常見問題 (FAQ)</h2>
      {faq_html}
    </div>

    <footer>免責聲明：本頁面僅供量化研究與技術展示，不構成任何投資建議。</footer>
  </div>
</body>
</html>
"""


def render_llms_txt(data: dict) -> str:
    updated_at = data.get("generated_at_utc", "")
    items = get_items(data)
    lines = [
        "# DCF × Wheel 雷達站",
        f"Updated (UTC): {updated_at}",
        f"API: {SITE_URL}/api/v1/latest.json",
        "",
        "## Today's Top 5",
    ]
    for item in items:
        t = item.get("ticker", "")
        dcf_val = safe_money((item.get("dcf") or {}).get("intrinsic_value"), "N/A")
        lines.append(f"- {t}: DCF {dcf_val} -> {SITE_URL}/stock/{t.lower()}.html")
    return "\n".join(lines) + "\n"


def main():
    data = load_data()
    updated_at = data.get("generated_at_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    items = get_items(data)

    (OUTPUT_DIR / "stock").mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "api" / "v1").mkdir(parents=True, exist_ok=True)

    (OUTPUT_DIR / "index.html").write_text(render_index(data), encoding="utf-8")
    (OUTPUT_DIR / "llms.txt").write_text(render_llms_txt(data), encoding="utf-8")
    (OUTPUT_DIR / "api" / "v1" / "latest.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for item in items:
        t = item.get("ticker", "").lower()
        if t:
            (OUTPUT_DIR / "stock" / f"{t}.html").write_text(
                render_stock_page(item, updated_at), encoding="utf-8"
            )

    print(f"✅ 已完成建置：{len(items)} 檔個股頁、index.html、llms.txt、api/v1/latest.json")


if __name__ == "__main__":
    main()
