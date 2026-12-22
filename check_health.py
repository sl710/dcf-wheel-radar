import json
import os
import smtplib
from email.message import EmailMessage

DATA_PATH = os.path.join("data", "daily_report.json")
SITE_URL = os.getenv("SITE_URL", "https://dcf-wheel-radar.vercel.app").rstrip("/")

SMTP_USER = os.getenv("ALERT_EMAIL_USER", "")
SMTP_PASS = os.getenv("ALERT_EMAIL_PASS", "")
ALERT_TO = os.getenv("ALERT_EMAIL_TO", SMTP_USER)

# 關鍵錯誤關鍵字（牽涉 API 成本、額度用盡、金鑰失效）
CRITICAL_API_KEYWORDS = ("401", "403", "404", "429", "quota", "rate limit", "billing", "insufficient", "api_key")


def send_email_alert(subject: str, body: str) -> None:
    if not SMTP_USER or not SMTP_PASS:
        print("⚠️ 未設定 Email Secrets，僅在日誌輸出：\n" + subject + "\n" + body)
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = ALERT_TO
    msg.set_content(body)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.login(SMTP_USER, SMTP_PASS)
            smtp.send_message(msg)
        print(f"✅ 已寄出重要異常通知至 {ALERT_TO}")
    except Exception as e:
        print(f"❌ 寄信失敗: {e}")


def main():
    # 1. 嚴重錯誤：核心資料檔遺失或損毀（網站會直接掛掉）
    if not os.path.exists(DATA_PATH):
        send_email_alert(
            "🚨 [DCF 雷達重大異常] 找不到 daily_report.json",
            f"系統執行完畢但找不到 {DATA_PATH}，網站將無法更新。\n請檢查 Actions：https://github.com/sl710/dcf-wheel-radar/actions",
        )
        return

    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        send_email_alert(
            "🚨 [DCF 雷達重大異常] daily_report.json 損毀",
            f"JSON 解析失敗：{e}\n請檢查 Actions：https://github.com/sl710/dcf-wheel-radar/actions",
        )
        return

    critical_issues = []
    updated_at = data.get("generated_at_utc", "未知時間")
    items = data.get("top_5_enriched") or data.get("top_5_signals") or []

    # 2. 嚴重影響呈現：首頁標的嚴重不足（< 3 檔）
    if len(items) < 3:
        critical_issues.append(f"【嚴重呈現異常】首頁標的僅剩 {len(items)} 檔（可能資料源大斷線）")

    # 3. 成本 / API 失效：偵測到額度超支、金鑰失效或模型錯誤（只彙整一次，不洗版）
    api_error_tickers = []
    for item in items:
        t = item.get("ticker", "UNKNOWN")
        thesis = str((item.get("ai_analysis") or {}).get("trade_thesis", "")).lower()
        if any(kw in thesis for kw in CRITICAL_API_KEYWORDS):
            api_error_tickers.append(t)

    if api_error_tickers:
        critical_issues.append(
            f"【API / 成本異常】偵測到 {', '.join(api_error_tickers)} 觸發金鑰、額度或模型錯誤（401/403/404/429/Quota）"
        )

    if critical_issues:
        subject = f"🚨 [DCF 雷達重要異常] {len(critical_issues)} 項需處理 ({updated_at[:10]})"
        body = (
            f"更新時間 (UTC)：{updated_at}\n\n"
            + "\n".join(f"- {i}" for i in critical_issues)
            + f"\n\n網站：{SITE_URL}\n"
            + "Actions：https://github.com/sl710/dcf-wheel-radar/actions\n"
        )
        send_email_alert(subject, body)
    else:
        print("✅ 重大健康檢查通過（無開天窗、無 API/成本異常），不寄送通知信。")


if __name__ == "__main__":
    main()
