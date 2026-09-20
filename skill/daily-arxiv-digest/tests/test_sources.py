import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / "scripts" / "arxiv_digest.py"
SPEC = importlib.util.spec_from_file_location("arxiv_digest_sources", SCRIPT)
digest = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = digest
SPEC.loader.exec_module(digest)


RSS_ITEM = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"
 xmlns:arxiv="http://arxiv.org/schemas/atom"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <lastBuildDate>Mon, 14 Sep 2026 05:00:00 +0000</lastBuildDate>
    <skipDays><day>Saturday</day><day>Sunday</day></skipDays>
    <item>
      <title>Industrial Recommendation from Daily Feeds</title>
      <link>https://arxiv.org/abs/2609.12345</link>
      <description>arXiv:2609.12345v1 Announce Type: new
Abstract: We study a production recommender system.</description>
      <guid isPermaLink="false">oai:arXiv.org:2609.12345v1</guid>
      <category>cs.IR</category>
      <pubDate>Mon, 14 Sep 2026 05:00:00 +0000</pubDate>
      <arxiv:announce_type>new</arxiv:announce_type>
      <dc:creator>Alice Zhang, Bo Li</dc:creator>
    </item>
  </channel>
</rss>
"""

EMPTY_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
 xmlns:arxiv="http://arxiv.org/schemas/atom"></feed>
"""


class RssParsingTests(unittest.TestCase):
    def test_daily_window_uses_rss_metadata(self):
        calls = []

        def request(url, **kwargs):
            calls.append(url)
            return RSS_ITEM, url, "application/rss+xml"

        start = datetime(2026, 9, 13, 18, tzinfo=timezone.utc)
        end = datetime(2026, 9, 14, 6, tzinfo=timezone.utc)
        with patch.object(digest, "request_bytes", side_effect=request):
            papers, sources = digest.fetch_window(
                start, end, page_size=100, max_pages=2, primary_only=False
            )
        self.assertEqual([digest.RSS_URL], calls)
        self.assertEqual([digest.RSS_URL], sources)
        self.assertEqual("2609.12345v1", papers[0]["versioned_id"])
        self.assertEqual("We study a production recommender system.", papers[0]["abstract"])
        self.assertEqual(["Alice Zhang", "Bo Li"], papers[0]["authors"])

    def test_long_window_requires_api_when_batch_continuity_is_unknown(self):
        calls = []

        def request(url, **kwargs):
            calls.append(url)
            return EMPTY_ATOM, url, "application/atom+xml"

        start = datetime(2026, 9, 10, 0, tzinfo=timezone.utc)
        end = datetime(2026, 9, 14, 6, tzinfo=timezone.utc)
        with patch.object(digest, "request_bytes", side_effect=request):
            papers, _ = digest.fetch_window(
                start, end, page_size=100, max_pages=2, primary_only=False
            )
        self.assertEqual([], papers)
        self.assertIn(digest.RSS_URL, calls)
        self.assertIn(digest.API_ENDPOINTS[0], calls)

    def test_empty_weekday_feed_falls_back_to_api(self):
        empty_rss = RSS_ITEM.replace(RSS_ITEM[RSS_ITEM.index(b"    <item>"):RSS_ITEM.index(b"    </item>") + 12], b"")
        calls = []

        def request(url, **kwargs):
            calls.append(url)
            if url == digest.RSS_URL:
                return empty_rss, url, "application/rss+xml"
            return EMPTY_ATOM, url, "application/atom+xml"

        start = datetime(2026, 9, 13, 18, tzinfo=timezone.utc)
        end = datetime(2026, 9, 14, 6, tzinfo=timezone.utc)
        with patch.object(digest, "request_bytes", side_effect=request):
            papers, _ = digest.fetch_window(
                start, end, page_size=100, max_pages=2, primary_only=False
            )
        self.assertEqual([], papers)
        self.assertEqual([digest.RSS_URL, digest.API_ENDPOINTS[0]], calls)


if __name__ == "__main__":
    unittest.main()
