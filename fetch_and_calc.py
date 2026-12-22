import json
import math
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import norm

# ==========================================
# 1. 核心參數與觀察清單設定
# ==========================================
WATCHLIST = [
    "NVDA", "KLAC", "AVGO", "MSFT", "AAPL",
    "SOFI", "BSX", "SPCX", "VRT", "ICHR",
    "TEL", "NOW", "TPR", "INTC", "ORCL"
]

# DCF / WACC 模型預設假設（對齊《現金流折現估值模型(含WACC).xlsx》）
RISK_FREE_RATE = 0.042          # 公債利率 / 無風險利率 (10Y US Treasury)
EXPECTED_MARKET_RETURN = 0.092  # 預期市場回報 (ERP = 5.0%)
SGOV_YIELD = 0.045              # 現金擔保底倉 SGOV 年化殖利率基準
DEFAULT_WACC = 0.095            # 預設折現率備援
TERMINAL_GROWTH = 0.025         # 永久成長率
PROJECTION_YEARS = 5            # 預測年數
EPS_FALLBACK_MULTIPLE = 16.0    # 金融股 / FCF 缺漏時的 Forward EPS 備援倍數

# Wheel / Cash-Secured Put 篩選條件
TARGET_DTE_MIN = 25             # 最短到期天數
TARGET_DTE_MAX = 55             # 最長到期天數
TARGET_DELTA_MIN = -0.30        # Put Delta 下限
TARGET_DELTA_MAX = -0.10        # Put Delta 上限
MIN_OPEN_INTEREST = 50          # 流動性門檻（未平倉量）

OUTPUT_PATH = "data/daily_signals.json"


# ==========================================
# 2. 輔助工具：Black-Scholes Delta、月結算日、VIX 情緒
# ==========================================
def calc_put_delta(S: float, K: float, T: float, r: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    return float(norm.cdf(d1) - 1.0)


def is_third_friday(exp_str: str) -> bool:
    """檢查到期日是否為當月第三個星期五（標準月結算日）"""
    d = datetime.strptime(exp_str, "%Y-%m-%d").date()
    return d.weekday() == 4 and 15 <= d.day <= 21


def fetch_vix_regime() -> Dict:
    """抓取 ^VIX 判斷當前市場情緒階梯（雙層備援）"""
    vix_val = None
    try:
        vix_tk = yf.Ticker("^VIX")
        hist = vix_tk.history(period="1mo")
        if hist is not None and not hist.empty and "Close" in hist.columns:
            closes = hist["Close"].dropna()
            if len(closes) > 0:
                vix_val = round(float(closes.iloc[-1]), 2)
        if vix_val is None:
            fi = getattr(vix_tk, "fast_info", None)
            if fi and getattr(fi, "last_price", None):
                vix_val = round(float(fi.last_price), 2)
    except Exception as e:
        print(f"VIX 抓取異常: {e}")

    if vix_val is not None:
        if vix_val > 20:
            return {"vix": vix_val, "regime": "HIGH_FEAR", "label": "恐慌區 (VIX > 20)：黃金收租期"}
        elif vix_val >= 15:
            return {"vix": vix_val, "regime": "NORMAL", "label": "常態區 (VIX 15–20)：機械式收租"}
        else:
            return {"vix": vix_val, "regime": "GREED", "label": "低波動 (VIX < 15)：建議忍手防守"}

    return {"vix": None, "regime": "UNKNOWN", "label": "VIX 暫無資料"}


# ==========================================
# 3. 完整 WACC 與 3 層 FCF 備援計算
# ==========================================
def calculate_wacc(ticker_obj: yf.Ticker, info: Dict, market_cap: float, total_debt: float) -> Tuple[float, str]:
    beta = info.get("beta")
    if beta is not None and 0.3 <= float(beta) <= 2.5:
        cost_of_equity = RISK_FREE_RATE + float(beta) * (EXPECTED_MARKET_RETURN - RISK_FREE_RATE)
    else:
        return DEFAULT_WACC, "default_9.5%"

    cost_of_debt = None
    tax_rate = 0.21
    try:
        fin = ticker_obj.financials
        if fin is not None and not fin.empty:
            if total_debt > 0 and "Interest Expense" in fin.index:
                ie_s = fin.loc["Interest Expense"].dropna()
                if len(ie_s) > 0:
                    ie = abs(float(ie_s.iloc[0]))
                    if ie > 0:
                        cost_of_debt = max(0.02, min(0.12, ie / total_debt))
            if "Tax Provision" in fin.index and "Pretax Income" in fin.index:
                tp_s = fin.loc["Tax Provision"].dropna()
                pt_s = fin.loc["Pretax Income"].dropna()
                if len(tp_s) > 0 and len(pt_s) > 0 and float(pt_s.iloc[0]) > 0:
                    raw_tax = float(tp_s.iloc[0]) / float(pt_s.iloc[0])
                    tax_rate = max(0.0, min(0.35, raw_tax))
    except Exception:
        pass

    total_capital = market_cap + total_debt
    if total_capital > 0 and cost_of_debt is not None and total_debt > 0:
        w_equity = market_cap / total_capital
        w_debt = total_debt / total_capital
        wacc = w_equity * cost_of_equity + w_debt * cost_of_debt * (1.0 - tax_rate)
        wacc = max(0.075, min(0.135, wacc))
        return round(wacc, 4), "full_wacc"

    wacc = max(0.075, min(0.135, cost_of_equity))
    return round(wacc, 4), "capm_only"


def get_fcf_with_fallback(ticker_obj: yf.Ticker, info: Dict) -> Tuple[Optional[float], str]:
    fcf = info.get("freeCashflow")
    if fcf is not None and float(fcf) > 0:
        return float(fcf), "info_fcf"

    try:
        cf = ticker_obj.cashflow
        if cf is not None and not cf.empty:
            if "Free Cash Flow" in cf.index:
                s = cf.loc["Free Cash Flow"].dropna()
                if len(s) > 0 and float(s.iloc[0]) > 0:
                    return float(s.iloc[0]), "cf_direct"

            ocf_keys = ["Operating Cash Flow", "Total Cash From Operating Activities"]
            capex_keys = ["Capital Expenditure", "Capital Expenditures"]
            ocf = next(
                (float(cf.loc[k].dropna().iloc[0]) for k in ocf_keys if k in cf.index and not cf.loc[k].dropna().empty),
                None
            )
            capex = next(
                (float(cf.loc[k].dropna().iloc[0]) for k in capex_keys if k in cf.index and not cf.loc[k].dropna().empty),
                0.0
            )
            if ocf is not None:
                calc_fcf = ocf - abs(capex)
                if calc_fcf > 0:
                    return calc_fcf, "ocf_minus_capex"
    except Exception:
        pass

    return None, "missing"


def calculate_dcf(ticker_obj: yf.Ticker, current_price: float) -> Dict:
    try:
        info = ticker_obj.info or {}
        total_cash = float(info.get("totalCash") or 0)
        total_debt = float(info.get("totalDebt") or 0)
        shares = info.get("sharesOutstanding") or info.get("impliedSharesOutstanding")
        market_cap = float(info.get("marketCap") or ((float(shares) * current_price) if shares else 0))
        rev_growth = info.get("revenueGrowth")

        wacc, wacc_source = calculate_wacc(ticker_obj, info, market_cap, total_debt)
        fcf, fcf_source = get_fcf_with_fallback(ticker_obj, info)

        if fcf and fcf > 0 and shares and float(shares) > 0:
            shares = float(shares)
            if rev_growth is not None and isinstance(rev_growth, (int, float)):
                growth_rate = max(0.04, min(0.18, float(rev_growth)))
            else:
                growth_rate = 0.08

            pv_fcf = 0.0
            projected_fcf = fcf
            for year in range(1, PROJECTION_YEARS + 1):
                projected_fcf *= (1.0 + growth_rate)
                pv_fcf += projected_fcf / ((1.0 + wacc) ** year)

            terminal_value = (projected_fcf * (1.0 + TERMINAL_GROWTH)) / (wacc - TERMINAL_GROWTH)
            pv_terminal = terminal_value / ((1.0 + wacc) ** PROJECTION_YEARS)

            equity_value = (pv_fcf + pv_terminal) + total_cash - total_debt
            intrinsic_value = equity_value / shares

            if intrinsic_value > 0:
                margin_of_safety = (intrinsic_value - current_price) / intrinsic_value * 100.0
                return {
                    "intrinsic_value": round(intrinsic_value, 2),
                    "margin_of_safety_pct": round(margin_of_safety, 2),
                    "assumed_growth_pct": round(growth_rate * 100.0, 1),
                    "wacc_pct": round(wacc * 100.0, 2),
                    "wacc_source": wacc_source,
                    "valuation_method": f"DCF ({fcf_source})",
                    "dcf_status": "ok"
                }

        forward_eps = info.get("forwardEps")
        if forward_eps is not None and float(forward_eps) > 0:
            est_value = float(forward_eps) * EPS_FALLBACK_MULTIPLE
            margin_of_safety = (est_value - current_price) / est_value * 100.0
            return {
                "intrinsic_value": round(est_value, 2),
                "margin_of_safety_pct": round(margin_of_safety, 2),
                "assumed_growth_pct": None,
                "wacc_pct": round(wacc * 100.0, 2),
                "wacc_source": wacc_source,
                "valuation_method": f"EPS 備援 ({int(EPS_FALLBACK_MULTIPLE)}x)",
                "dcf_status": "eps_fallback"
            }

        return {
            "intrinsic_value": None,
            "margin_of_safety_pct": None,
            "assumed_growth_pct": None,
            "wacc_pct": round(wacc * 100.0, 2),
            "wacc_source": wacc_source,
            "valuation_method": "資料待補",
            "dcf_status": "insufficient_data"
        }

    except Exception as e:
        return {
            "intrinsic_value": None,
            "margin_of_safety_pct": None,
            "assumed_growth_pct": None,
            "wacc_pct": round(DEFAULT_WACC * 100.0, 2),
            "wacc_source": "error_fallback",
            "valuation_method": "資料待補",
            "dcf_status": f"error: {str(e)[:60]}"
        }


# ==========================================
# 4. Cash-Secured Put 篩選（含流動性、月結算日、50% 止盈價）
# ==========================================
def find_best_csp(ticker_obj: yf.Ticker, current_price: float) -> Optional[Dict]:
    try:
        expirations = ticker_obj.options
        if not expirations:
            return None

        today = datetime.now(timezone.utc).date()
        valid_exps: List[Tuple[str, int, bool]] = []
        for exp_str in expirations:
            exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            dte = (exp_date - today).days
            if TARGET_DTE_MIN <= dte <= TARGET_DTE_MAX:
                valid_exps.append((exp_str, dte, is_third_friday(exp_str)))

        if not valid_exps:
            return None

        # 優先選擇「標準月結算日」且最接近 35 DTE 的到期日
        valid_exps.sort(key=lambda x: (0 if x[2] else 1, abs(x[1] - 35)))
        best_exp, best_dte, is_monthly = valid_exps[0]
        T = best_dte / 365.0

        chain = ticker_obj.option_chain(best_exp)
        puts = chain.puts.copy()
        if puts.empty:
            return None

        puts = puts[(puts["strike"] < current_price) & (puts["strike"] >= current_price * 0.65)]
        puts = puts[puts["impliedVolatility"] > 0.05]

        candidates = []
        for _, row in puts.iterrows():
            strike = float(row["strike"])
            bid = float(row["bid"]) if pd.notna(row["bid"]) else 0.0
            ask = float(row["ask"]) if pd.notna(row["ask"]) else 0.0
            last_p = float(row["lastPrice"]) if pd.notna(row["lastPrice"]) else 0.0
            oi = int(row["openInterest"]) if pd.notna(row["openInterest"]) else 0
            iv = float(row["impliedVolatility"])

            # 流動性基礎保護：須有買價與一定未平倉量（若 bid/ask 皆缺則退回 lastPrice 僅作參考）
            if bid > 0 and ask > 0:
                mid = (bid + ask) / 2.0
                if oi < MIN_OPEN_INTEREST:
                    continue
            else:
                mid = last_p

            if mid <= 0.05:
                continue

            delta = calc_put_delta(current_price, strike, T, RISK_FREE_RATE, iv)
            if not (TARGET_DELTA_MIN <= delta <= TARGET_DELTA_MAX):
                continue

            premium_yield_ann = (mid / strike) * (365.0 / best_dte) * 100.0
            combined_yield_ann = premium_yield_ann + (SGOV_YIELD * 100.0)
            breakeven = strike - mid
            take_profit_50 = mid * 0.5  # Tastytrade 50% 獲利平倉目標價

            candidates.append({
                "expiration": best_exp,
                "dte": best_dte,
                "is_monthly_exp": is_monthly,
                "open_interest": oi,
                "strike": round(strike, 2),
                "mid_price": round(mid, 2),
                "take_profit_50_price": round(take_profit_50, 2),
                "iv_pct": round(iv * 100.0, 1),
                "delta": round(delta, 3),
                "breakeven": round(breakeven, 2),
                "discount_to_spot_pct": round((current_price - breakeven) / current_price * 100.0, 2),
                "premium_yield_ann_pct": round(premium_yield_ann, 2),
                "combined_yield_ann_pct": round(combined_yield_ann, 2)
            })

        if not candidates:
            return None

        candidates.sort(key=lambda x: x["premium_yield_ann_pct"], reverse=True)
        return candidates[0]
    except Exception:
        return None


def compute_composite_score(dcf: Dict, csp: Optional[Dict]) -> float:
    score = 0.0
    mos = dcf.get("margin_of_safety_pct")
    if mos is not None:
        mos_score = max(0.0, min(100.0, mos + 50.0))
        score += mos_score * 0.55
    else:
        score += 20.0

    if csp is not None:
        yield_ann = csp.get("premium_yield_ann_pct", 0.0)
        yield_score = max(0.0, min(100.0, (yield_ann / 40.0) * 100.0))
        score += yield_score * 0.45

    return round(score, 2)


def main():
    print(f"[{datetime.now(timezone.utc).isoformat()}] 開始掃描 VIX 與 {len(WATCHLIST)} 檔美股...")
    market_regime = fetch_vix_regime()
    print(f" -> 市場情緒: VIX={market_regime['vix']} ({market_regime['label']})")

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
            print(f"完成 (現價: ${spot_price:.2f}, 估值: {dcf.get('intrinsic_value')} [{dcf.get('valuation_method')}], 綜合分: {score})")
        except Exception as e:
            print(f"錯誤: {e}")

    results.sort(key=lambda x: x["composite_score"], reverse=True)
    top_5 = results[:5]

    output_payload = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "market_regime": market_regime,
        "model_assumptions": {
            "risk_free_rate_pct": round(RISK_FREE_RATE * 100.0, 2),
            "expected_market_return_pct": round(EXPECTED_MARKET_RETURN * 100.0, 2),
            "sgov_yield_pct": round(SGOV_YIELD * 100.0, 2),
            "default_wacc_pct": round(DEFAULT_WACC * 100.0, 2),
            "terminal_growth_pct": round(TERMINAL_GROWTH * 100.0, 2),
            "eps_fallback_multiple": EPS_FALLBACK_MULTIPLE,
            "min_open_interest": MIN_OPEN_INTEREST,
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
