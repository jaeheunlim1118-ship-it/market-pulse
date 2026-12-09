# MarketPulse

**Personal financial monitoring and news intelligence, built with AI-assisted Python development.**

MarketPulse began as a personal tool to monitor SPYM-related market conditions without manually checking multiple sources. It combines three independent monitoring pipelines with mobile notifications and GitHub Actions automation.

## Features

| Module | Function |
| --- | --- |
| Market signals | Checks CNN Fear & Greed (≤13) and S&P 500 drawdown (≥10% from the highest close over 42 trading days). Distinguishes one condition from both conditions. |
| Financial news | Collects Google News RSS headlines for 50 major S&P 500 companies, scores and deduplicates articles, and selects up to five headlines with at most one per company. |
| Social monitoring | Uses Playwright and Chromium to collect recent posts from a configurable public Threads account, filters to the preceding 24 hours, and splits long notifications safely by UTF-8 byte length. |

## Architecture

```mermaid
flowchart TD
  A[GitHub Actions] --> B[Market signal engine]
  A --> C[News ranking engine]
  A --> D[Social monitoring engine]
  E[CNN and Yahoo Finance] --> B
  F[Google News RSS] --> C
  G[Public Threads profile] --> D
  B --> H[Mobile notifications]
  C --> H
  D --> H
```

## News ranking methodology

The rule-based score combines a manually assigned company importance tier, event keyword severity, publisher weighting and recency. Similar headlines are grouped using sequence similarity and word overlap; additional source coverage contributes a capped bonus. The final selection excludes low-scoring and non-event articles and limits each company to one headline. Company tiers are heuristic, not live index weights. The ranking is deterministic, not an LLM-based classifier.

## Technology

Python 3.12 · requests · yfinance · feedparser · Playwright · Chromium · GitHub Actions · ntfy

## Setup

1. Create your own repository from these files.
2. In Settings → Secrets and variables → Actions, configure `NTFY_TOPIC` and, if required, `NTFY_TOKEN`. Use a protected topic where possible; an unprotected topic is not private merely because its name is hard to guess.
3. For social monitoring, create an Actions repository variable `THREADS_USERNAME` with a public account name (without @). Use only sources you are authorized to access and comply with applicable platform terms.
4. Open Actions and manually run the desired workflow. The price module also supports optional `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `CALLMEBOT_PHONE`, and `CALLMEBOT_APIKEY` secrets.
5. After successful testing, uncomment the schedule in each workflow if desired. Example schedules use 14:30 UTC (15:30 Paris in winter, 16:30 in summer). Market signals run weekdays; the other two can run daily.

For local development, install `pip install -r requirements.txt`. For social monitoring also install `pip install playwright` and run `playwright install chromium`. Set the relevant environment variables before executing a script.

## Limitations

- Market signals use the S&P 500 index as a proxy, not the SPYM ETF price. The latest daily bar may be incomplete during trading hours.
- CNN uses an unofficial endpoint; Yahoo Finance, RSS feeds and Threads page structure can change. Partial RSS failures can reduce coverage.
- News scores are heuristic, not verified measures of financial materiality. The tool does not place trades.
- Social monitoring is sensitive to page changes and access restrictions. Review platform terms before use.
- This public portfolio snapshot has manual workflows enabled by default; scheduled runs require opt-in. Live integrations require user configuration.

## Development approach

Designed around a personal investment-monitoring problem, implemented through AI-assisted coding and iterated through workflow configuration and notification testing. This repository demonstrates problem definition, data integration, rule-based ranking, automation and delivery rather than a production-grade investment platform.

For informational and educational purposes only.
