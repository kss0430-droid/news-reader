import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import build

RSS = """<rss><channel>
<item><title>첫 번째 소식 - 가나일보</title><link>https://example.com/1</link>
<description>&lt;p&gt;(서울=연합뉴스) 홍길동 기자 = 첫 문장입니다. 둘째 문장입니다.&lt;/p&gt;</description>
<pubDate>Wed, 30 Dec 2026 08:00:00 +0900</pubDate></item>
<item><title>오래된 소식</title><link>https://example.com/2</link>
<pubDate>Mon, 01 Dec 2026 08:00:00 +0900</pubDate></item>
<item><title>위험한 링크</title><link>javascript:alert(1)</link></item>
</channel></rss>""".encode()


class BuildTest(unittest.TestCase):
    def test_parse(self):
        items = build.parse_feed(RSS, {"source": "연합뉴스"})
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["summary"], "첫 문장입니다. 둘째 문장입니다.")

    def test_title_only(self):
        item = build.parse_feed(RSS, {"source": "구글뉴스", "title_only": True})[0]
        self.assertEqual((item["title"], item["source"], item["summary"]), ("첫 번째 소식", "가나일보", ""))

    def test_filters_and_survives_failure(self):
        def fetcher(url):
            if "BUSINESS" in url:
                raise OSError("down")
            return RSS
        result = build.build(fetcher, datetime(2026, 12, 30, 12, tzinfo=build.KST))
        titles = [i["title"] for c in result["categories"] for i in c["items"]]
        self.assertNotIn("오래된 소식", titles)
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(len(result["errors"]), 1)

    def test_excluded_publishers(self):
        rss = RSS.replace("가나일보".encode(), "조선일보".encode())
        result = build.build(lambda url: rss, datetime(2026, 12, 30, 12, tzinfo=build.KST))
        sources = {i["source"] for c in result["categories"] for i in c["items"]}
        self.assertNotIn("조선일보", sources)

    def test_translates_english_in_one_request(self):
        items = [{"title": t, "lang": "en-US"} for t in ("Hello", "Bye")]
        calls = []
        build.to_korean(items, lambda text: calls.append(text) or "안녕\n잘 가")
        self.assertEqual(len(calls), 1)
        self.assertEqual([(i["title"], i["original"]) for i in items], [("안녕", "Hello"), ("잘 가", "Bye")])

    def test_keeps_english_when_translation_fails(self):
        build.time.sleep = lambda seconds: None

        def broken(text):
            raise OSError("down")
        items = [{"title": "Hello", "lang": "en-US"}]
        self.assertIn("down", build.to_korean(items, broken))
        self.assertEqual((items[0]["title"], items[0]["lang"]), ("Hello", "en-US"))

    def test_offline_translation_only_touches_english(self):
        import translate_offline
        news = {"categories": [{"items": [{"title": "Hello", "lang": "en-US"}, {"title": "안녕", "lang": "ko-KR"}]}]}
        items = translate_offline.pending(news)
        self.assertEqual(len(items), 1)
        translate_offline.apply(items, lambda text: "여보세요")
        self.assertEqual((items[0]["title"], items[0]["original"], items[0]["lang"]), ("여보세요", "Hello", "ko-KR"))


if __name__ == "__main__":
    unittest.main()
