"""
News Scout MCP tools — fetch, deduplicate, score, and archive financial news.
API keys are read from environment variables; tools return empty results (not errors)
when keys are absent so the pipeline degrades gracefully.
"""
import os
import json
import pathlib
import hashlib
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from mcp.server.fastmcp import FastMCP


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _days_ago(n: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=n)


# ---------- Fetch tools ----------

def fetch_alphavantage(ticker: str, days_back: int, limit: int) -> list[dict]:
    key = os.environ.get("ALPHAVANTAGE_KEY")
    if not key:
        return []
    import requests
    cutoff = _days_ago(days_back)
    url = (
        f"https://www.alphavantage.co/query"
        f"?function=NEWS_SENTIMENT&tickers={ticker}&limit={limit}&apikey={key}"
    )
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    items = []
    for x in r.json().get("feed", []):
        pub = x.get("time_published", "")
        # AV format: 20240115T143000
        try:
            pub_dt = datetime.strptime(pub, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        except ValueError:
            pub_dt = datetime.now(timezone.utc)
        if pub_dt < cutoff:
            continue
        items.append({
            "title": x.get("title", ""),
            "url": x.get("url", ""),
            "published_at": pub_dt.isoformat(),
            "source": x.get("source", "Alpha Vantage"),
            "summary": x.get("summary", "")[:500],
            "sentiment_score": x.get("overall_sentiment_score"),
            "sentiment_label": x.get("overall_sentiment_label"),
        })
    return items


def fetch_finnhub(ticker: str, days_back: int) -> list[dict]:
    key = os.environ.get("FINNHUB_KEY")
    if not key:
        return []
    import requests
    today = datetime.now(timezone.utc).date()
    frm = (today - timedelta(days=days_back)).isoformat()
    to = today.isoformat()
    url = (
        f"https://finnhub.io/api/v1/company-news"
        f"?symbol={ticker}&from={frm}&to={to}&token={key}"
    )
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    items = []
    for x in r.json():
        pub_dt = datetime.fromtimestamp(x.get("datetime", 0), tz=timezone.utc)
        items.append({
            "title": x.get("headline", ""),
            "url": x.get("url", ""),
            "published_at": pub_dt.isoformat(),
            "source": x.get("source", "Finnhub"),
            "summary": x.get("summary", "")[:500],
            "sentiment_score": None,
            "sentiment_label": None,
        })
    return items


def fetch_yfinance_news(ticker: str) -> list[dict]:
    import yfinance as yf
    items = []
    for x in yf.Ticker(ticker.upper()).news or []:
        pub_ts = x.get("providerPublishTime") or x.get("content", {}).get("pubDate")
        if isinstance(pub_ts, int):
            pub_dt = datetime.fromtimestamp(pub_ts, tz=timezone.utc).isoformat()
        else:
            pub_dt = str(pub_ts or "")
        items.append({
            "title": x.get("title") or x.get("content", {}).get("title", ""),
            "url": x.get("link") or x.get("content", {}).get("canonicalUrl", {}).get("url", ""),
            "published_at": pub_dt,
            "source": x.get("publisher") or x.get("content", {}).get("provider", {}).get("displayName", "Yahoo Finance"),
            "summary": "",
            "sentiment_score": None,
            "sentiment_label": None,
        })
    return items


def fetch_8k(ticker: str, days_back: int) -> list[dict]:
    import requests
    from tools.edgar import _ticker_to_cik
    try:
        cik = _ticker_to_cik(ticker)
    except Exception:
        return []

    r = requests.get(
        f"https://data.sec.gov/submissions/CIK{cik}.json",
        headers={"User-Agent": "Heath Renfroe Research heath.renfroe081202@gmail.com"},
        timeout=15,
    )
    r.raise_for_status()
    filings = r.json()["filings"]["recent"]
    cutoff = _days_ago(days_back).date()
    items = []
    for form, acc, date, description in zip(
        filings["form"],
        filings["accessionNumber"],
        filings["filingDate"],
        filings.get("primaryDocument", [""] * len(filings["form"])),
    ):
        if form != "8-K":
            continue
        try:
            filed = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            continue
        if filed < cutoff:
            continue
        url = (
            f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
            f"{acc.replace('-', '')}/{acc}-index.htm"
        )
        items.append({
            "title": f"8-K: {ticker.upper()} ({date})",
            "url": url,
            "published_at": date,
            "source": "SEC EDGAR",
            "summary": "",
            "sentiment_score": None,
            "sentiment_label": None,
        })
    return items


def fetch_google_rss(query: str) -> list[dict]:
    import feedparser
    feed = feedparser.parse(
        f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    )
    items = []
    for e in feed.entries:
        items.append({
            "title": getattr(e, "title", ""),
            "url": getattr(e, "link", ""),
            "published_at": getattr(e, "published", ""),
            "source": getattr(getattr(e, "source", None), "title", "Google News"),
            "summary": getattr(e, "summary", "")[:500],
            "sentiment_score": None,
            "sentiment_label": None,
        })
    return items


def fetch_reddit(subreddits: list[str], ticker: str, days_back: int) -> list[dict]:
    client_id = os.environ.get("REDDIT_CLIENT_ID")
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if not client_id or not client_secret:
        return []
    import praw
    reddit = praw.Reddit(
        client_id=client_id,
        client_secret=client_secret,
        user_agent="Blueprint10KAnalyzer/0.1",
    )
    cutoff = _days_ago(days_back).timestamp()
    items = []
    for sub in subreddits:
        try:
            for post in reddit.subreddit(sub).search(ticker, limit=50, sort="new"):
                if post.created_utc < cutoff:
                    continue
                items.append({
                    "title": post.title,
                    "url": f"https://reddit.com{post.permalink}",
                    "published_at": datetime.fromtimestamp(
                        post.created_utc, tz=timezone.utc
                    ).isoformat(),
                    "source": f"r/{sub}",
                    "summary": post.selftext[:500],
                    "sentiment_score": None,
                    "sentiment_label": None,
                    "tag": "RETAIL_SENTIMENT",
                })
        except Exception:
            continue
    return items


# ---------- Processing ----------

def dedupe(articles: list[dict]) -> list[dict]:
    seen_urls: set[str] = set()
    kept: list[dict] = []
    for a in articles:
        url = a.get("url", "")
        if url and url in seen_urls:
            continue
        title = a.get("title", "").lower()
        if any(
            SequenceMatcher(None, title, k.get("title", "").lower()).ratio() > 0.85
            for k in kept
        ):
            continue
        if url:
            seen_urls.add(url)
        kept.append(a)
    return kept


def vader_score(text: str) -> dict:
    try:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        scores = SentimentIntensityAnalyzer().polarity_scores(text)
    except ImportError:
        # Fallback: neutral if VADER not installed
        scores = {"compound": 0.0, "pos": 0.0, "neu": 1.0, "neg": 0.0}
    return {
        "compound": round(scores["compound"], 4),
        "pos": round(scores["pos"], 4),
        "neu": round(scores["neu"], 4),
        "neg": round(scores["neg"], 4),
    }


def archive_brief(brief: dict, ticker: str) -> dict:
    fetched_at = brief.get("fetched_at", _utcnow()).replace(":", "-")
    path = pathlib.Path(f"news_archive/{ticker.upper()}_{fetched_at}.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(brief, indent=2), encoding="utf-8")
    return {"archived_at": str(path)}


# ---------- Registration ----------

def register_news_tools(mcp: FastMCP) -> None:

    @mcp.tool()
    def mcp_news_fetch_alphavantage(
        ticker: str, days_back: int = 90, limit: int = 50
    ) -> list:
        """
        Alpha Vantage News & Sentiment API — sentiment-scored financial news.
        Requires ALPHAVANTAGE_KEY env var. Returns [] if key absent.
        """
        return fetch_alphavantage(ticker, days_back, limit)

    @mcp.tool()
    def mcp_news_fetch_finnhub(ticker: str, days_back: int = 90) -> list:
        """
        Finnhub company news. Requires FINNHUB_KEY env var. Returns [] if key absent.
        """
        return fetch_finnhub(ticker, days_back)

    @mcp.tool()
    def mcp_news_fetch_yfinance(ticker: str) -> list:
        """
        yfinance .news endpoint — free, no API key required.
        Returns recent news headlines for the ticker.
        """
        return fetch_yfinance_news(ticker)

    @mcp.tool()
    def mcp_news_fetch_8k(ticker: str, days_back: int = 90) -> list:
        """
        SEC EDGAR 8-K material event filings for the ticker within days_back.
        Free — no API key. Uses same EDGAR pipeline as the 10-K fetch.
        """
        return fetch_8k(ticker, days_back)

    @mcp.tool()
    def mcp_news_fetch_google_rss(query: str) -> list:
        """
        Google News RSS feed for a search query. Free, no auth.
        Tip: pass '{ticker} {company_name}' as query for best coverage.
        """
        return fetch_google_rss(query)

    @mcp.tool()
    def mcp_news_fetch_reddit(
        subreddits: list, ticker: str, days_back: int = 90
    ) -> list:
        """
        Reddit posts via PRAW. Requires REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET env vars.
        All results tagged RETAIL_SENTIMENT — never treat as fact.
        """
        return fetch_reddit(subreddits, ticker, days_back)

    @mcp.tool()
    def mcp_news_dedupe(articles: list) -> list:
        """
        Deduplicate articles across sources.
        Drops exact URL duplicates and near-duplicate titles (>85% similarity).
        """
        return dedupe(articles)

    @mcp.tool()
    def mcp_sentiment_score(text: str) -> dict:
        """
        Deterministic VADER sentiment baseline.
        Returns {compound, pos, neu, neg}. Compound: -1 (most negative) to +1 (most positive).
        Falls back to neutral scores if vaderSentiment is not installed.
        """
        return vader_score(text)

    @mcp.tool()
    def mcp_news_archive(brief: dict, ticker: str) -> dict:
        """
        Archive a news brief JSON to news_archive/{ticker}_{timestamp}.json.
        Used for audit trails and future RAG retrieval.
        Returns {archived_at: path}.
        """
        return archive_brief(brief, ticker)
