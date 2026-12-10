import json
import re
import requests
import urllib3
import feedparser
from openai import OpenAI

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama", timeout=10.0)
LOCAL_MODEL = "qwen2.5:1.5b"

RSS_FEEDS = [
    "https://rssexport.rbc.ru/rbcnews/news/30/full.rss",
    "https://www.kommersant.ru/RSS/section-finance.xml"
]

KEYWORDS = [
    "сбер", "газпром", "лукойл", "яндекс", "роснефть", "новатэк", "норникель", "магнит", 
    "рынок", "цб", "ставка", "мосбирж", "дивиденд", "инфляц", "санкци", "прибыль"
]

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

def parse_json_safely(raw_text: str) -> dict:
    try:
        match = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        return json.loads(raw_text)
    except Exception:
        return {}

def fetch_all_market_news(limit=4):
    collected = []
    for url in RSS_FEEDS:
        try:
            resp = requests.get(url, headers=BROWSER_HEADERS, timeout=5, verify=False)
            if resp.status_code == 200:
                feed = feedparser.parse(resp.content)
                for entry in feed.entries:
                    text_to_check = (entry.title + " " + entry.get("summary", "")).lower()
                    if any(kw in text_to_check for kw in KEYWORDS):
                        collected.append(entry.title)
                    if len(collected) >= limit:
                        break
        except Exception:
            pass
    return collected

BATCH_NEWS_PROMPT = """
Оцени сантимент новостей по тикерам в JSON:
{
  "<ТИКЕР>": {
    "sentiment": "BULLISH" | "BEARISH" | "NEUTRAL",
    "score": <-1.0 до 1.0>,
    "summary": "<кратко>"
  }
}
"""

def analyze_news_batch(tickers: list, news_titles: list) -> dict:
    if not tickers:
        return {}

    news_text = "\n".join([f"- {t}" for t in news_titles]) if news_titles else "Существенных новостей нет."
    try:
        response = client.chat.completions.create(
            model=LOCAL_MODEL,
            messages=[
                {"role": "system", "content": BATCH_NEWS_PROMPT},
                {"role": "user", "content": f"Тикеры: {', '.join(tickers)}\nНовости:\n{news_text}"}
            ],
            response_format={"type": "json_object"},
            temperature=0.1
        )
        content = response.choices[0].message.content or ""
        parsed = parse_json_safely(content)
        if parsed:
            return parsed
    except Exception as e:
        print(f"  [!] Ошибка новостного Qwen: {e}")
    return {}
