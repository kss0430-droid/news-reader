"""RSS를 모아 public/news.json 을 만든다. 표준 라이브러리만 사용."""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "public" / "news.json"
KST = timezone(timedelta(hours=9))
PER_CATEGORY = 7


def clean(text):
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def summarize(text, limit=180):
    """문장 단위로 limit 글자 안에서 자른다. 기자 서명은 제거."""
    text = re.sub(r"^[\(\[][^\)\]]{0,30}[\)\]]\s*[^=]{0,30}기자\s*=\s*", "", clean(text))
    out = ""
    for sentence in re.split(r"(?<=[.!?。])\s+", text):
        if out and len(out) + len(sentence) > limit:
            break
        out = f"{out} {sentence}".strip()
    return out if len(out) <= limit else out[:limit].rstrip() + "…"


def parse_date(value):
    if not value:
        return None
    try:
        date = parsedate_to_datetime(value.strip())
    except ValueError:
        try:
            date = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    return date if date.tzinfo else date.replace(tzinfo=KST)


def parse_feed(data, feed):
    items = []
    for node in ET.fromstring(data).iter("item"):
        title = clean(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        source = feed["source"]
        if feed.get("title_only"):
            # 구글뉴스 제목은 "제목 - 언론사" 형식
            title, sep, publisher = title.rpartition(" - ") if " - " in title else (title, "", "")
            source = publisher or source
        if not title or title.startswith("- ") or not link.startswith(("http://", "https://")):
            continue
        summary = "" if feed.get("title_only") else summarize(node.findtext("description"))
        date = parse_date(node.findtext("pubDate")
                          or node.findtext("{http://purl.org/dc/elements/1.1/}date"))
        items.append({"title": title, "summary": summary, "link": link, "source": source,
                      "lang": feed.get("lang", "ko-KR"),
                      "published": date.isoformat() if date else None})
    return items


def fetch(url, waits=(5, 15)):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (news-reader)"})
    for wait in (*waits, None):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code != 429 or wait is None:  # 요청 과다일 때만 다시 시도
                raise
            time.sleep(wait)


def translate(text):
    """영어를 한국어로 번역.

    TRANSLATE_URL(내 Apps Script 웹 앱, translate.gs)이 있으면 그것을 쓰고,
    없으면 키가 필요 없는 구글 번역 주소(비공식)를 쓴다.
    """
    url = os.environ.get("TRANSLATE_URL", "").strip()
    if url:
        request = urllib.request.Request(url, data=json.dumps({"text": text}).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read())["text"]
        print("Apps Script 번역 사용")
        return result.strip()
    query = urllib.parse.urlencode({"client": "gtx", "sl": "en", "tl": "ko", "dt": "t", "q": text})
    data = json.loads(fetch("https://translate.googleapis.com/translate_a/single?" + query, waits=()))
    return "".join(part[0] for part in data[0]).strip()


def to_korean(items, translator):
    """제목을 한 번의 요청으로 묶어 번역한다. 실패하면 영어 원문을 그대로 둔다."""
    if not items:
        return None
    for attempt in (1, 2):
        try:
            titles = translator("\n".join(i["title"] for i in items)).split("\n")
            if len(titles) != len(items):
                raise ValueError("번역 결과의 줄 수가 다름")
            break
        except Exception as error:
            if attempt == 2:
                return f"번역: {error}"
            time.sleep(10)
    for item, title in zip(items, titles):
        if title.strip():
            item.update(title=title.strip(), original=item["title"], lang="ko-KR")


def build(fetcher=fetch, now=None, translator=translate):
    now = now or datetime.now(KST)
    categories, seen, errors = {}, set(), []
    excluded = {n.lower() for n in json.loads((ROOT / "exclude.json").read_text(encoding="utf-8"))}
    for feed in json.loads((ROOT / "feeds.json").read_text(encoding="utf-8")):
        try:
            items = parse_feed(fetcher(feed["url"]), feed)
        except Exception as error:  # 한 곳이 실패해도 나머지는 계속
            errors.append(f'{feed["source"]} {feed["category"]}: {error}')
            continue
        if "/rss/search" in feed["url"]:  # 검색 피드는 관련도순이라 최신순으로 정렬
            items.sort(key=lambda i: datetime.fromisoformat(i["published"]).timestamp()
                       if i["published"] else 0, reverse=True)
        bucket = categories.setdefault(feed["category"], [])
        added = 0
        for item in items:
            key = re.sub(r"\W", "", item["title"])
            max_age = timedelta(hours=feed.get("max_age_hours", 36))
            recent = not item["published"] or now - datetime.fromisoformat(item["published"]) <= max_age
            if item["source"].lower() not in excluded and key not in seen and recent and added < feed.get("limit", PER_CATEGORY):
                seen.add(key)
                bucket.append(item)
                added += 1
    english = [i for items in categories.values() for i in items if i["lang"].startswith("en")]
    error = to_korean(english, translator)
    if error:
        errors.append(error)
    return {"updated": now.isoformat(), "errors": errors,
            "categories": [{"name": n, "items": i} for n, i in categories.items() if i]}


def main():
    result = build()
    for error in result["errors"]:
        print("수집 실패 -", error, file=sys.stderr)
    if not result["categories"]:
        print("가져온 뉴스가 없어 기존 파일을 그대로 둡니다.", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("저장:", OUT, sum(len(c["items"]) for c in result["categories"]), "건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
