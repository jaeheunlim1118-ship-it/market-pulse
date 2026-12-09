
import os
import re
import time
import html
import requests
import feedparser

from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from difflib import SequenceMatcher
from concurrent.futures import ThreadPoolExecutor


# ==========================================
# 1. SETTINGS
# ==========================================

NTFY_TOPIC = os.environ["NTFY_TOPIC"]
NTFY_SERVER = "https://ntfy.sh"

TOP_N = 5
HOURS_LOOKBACK = 24
MIN_SCORE = 25

NOW = datetime.now(timezone.utc)
CUTOFF = NOW - timedelta(hours=HOURS_LOOKBACK)


# ==========================================
# 2. MAJOR S&P 500 COMPANIES
# ==========================================

# Approximate importance tiers.
# These are not live index weights.

COMPANIES = {
    "NVDA": ("NVIDIA", 30),
    "MSFT": ("Microsoft", 30),
    "AAPL": ("Apple", 30),
    "AMZN": ("Amazon", 28),
    "GOOGL": ("Alphabet Google", 28),
    "META": ("Meta Platforms", 27),
    "AVGO": ("Broadcom", 26),
    "TSLA": ("Tesla", 25),
    "BRK-B": ("Berkshire Hathaway", 24),
    "JPM": ("JPMorgan", 23),
    "WMT": ("Walmart", 22),
    "LLY": ("Eli Lilly", 22),
    "V": ("Visa Inc", 21),
    "MA": ("Mastercard", 21),
    "XOM": ("Exxon Mobil", 20),
    "COST": ("Costco", 20),
    "ORCL": ("Oracle", 20),
    "NFLX": ("Netflix", 19),
    "UNH": ("UnitedHealth", 19),
    "HD": ("Home Depot", 18),
    "PG": ("Procter Gamble", 18),
    "JNJ": ("Johnson Johnson", 18),
    "ABBV": ("AbbVie", 17),
    "BAC": ("Bank of America", 17),
    "CRM": ("Salesforce", 17),
    "AMD": ("Advanced Micro Devices", 17),
    "CVX": ("Chevron", 16),
    "KO": ("Coca Cola", 16),
    "PEP": ("PepsiCo", 16),
    "CSCO": ("Cisco", 16),
    "PLTR": ("Palantir", 16),
    "IBM": ("IBM", 15),
    "WFC": ("Wells Fargo", 15),
    "GE": ("GE Aerospace", 15),
    "CAT": ("Caterpillar", 15),
    "GS": ("Goldman Sachs", 15),
    "MS": ("Morgan Stanley", 15),
    "MRK": ("Merck", 14),
    "RTX": ("RTX Corporation", 14),
    "LIN": ("Linde", 14),
    "MCD": ("McDonald's", 14),
    "DIS": ("Walt Disney", 14),
    "QCOM": ("Qualcomm", 14),
    "NOW": ("ServiceNow", 14),
    "INTU": ("Intuit", 13),
    "AMAT": ("Applied Materials", 13),
    "UBER": ("Uber Technologies", 13),
    "ISRG": ("Intuitive Surgical", 13),
    "MU": ("Micron Technology", 13),
    "BLK": ("BlackRock", 13),
}


# ==========================================
# 3. NEWS IMPORTANCE KEYWORDS
# ==========================================

EVENT_SCORES = {
    "bankruptcy": 30,
    "default": 28,
    "guidance cut": 30,
    "cuts forecast": 30,
    "raises guidance": 28,
    "raises forecast": 28,
    "profit warning": 30,
    "earnings miss": 28,
    "earnings beat": 25,
    "misses estimates": 28,
    "beats estimates": 25,
    "export restrictions": 28,
    "export controls": 28,
    "antitrust": 25,
    "acquisition": 25,
    "merger": 25,
    "investigation": 23,
    "lawsuit": 18,
    "tariff": 25,
    "sanctions": 25,
    "ceo resigns": 25,
    "ceo steps down": 25,
    "layoffs": 20,
    "job cuts": 20,
    "restructuring": 22,
    "capital expenditure": 20,
    "capex": 20,
    "data center": 15,
    "investment": 15,
    "partnership": 12,
    "quarterly results": 25,
    "earnings": 20,
    "revenue": 15,
    "forecast": 15,
    "guidance": 20,
    "buyback": 15,
    "dividend": 10,
    "downgrade": 8,
    "upgrade": 8,
    "price target": 5,
}

SOURCE_SCORES = {
    "reuters": 5,
    "bloomberg": 5,
    "financial times": 5,
    "the wall street journal": 5,
    "associated press": 5,
    "cnbc": 4,
    "marketwatch": 4,
    "barron's": 4,
    "yahoo finance": 3,
    "investing.com": 3,
}

IGNORE_KEYWORDS = [
    "stocks to buy",
    "should you buy",
    "millionaire",
    "motley fool",
    "prediction for",
    "best stocks",
    "top stocks to",
    "buy the dip",
    "technical analysis",
    "price prediction",
    "is it too late",
]


# ==========================================
# 4. GOOGLE NEWS RSS
# ==========================================

def fetch_news(ticker, company, weight, market=False):

    if market:
        query = company + " when:1d"
    else:
        query = f'"{company}" stock when:1d'

    params = urlencode({
        "q": query,
        "hl": "en-US",
        "gl": "US",
        "ceid": "US:en",
    })

    url = "https://news.google.com/rss/search?" + params

    try:
        response = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()
        feed = feedparser.parse(response.content)

    except Exception as error:
        print(f"RSS error for {ticker}: {error}")
        return None

    articles = []

    for entry in feed.entries:

        published = entry.get("published_parsed")

        if not published:
            continue

        published_at = datetime(
            *published[:6],
            tzinfo=timezone.utc
        )

        if published_at < CUTOFF:
            continue

        title = html.unescape(entry.get("title", ""))
        source = entry.get("source", {}).get(
            "title", "Unknown"
        )

        if title.endswith(" - " + source):
            title = title[:-(len(source) + 3)]

        if not title:
            continue

        title_lower = title.lower()

        if any(word in title_lower for word in IGNORE_KEYWORDS):
            continue

        if not market:
            names = [
                company.lower(),
                company.lower().split()[0],
                ticker.lower(),
            ]

            if not any(
                re.search(
                    r"\b" + re.escape(name) + r"\b",
                    title_lower
                )
                for name in names
            ):
                continue

        articles.append({
            "ticker": ticker,
            "company": company,
            "weight": weight,
            "title": title,
            "source": source,
            "link": entry.get("link", ""),
            "published": published_at,
        })

    return articles


# ==========================================
# 5. IMPORTANCE SCORING
# ==========================================

def calculate_score(article):

    title = article["title"].lower()
    source = article["source"].lower()

    event_score = max(
        [
            score
            for keyword, score in EVENT_SCORES.items()
            if re.search(
                r"\b" + re.escape(keyword) + r"\b",
                title
            )
        ],
        default=0,
    )

    source_score = max(
        [
            score
            for name, score in SOURCE_SCORES.items()
            if name in source
        ],
        default=1,
    )

    age_hours = (
        NOW - article["published"]
    ).total_seconds() / 3600

    recency_score = max(
        0,
        15 * (1 - age_hours / HOURS_LOOKBACK)
    )

    article["event_score"] = event_score

    return round(
        article["weight"]
        + event_score
        + source_score
        + recency_score
    )


# ==========================================
# 6. DUPLICATE REMOVAL
# ==========================================

def normalize_title(title):

    title = title.lower()
    title = re.sub(r"[^a-z0-9\s]", "", title)

    return " ".join(title.split())


def is_similar(title_a, title_b):

    a = normalize_title(title_a)
    b = normalize_title(title_b)

    similarity = SequenceMatcher(
        None, a, b
    ).ratio()

    words_a = set(a.split())
    words_b = set(b.split())

    union = words_a | words_b

    overlap = (
        len(words_a & words_b) / len(union)
        if union else 0
    )

    return similarity >= 0.78 or overlap >= 0.70


def deduplicate(articles):

    articles.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    unique = []

    for article in articles:

        matched = False

        for existing in unique:

            if (
                article["link"] == existing["link"]
                or is_similar(
                    article["title"],
                    existing["title"]
                )
            ):

                existing["sources"].add(
                    article["source"]
                )

                matched = True
                break

        if not matched:

            article["sources"] = {
                article["source"]
            }

            unique.append(article)

    for article in unique:

        coverage_bonus = min(
            (len(article["sources"]) - 1) * 5,
            20
        )

        article["score"] = min(
            article["score"] + coverage_bonus,
            100
        )

    return sorted(
        unique,
        key=lambda x: x["score"],
        reverse=True
    )


# ==========================================
# 7. NTFY NOTIFICATION
# ==========================================

def send_notification(title, message, link=None):

    headers = {
        "Title": title,
        "Tags": "newspaper,chart_with_upwards_trend",
        "Priority": "default",
    }

    if link:
        headers["Click"] = link

    token = os.getenv("NTFY_TOKEN")

    if token:
        headers["Authorization"] = f"Bearer {token}"

    response = requests.post(
        f"{NTFY_SERVER}/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers=headers,
        timeout=30,
    )

    response.raise_for_status()

    print("Notification sent successfully.")


# ==========================================
# 8. MAIN
# ==========================================

def main():

    all_articles = []
    successful_feeds = 0

    print("Collecting S&P 500 company news...")

    jobs = [
        (ticker, company, weight, False)
        for ticker, (company, weight)
        in COMPANIES.items()
    ]

    jobs.extend([
        (
            "MARKET",
            '"S&P 500" (earnings OR merger OR acquisition)',
            15,
            True,
        ),
        (
            "MARKET",
            '"S&P 500" (guidance OR regulation OR tariffs)',
            15,
            True,
        ),
        (
            "MARKET",
            '"S&P 500" (bankruptcy OR investigation OR layoffs)',
            15,
            True,
        ),
    ])

    with ThreadPoolExecutor(max_workers=4) as executor:

        results = executor.map(
            lambda job: fetch_news(*job),
            jobs
        )

        for result in results:

            if result is not None:
                successful_feeds += 1
                all_articles.extend(result)

    print(f"Successful feeds: {successful_feeds}/{len(jobs)}")
    print(f"Articles collected: {len(all_articles)}")

    if successful_feeds == 0:
        raise RuntimeError("All RSS requests failed.")

    for article in all_articles:
        article["score"] = calculate_score(article)

    ranked = deduplicate(all_articles)


    top_news = []
    seen_companies = set()

    for article in ranked:

        if article["score"] < MIN_SCORE:
            continue

        if article["event_score"] <= 0:
            continue

        ticker = article["ticker"]

        # Company news only.
        if ticker == "MARKET":
            continue

        # Maximum one article per company.
        if ticker in seen_companies:
            continue

        top_news.append(article)
        seen_companies.add(ticker)

        if len(top_news) >= TOP_N:
            break

    if not top_news:

        send_notification(
            "SPYM Daily News",
            "No major news passed today's filters.\n"
            f"Feeds checked: {successful_feeds}/{len(jobs)}"
        )

        return

    lines = [
        f"Date: {NOW.strftime('%Y-%m-%d')}",
        f"Articles scanned: {len(all_articles)}",
        f"Feeds checked: {successful_feeds}/{len(jobs)}",
        "",
    ]

    for i, article in enumerate(top_news, 1):

        lines.extend([
            f"{i}. [{article['ticker']}] "
            f"Score: {article['score']}/100",
            article["title"],
            f"Source: {article['source']}",
            article["link"],
            "",
        ])

    message = "\n".join(lines)

    # Keep messages below the default ntfy size limit.
    if len(message.encode("utf-8")) > 3800:

        for i, article in enumerate(top_news, 1):

            send_notification(
                f"SPYM News {i}/{len(top_news)}",
                f"[{article['ticker']}] "
                f"Score: {article['score']}/100\n"
                f"{article['title']}\n"
                f"Source: {article['source']}",
                article["link"]
            )

            time.sleep(1)

    else:

        send_notification(
            "SPYM Daily News | Top Headlines",
            message,
            top_news[0]["link"]
        )


if __name__ == "__main__":
    main()
