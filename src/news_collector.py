
import json
import hashlib
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus

import feedparser

# Project paths
ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "sources.json"
OUTPUT_DIR = ROOT / "data"
OUTPUT_FILE = OUTPUT_DIR / "collected_news.json"

# Settings
DAYS_BACK = 7
MAX_ARTICLES = 30
REQUEST_DELAY = 1

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def load_config():
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(f"Config not found: {CONFIG_FILE}")

    with open(CONFIG_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def load_existing_news():
    if not OUTPUT_FILE.exists():
        return []

    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError):
        logging.warning("Existing news file could not be read.")
        return []


def build_google_news_url(keyword):
    query = quote_plus(f'"{keyword}" when:7d')

    return (
        "https://news.google.com/rss/search?"
        f"q={query}&hl=id&gl=ID&ceid=ID:id"
    )


def get_article_date(entry):
    published = entry.get("published_parsed")

    if not published:
        published = entry.get("updated_parsed")

    if not published:
        return None

    return datetime.fromtimestamp(
        time.mktime(published),
        tz=timezone.utc
    )


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", value).strip()


def make_article_id(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def collect_news(config):
    existing = load_existing_news()
    known_ids = {item["id"] for item in existing}

    industries = config.get("industries", [])
    topics = config.get("topics", [])

    keywords = industries + topics
    collected = []

    cutoff = datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)

    logging.info("Starting VALNUSA News Collector")
    logging.info("Keywords to monitor: %s", len(keywords))

    for keyword in keywords:
        url = build_google_news_url(keyword)

        try:
            logging.info("Collecting: %s", keyword)
            feed = feedparser.parse(url)

            if getattr(feed, "bozo", False):
                logging.warning("Feed warning: %s", keyword)

            for entry in feed.entries:
                title = clean_text(entry.get("title", ""))
                link = entry.get("link", "").strip()
                summary = clean_text(entry.get("summary", ""))

                if not title or not link:
                    continue

                article_date = get_article_date(entry)

                # Reject articles without a verifiable publication date
                if article_date is None or article_date < cutoff:
                    continue

                article_id = make_article_id(link)

                if article_id in known_ids:
                    continue

                article = {
                    "id": article_id,
                    "title": title,
                    "link": link,
                    "summary": summary,
                    "published_at": article_date.isoformat(),
                    "matched_keyword": keyword,
                    "source": entry.get("source", {}).get("title", "Unknown"),
                    "status": "collected"
                }

                collected.append(article)
                known_ids.add(article_id)

            time.sleep(REQUEST_DELAY)

        except Exception as error:
            logging.error(
                "Failed to collect %s: %s",
                keyword,
                error
            )

    # Sort newest first
    collected.sort(
        key=lambda item: item["published_at"],
        reverse=True
    )

    new_articles = collected[:MAX_ARTICLES]

    # Keep previous records and append new ones
    all_news = new_articles + existing

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            all_news,
            file,
            ensure_ascii=False,
            indent=2
        )

    logging.info("Collection completed")
    logging.info("New articles: %s", len(new_articles))
    logging.info("Total stored articles: %s", len(all_news))

    return new_articles


def main():
    config = load_config()
    articles = collect_news(config)

    print("\n=== VALNUSA NEWS COLLECTOR ===")
    print(f"New articles collected: {len(articles)}")

    for index, article in enumerate(articles, start=1):
        print(f"\n{index}. {article['title']}")
        print(f"Date: {article['published_at']}")
        print(f"Keyword: {article['matched_keyword']}")
        print(f"Link: {article['link']}")


if __name__ == "__main__":
    main()

