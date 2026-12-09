"""
SPYM dip alert -> phone notification (ntfy, Telegram or WhatsApp)

Checks two conditions every run:
  A. CNN Fear & Greed Index <= 13
  B. S&P 500 latest close is at least 10% below its highest close
     over the last ~2 months (42 trading days, latest close included)

Sends a mobile notification with the status. Information only, not investment advice.

Set up ONE OR MORE channels as GitHub Secrets (unset channels are skipped):
  ntfy (easiest):  NTFY_TOPIC          a long, hard-to-guess topic name you subscribe to in the ntfy app
  Telegram:        TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
  WhatsApp:        CALLMEBOT_PHONE (international format), CALLMEBOT_APIKEY
Optional:
  SEND_ONLY_ON_SIGNAL  "true" = message only when at least one condition is met
"""
import os
import sys
import urllib.parse
from datetime import datetime, timezone

import requests
import yfinance as yf

FG_THRESHOLD = 13          # condition A: index <= 13
DD_THRESHOLD = -10.0       # condition B: drawdown <= -10 %
LOOKBACK_DAYS = 42         # ~2 months of trading days

CNN_URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
HEADERS = {  # CNN's data endpoint is unofficial and tends to reject requests without a browser-like header
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://edition.cnn.com/",
}


def get_fear_greed():
    """Return (score, rating, date_str) or (None, None, error message)."""
    try:
        r = requests.get(CNN_URL, headers=HEADERS, timeout=20)
        r.raise_for_status()
        fg = r.json()["fear_and_greed"]
        ts = datetime.fromisoformat(fg["timestamp"].replace("Z", "+00:00"))
        return round(float(fg["score"]), 1), fg.get("rating", ""), ts.strftime("%m/%d")
    except Exception as e:  # endpoint is unofficial: it can change or block
        return None, None, f"F&G 조회 실패 ({type(e).__name__})"


def get_drawdown():
    """Return dict with latest close, 2-month high and drawdown %."""
    hist = yf.Ticker("^GSPC").history(period="6mo")["Close"].dropna()
    window = hist.tail(LOOKBACK_DAYS)
    latest_date, latest = window.index[-1], float(window.iloc[-1])
    high_date, high = window.idxmax(), float(window.max())
    dd = (latest / high - 1) * 100
    return {
        "latest": latest, "latest_date": latest_date.strftime("%m/%d"),
        "high": high, "high_date": high_date.strftime("%m/%d"),
        "dd": dd,
    }


def build_message(fg_score, fg_rating, fg_date, d):
    a = fg_score is not None and fg_score <= FG_THRESHOLD
    b = d["dd"] <= DD_THRESHOLD

    if a and b:
        head = "🚨 SPYM 매수 알람: 두 조건 모두 충족"
    elif a or b:
        head = "⚠️ 두 조건 중 하나 충족"
    else:
        head = "오늘은 신호 없음"

    fg_line = (f"{'✅' if a else '❌'} 공포탐욕지수 {fg_score} ({fg_rating}, {fg_date}) · 기준 ≤{FG_THRESHOLD}"
               if fg_score is not None else f"❔ {fg_date}")
    dd_line = (f"{'✅' if b else '❌'} S&P 500 {d['latest']:,.2f} ({d['latest_date']}) · "
               f"2개월 고점 {d['high']:,.2f} ({d['high_date']}) 대비 {d['dd']:.1f}% · 기준 {DD_THRESHOLD:.0f}%")
    return "\n".join([head, fg_line, dd_line, "투자 조언이 아닙니다."]), (a or b)


def send_whatsapp(text):
    phone = os.environ["CALLMEBOT_PHONE"]
    key = os.environ["CALLMEBOT_APIKEY"]
    url = ("https://api.callmebot.com/whatsapp.php?phone=" + urllib.parse.quote(phone)
           + "&text=" + urllib.parse.quote(text) + "&apikey=" + urllib.parse.quote(key))
    r = requests.get(url, timeout=30)
    print("CallMeBot:", r.status_code)
    r.raise_for_status()


def send_telegram(text):
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text}, timeout=30)
    print("Telegram:", r.status_code)
    r.raise_for_status()


def send_ntfy(text, urgent):
    topic = os.environ["NTFY_TOPIC"]
    headers = {"Title": "SPYM alert", "Priority": "high" if urgent else "default"}
    if os.getenv("NTFY_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['NTFY_TOKEN']}"
    r = requests.post(f"https://ntfy.sh/{topic}", data=text.encode("utf-8"),
                      headers=headers,
                      timeout=30)
    print("ntfy:", r.status_code)
    r.raise_for_status()


def main():
    fg_score, fg_rating, fg_date = get_fear_greed()
    d = get_drawdown()
    text, any_signal = build_message(fg_score, fg_rating, fg_date, d)
    print(text)
    only_signal = os.getenv("SEND_ONLY_ON_SIGNAL", "false").lower() == "true"
    if any_signal or not only_signal:
        sent = False
        if os.getenv("NTFY_TOPIC"):
            send_ntfy(text, any_signal); sent = True
        if os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"):
            send_telegram(text); sent = True
        if os.getenv("CALLMEBOT_APIKEY") and os.getenv("CALLMEBOT_PHONE"):
            send_whatsapp(text); sent = True
        if not sent:
            print("(no channel configured: printed only)")


if __name__ == "__main__":
    sys.exit(main())
