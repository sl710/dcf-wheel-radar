import os
import json
import math
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import norm

# ==========================================
# 1. 核心參數與觀察清單設定（可依需求調整）
# ==========================================
WATCHLIST = [
    "NVDA", "KLAC", "AVGO", "MSFT", "AAPL",
    "SOFI", "BSX", "SPCX", "VRT", "ICHR",
    "TEL", "NOW", "TPR", "INTC", "ORCL"
]

# DCF 模型預設假設
RISK_FREE_RATE = 0.042      # 無風險利率 (10Y US Treasury 參考)
SGOV_YIELD = 0.045          # 現金擔保底倉 SGOV 年化殖利率
DEFAULT_WACC = 0.095        # 預設折現率 (WACC)
TERMINAL_GROWTH = 0.025     # 永續終端成長率
PROJECTION_YEARS = 5        # 預測年數

# Wheel / Cash-Secured Put 篩選條件
TARGET_DTE_MIN = 25         # 最短到期天數
TARGET_DTE_MAX = 55         # 最長到期天數
TARGET_DELTA_MIN = -0.30    # Put Delta 下限 (偏保守接盤)
TARGET_DELTA_MAX = -0.10    # Put Delta 上限 (抓高勝率權利金)

OUTPUT_PATH = "data/daily_signals.json"


# ==========================================
# 2. Black-Scholes Delta 近似計算（yfinance 無提供 Greeks）
# ==========================================
def calc_put_delta(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """使用 Black-Scholes 公式計算 European Put Delta"""
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    return float(norm.cdf(d1) - 1.0)


# ==========================================
# 3. DCF 合理價計算邏輯
# ==========================================
def calculate_dcf(ticker_obj: yf.Ticker, current_price: float) -> Dict:
    """
    簡化版兩階段 DCF 估值：
    1. 抓取近一期 Free Cash Flow (FCF)
    2. 抓取總現金、總負債與流通股數
    3. 依預估成長率（限縮在 4% ~ 18% 保守區間）折現
    """
    try:
        info = ticker_obj.info or {}
        fcf = info.get("freeCashflow")
        total_cash = info.get("totalCash") or 0
        total_debt = info.get("totalDebt") or 0
        shares = info.get("sharesOutstanding")
        rev_growth = info.get("revenueGrowth")

        # 若 info 缺少 FCF，嘗試從現金流量表補抓
        if not fcf or fcf <= 0:
            cf = ticker_obj.cashflow
            if cf is not None and not cf.empty and "Free Cash Flow" in cf.index:
                fcf_series = cf.loc["Free Cash Flow"].dropna()
                if len(fcf_series) > 0:
                    fcf = float(fcf_series.iloc[0])

        if not fcf or fcf <= 0 or not shares or shares <= 0:
            return {
                "intrinsic_value": None,
                "margin_of_safety_pct": None,
                "dcf_status": "insufficient_fcf_data"
            }

        # 保守設定前 5 年 FCF 成長率 (介於 4% ~ 18% 之間)
        if rev_growth is not None and isinstance(rev_growth, (int, float)):
            growth_rate = max(0.04, min(0.18, float(rev_growth)))
        else:
            growth_rate = 0.08

        # 計算前 5 年折現現金流現值
        pv_fcf = 0.0
        projected_fcf = fcf
        for year in range(1, PROJECTION_YEARS + 1):
            projected_fcf *= (1 + growth_rate)
            pv_fcf += projected_fcf / ((1 + DEFAULT_WACC) ** year)

        # 計算終端價值現值 (Gordon Growth Model)
        terminal_value = (projected_fcf * (1 + TERMINAL_GROWTH)) / (DEFAULT_WACC - TERMINAL_GROWTH)
        pv_terminal = terminal_value / ((1 + DEFAULT_WACC) ** PROJECTION_YEARS)

        # 股權價值 = 企業價值 + 現金 - 負債
        equity_value = (pv_fcf + pv_terminal) + total_cash - total_debt
        intrinsic_value = equity_value / shares

        if intrinsic_value <= 0:
            return {
                "intrinsic_value": None,
                "margin_of_safety_pct": None,
                "dcf_status": "negative_equity_value"
            }

        margin_of_safety = (intrinsic_value - current_price) / intrinsic_value * 100

        return {
            "intrinsic_value": round(intrinsic_value, 2),
            "margin_of_safety_pct": round(margin_of_safety, 2),
            "assumed_growth_pct": round(growth_rate * 100, 1),
            "wacc_pct": round(DEFAULT_WACC * 100, 1),
            "dcf_status": "ok"
        }

    except Exception as e:
        return {
            "intrinsic_value": None,
            "margin_of_safety_pct": None,
            "dcf_status": f"error: {str(e)[:60]}"
        }


# ==========================================
# 4. 選擇權（Cash-Secured Put）篩選邏輯
# ==========================================
def find_best_csp(ticker_obj: yf.Ticker, current_price: float) -> Optional[Dict]:
    """
    尋找最適合 Wheel 策略起手式的 Cash-Secured Put：
    - DTE 介於 25 ~ 55 天
    - Delta 介於 -0.30 ~ -0.10
    - 依據「年化權利金 + SGOV 綜合報酬率」排序挑最佳履約價
    """
    try:
        expirations = ticker_obj.options
        if not expirations:
            return None

        today = datetime.now(timezone.utc).date()
        valid_exps: List[Tuple[str, int]] = []

        for exp_str in expirations:
            exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            dte = (exp_date - today).days
            if TARGET_DTE_MIN <= dte <= TARGET_DTE_MAX:
                valid_exps.append((exp_str, dte))

        if not valid_exps:
            return None

        # 取最接近 35 DTE 的到期日
        valid_exps.sort(key=lambda x: abs(x[1] - 35))
        best_exp, best_dte = valid_exps[0]
        T = best_dte / 365.0

        chain = ticker_obj.option_chain(best_exp)
        puts = chain.puts.copy()
        if puts.empty:
            return None

        # 過濾掉沒有成交量或報價過於離譜的價外合約
        puts = puts[(puts["strike"] < current_price) & (puts["strike"] >= current_price * 0.65)]
        puts = puts[puts["impliedVolatility"] > 0.05]

        candidates = []
        for _, row in puts.iterrows():
            strike = float(row["strike"])
            bid = float(row["bid"]) if pd.notna(row["bid"]) else 0.0
            ask = float(row["ask"]) if pd.notna(row["ask"]) else 0.0
            last_p = float(row["lastPrice"]) if pd.notna(row["lastPrice"]) else 0.0
            iv = float(row["impliedVolatility"])

            # 優先取 Mid price，若無買賣報價則退回 lastPrice
            mid = (bid + ask) / 2.0 if (bid > 0 and ask > 0) else last_p
            if mid <= 0.05:
                continue

            delta = calc_put_delta(current_price, strike, T, RISK_FREE_RATE, iv)
            if not (TARGET_DELTA_MIN <= delta <= TARGET_DELTA_MAX):
                continue

            # 年化權利金報酬率 = (權利金 / 履約價) * (365 / DTE)
            premium_yield_ann = (mid / strike) * (365.0 / best_dte) * 100
            # 加上 SGOV 現金擔保底倉收益
            combined_yield_ann = premium_yield_ann + (SGOV_YIELD * 100)
            breakeven = strike - mid

            candidates.append({
                "expiration": best_exp,
                "dte": best_dte,
                "strike": round(strike, 2),
                "mid_price": round(mid, 2),
                "iv_pct": round(iv * 100, 1),
                "delta": round(delta, 3),
                "breakeven": round(breakeven, 2),
                "discount_to_spot_pct": round((current_price - breakeven) / current_price * 100, 2),
                "premium_yield_ann_pct": round(premium_yield_ann, 2),
                "combined_yield_ann_pct": round(combined_yield_ann, 2)
            })

        if not candidates:
            return None

        # 依年化權利金報酬率由高到低排序，取最適合的一檔
        candidates.sort(key=lambda x: x["premium_yield_ann_pct"], reverse=True)
        return candidates[0]

    except Exception:
        return None


# ==========================================
# 5. 綜合評分與主流程
# ==========================================
def compute_composite_score(dcf: Dict, csp: Optional[Dict]) -> float:
    """
    綜合評分公式（PM 策略權重）：
    - DCF 安全邊際 (Margin of Safety) 權重 55%
    - Wheel 選擇權年化權利金報酬率 權重 45%
    """
    score = 0.0
    mos = dcf.get("margin_of_safety_pct")
    if mos is not None:
        # 將 -50% ~ +50% 映射到 0 ~ 100 分
        mos_score = max(0.0, min(100.0, mos + 50.0))
        score += mos_score * 0.55
    else:
        score += 20.0  # 缺財報 FCF 時給予基礎保守分

    if csp is not None:
        yield_ann = csp.get("premium_yield_ann_pct", 0.0)
        # 年化權利金 0% ~ 40% 映射到 0 ~ 100 分
        yield_score = max(0.0, min(100.0, (yield_ann / 40.0) * 100.0))
        score += yield_score * 0.45

    return round(score, 2)


def main():
    print(f"[{datetime.now(timezone.utc).isoformat()}] 開始掃描 {len(WATCHLIST)} 檔美股...")
    results = []

    for symbol in WATCHLIST:
        print(f" -> 處理 {symbol} ...", end=" ")
        try:
            tk = yf.Ticker(symbol)
            hist = tk.history(period="5d")
            if hist.empty:
                print("無股價資料，跳過")
                continue

            spot_price = float(hist["Close"].iloc[-1])
            dcf = calculate_dcf(tk, spot_price)
            csp = find_best_csp(tk, spot_price)
            score = compute_composite_score(dcf, csp)

            results.append({
                "ticker": symbol,
                "spot_price": round(spot_price, 2),
                "composite_score": score,
                "dcf": dcf,
                "best_csp": csp
            })
            print(f"完成 (現價: ${spot_price:.2f}, 綜合分: {score})")
        except Exception as e:
            print(f"錯誤: {e}")

    # 依綜合評分由高到低排序，選出 Top 5
    results.sort(key=lambda x: x["composite_score"], reverse=True)
    top_5 = results[:5]

    output_payload = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_assumptions": {
            "risk_free_rate_pct": round(RISK_FREE_RATE * 100, 2),
            "sgov_yield_pct": round(SGOV_YIELD * 100, 2),
            "default_wacc_pct": round(DEFAULT_WACC * 100, 2),
            "terminal_growth_pct": round(TERMINAL_GROWTH * 100, 2),
            "target_dte_range": [TARGET_DTE_MIN, TARGET_DTE_MAX],
            "target_delta_range": [TARGET_DELTA_MIN, TARGET_DELTA_MAX]
        },
        "total_scanned": len(results),
        "top_5_signals": top_5,
        "all_watchlist": results
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"\n✅ 成功產出 {OUTPUT_PATH}！Top 5 標的為：{[x['ticker'] for x in top_5]}")


if __name__ == "__main__":
    main()
