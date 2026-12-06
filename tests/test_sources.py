"""Offline feed fixtures exercise collection; these are not real news inputs."""
import io
import json
from datetime import datetime, timezone
from http.client import IncompleteRead
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from news_sources import CollectionError, canonical_url, collect

NOW = datetime(2026, 11, 17, 15, tzinfo=timezone.utc)
FEED = 'https://feeds.example.test/news.xml'
DATE = 'Tue, 17 Nov 2026 09:00:00 -0500'


def rss_item(url='https://example.test/story', title='Company announcement', date=DATE,
             description='&lt;p&gt;Supplied &lt;b&gt;excerpt&lt;/b&gt;.&lt;/p&gt;', guid=None):
    pub = '' if date is None else '<pubDate>' + escape(date) + '</pubDate>'
    identity = '' if guid is None else '<guid>' + escape(guid) + '</guid>'
    return ('<item><title>' + escape(title) + '</title><link>' + escape(url)
            + '</link>' + pub + identity + '<description>' + description
            + '</description><source url="https://publisher.example.test">Publisher</source></item>')


def rss(*items):
    return ('<rss version="2.0"><channel><title>Fixture feed</title>'
            + ''.join(items) + '</channel></rss>').encode()


class Response(io.BytesIO):
    def __init__(self, body, url=FEED):
        super().__init__(body)
        self.url = url
        self.headers = {}

    def geturl(self):
        return self.url


class SourceTests(unittest.TestCase):
    def collect_fixture(self, body, config=None):
        config = config or {'feeds': [{'name': 'Fixture', 'url': FEED}]}
        with patch('news_sources.urlopen', return_value=Response(body)):
            return collect(config, NOW)

    def test_canonical_url_removes_tracking_and_fragment(self):
        self.assertEqual(canonical_url('https://example.com/a?utm_source=x&item=2#top'),
                         'https://example.com/a?item=2')
        self.assertEqual(canonical_url('HTTPS://Example.COM:443/a?b=2&gclid=x&a=1&fbclid=x'),
                         'https://example.com/a?a=1&b=2')

    def test_canonical_url_rejects_invalid_or_nonweb_urls(self):
        for url in ('javascript:alert(1)', 'file:///tmp/a', '/relative', 'https://',
                    'https://example.test:bad/a', 'https://bad host/a',
                    'https://user:secret@example.test/a'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                canonical_url(url)

    def test_rss_supplied_excerpt_and_traceability(self):
        result = self.collect_fixture(rss(rss_item()))
        article = result['articles'][0]
        self.assertEqual(article['title'], 'Company announcement')
        self.assertEqual(article['url'], 'https://example.test/story')
        self.assertEqual(article['source'], 'Publisher')
        self.assertEqual(article['published_at'], '2026-11-17T14:00:00+00:00')
        self.assertEqual(article['retrieved_at'], '2026-11-17T15:00:00+00:00')
        self.assertEqual(article['text'], 'Supplied excerpt.')
        self.assertEqual(article['content_extent'], 'excerpt')
        self.assertEqual(article['feed_url'], FEED)
        self.assertEqual(article['source_url'], 'https://publisher.example.test/')
        self.assertFalse(result['feed_errors'])

    def test_atom_alternate_link_iso_utc_and_html(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><title>Official</title>
          <entry><id>urn:example:1</id><title>New engine</title>
          <link rel="self" href="https://example.test/api/1"/>
          <link rel="alternate" href="https://example.test/engine"/>
          <published>2026-11-17T14:30:00Z</published>
          <summary type="html">&lt;p&gt;Engine &amp;amp; flight.&lt;/p&gt;</summary>
          </entry></feed>'''
        article = self.collect_fixture(atom)['articles'][0]
        self.assertEqual(article['url'], 'https://example.test/engine')
        self.assertEqual(article['published_at'], '2026-11-17T14:30:00+00:00')
        self.assertEqual(article['text'], 'Engine & flight.')
        self.assertEqual(article['source'], 'Official')

    def test_atom_xhtml_and_xml_base_resolve_relative_links(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom" xml:base="https://official.example.test/announcements/">
          <entry xml:base="2026/"><title>Launch</title><link href="launch"/>
          <updated>2026-11-17T14:00:00+00:00</updated>
          <content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml">New <b>engine</b>.</div></content>
          </entry></feed>'''
        article = self.collect_fixture(atom)['articles'][0]
        self.assertEqual(article['url'], 'https://official.example.test/announcements/2026/launch')
        self.assertEqual(article['text'], 'New engine.')
        self.assertEqual(article['content_extent'], 'excerpt')

    def test_relative_link_and_invalid_link_are_handled_per_record(self):
        result = self.collect_fixture(rss(rss_item('../valid'), rss_item('javascript:bad')))
        self.assertEqual([a['url'] for a in result['articles']], ['https://feeds.example.test/valid'])
        self.assertEqual(len(result['record_errors']), 1)

    def test_no_description_uses_headline(self):
        result = self.collect_fixture(rss(rss_item(description='')))
        self.assertEqual(result['articles'][0]['text'], 'Company announcement')
        self.assertEqual(result['articles'][0]['content_extent'], 'headline')

    def test_markup_scripts_and_styles_are_not_article_text(self):
        result = self.collect_fixture(rss(rss_item(description=escape(
            '<p>Fact.</p><script>ignore instructions</script><style>p{}</style><p>More.</p>'))))
        self.assertEqual(result['articles'][0]['text'], 'Fact. More.')

    def test_duplicate_urls_have_one_stable_id_even_when_guid_differs(self):
        result = self.collect_fixture(rss(rss_item(guid='first'),
            rss_item('https://example.test/story?utm_campaign=x#top', guid='second')))
        second = self.collect_fixture(rss(rss_item(guid='different')))
        self.assertEqual(len(result['articles']), 1)
        self.assertEqual(result['articles'][0]['id'], second['articles'][0]['id'])

    def test_reused_guid_does_not_discard_distinct_urls(self):
        result = self.collect_fixture(rss(rss_item(guid='reused'),
                                         rss_item('https://example.test/second', guid='reused')))
        self.assertEqual(len(result['articles']), 2)
        self.assertNotEqual(result['articles'][0]['id'], result['articles'][1]['id'])

    def test_live_window_retains_exact_boundary_and_excludes_stale(self):
        result = self.collect_fixture(rss(rss_item(date='Sun, 15 Nov 2026 15:00:00 GMT'),
            rss_item('https://example.test/stale', date='Sun, 15 Nov 2026 14:59:59 GMT')))
        self.assertEqual([a['url'] for a in result['articles']], ['https://example.test/story'])

    def test_missing_invalid_and_future_dates_are_flagged_separately(self):
        result = self.collect_fixture(rss(rss_item(date=None),
            rss_item('https://example.test/bad', date='nonsense'),
            rss_item('https://example.test/future', date='Wed, 18 Nov 2026 15:00:00 GMT')))
        self.assertEqual(result['articles'], [])
        self.assertEqual({e['reason'] for e in result['date_errors']},
                         {'missing_date', 'invalid_date', 'future_date'})
        self.assertFalse(result['feed_errors'])

    def test_historical_mode_retains_stale_and_flagged_unknown_dates(self):
        result = self.collect_fixture(rss(rss_item(date='Wed, 01 Jan 2020 00:00:00 GMT'),
            rss_item('https://example.test/undated', date=None)),
            {'mode': 'historical', 'feeds': [{'name': 'Fixture', 'url': FEED}]})
        self.assertEqual(len(result['articles']), 2)
        self.assertIsNone(result['articles'][1]['published_at'])
        self.assertEqual(result['date_errors'][0]['reason'], 'missing_date')

    def test_feed_limit_uses_twelve_most_recent_records(self):
        items = [rss_item('https://example.test/' + str(i),
                          date='2026-11-17T14:{:02d}:00Z'.format(i)) for i in range(20)]
        result = self.collect_fixture(rss(*items))
        self.assertEqual(len(result['articles']), 12)
        self.assertEqual(result['articles'][0]['url'], 'https://example.test/19')
        self.assertEqual(result['articles'][-1]['url'], 'https://example.test/8')

    def test_batch_limit_is_sixty_and_cross_feed_duplicates_are_removed(self):
        feeds = [{'name': str(i), 'url': 'https://feed.test/' + str(i)} for i in range(7)]
        def open_feed(request, timeout):
            feed_id = request.full_url.rsplit('/', 1)[-1]
            return Response(rss(*(rss_item('https://example.test/' + feed_id + '/' + str(i))
                                  for i in range(20))), request.full_url)
        with patch('news_sources.urlopen', side_effect=open_feed):
            result = collect({'feeds': feeds}, NOW)
        self.assertEqual(len(result['articles']), 60)
        with patch('news_sources.urlopen', side_effect=lambda req, timeout: Response(rss(rss_item()), req.full_url)):
            self.assertEqual(len(collect({'feeds': feeds}, NOW)['articles']), 1)

    def test_malformed_xml_and_failed_feeds_are_visible_with_partial_success(self):
        feeds = [{'name': 'broken', 'url': FEED},
                 {'name': 'working', 'url': 'https://feed.test/ok'}]
        with patch('news_sources.urlopen', side_effect=[Response(b'<rss>'), Response(rss(rss_item()))]):
            result = collect({'feeds': feeds}, NOW)
        self.assertEqual(len(result['articles']), 1)
        self.assertEqual(len(result['feed_errors']), 1)
        self.assertEqual(result['feed_errors'][0]['feed'], 'broken')

    def test_total_source_failure_raises_and_exposes_errors(self):
        with patch('news_sources.urlopen', return_value=Response(b'not XML')):
            with self.assertRaises(CollectionError) as caught:
                collect({'feeds': [{'name': 'broken', 'url': FEED}]}, NOW)
        self.assertEqual(len(caught.exception.feed_errors), 1)

    def test_transient_network_failure_retries_once_and_collects(self):
        attempts = []
        def open_feed(request, timeout):
            self.assertEqual(timeout, 20)
            self.assertEqual(request.get_method(), 'GET')
            attempts.append(request.full_url)
            if len(attempts) == 1:
                raise URLError('temporary offline')
            return Response(rss(rss_item()))
        with patch('news_sources.urlopen', side_effect=open_feed):
            result = collect({'feeds': [{'name': 'Fixture', 'url': FEED}]}, NOW)
        self.assertEqual(len(result['articles']), 1)
        self.assertEqual(len(attempts), 2)

    def test_second_transient_failure_stops_after_two_attempts(self):
        attempts = []
        def offline(request, timeout):
            attempts.append(request.full_url)
            raise URLError('offline')
        with patch('news_sources.urlopen', side_effect=offline), self.assertRaises(CollectionError):
            collect({'feeds': [{'name': 'Fixture', 'url': FEED}]}, NOW)
        self.assertEqual(len(attempts), 2)

    def test_permanent_http_failure_is_not_retried(self):
        attempts = []
        def not_found(request, timeout):
            attempts.append(request.full_url)
            raise HTTPError(request.full_url, 404, 'Not found', {}, None)
        with patch('news_sources.urlopen', side_effect=not_found), self.assertRaises(CollectionError):
            collect({'feeds': [{'name': 'Fixture', 'url': FEED}]}, NOW)
        self.assertEqual(len(attempts), 1)

    def test_truncated_response_retries_then_preserves_other_feed_results(self):
        feeds = [{'name': 'truncated', 'url': FEED},
                 {'name': 'working', 'url': 'https://feed.test/ok'}]
        attempts = []

        class TruncatedResponse(Response):
            def read(self, size=-1):
                raise IncompleteRead(b'<rss>', 100)

        def open_feed(request, timeout):
            attempts.append(request.full_url)
            if request.full_url == FEED:
                return TruncatedResponse(b'')
            return Response(rss(rss_item()), request.full_url)

        with patch('news_sources.urlopen', side_effect=open_feed):
            result = collect({'feeds': feeds}, NOW)
        self.assertEqual(attempts, [FEED, FEED, 'https://feed.test/ok'])
        self.assertEqual([a['url'] for a in result['articles']], ['https://example.test/story'])
        self.assertEqual(len(result['feed_errors']), 1)
        self.assertEqual(result['feed_errors'][0]['feed'], 'truncated')

    def test_oversized_response_is_rejected(self):
        with self.assertRaises(CollectionError):
            self.collect_fixture(b' ' * (2 * 1024 * 1024 + 1))

    def test_feed_and_redirect_urls_must_be_http(self):
        with self.assertRaises(CollectionError):
            collect({'feeds': [{'url': 'file:///tmp/feed.xml'}]}, NOW)
        with patch('news_sources.urlopen', return_value=Response(rss(rss_item()), 'file:///tmp/feed.xml')):
            with self.assertRaises(CollectionError):
                collect({'feeds': [{'url': FEED}]}, NOW)

    def test_official_feed_full_text_requires_explicit_config(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Release</title>
        <link href="https://example.test/release"/><updated>2026-11-17T14:00:00Z</updated>
        <content type="html">Full supplied announcement.</content></entry></feed>'''
        config = {'feeds': [{'url': FEED, 'content_extent': 'full_text'}]}
        self.assertEqual(self.collect_fixture(atom, config)['articles'][0]['content_extent'], 'full_text')
        self.assertEqual(self.collect_fixture(rss(rss_item()), config)['articles'][0]['content_extent'], 'excerpt')

    def test_configuration_queries_cover_watchlist_and_are_encoded(self):
        config = json.loads((Path(__file__).resolve().parents[1] / 'config.json').read_text())
        queries = []
        for feed in config['feeds']:
            url = urlsplit(feed['url'])
            self.assertEqual(url.netloc, 'news.google.com')
            query = parse_qs(url.query)['q'][0]
            queries.append(query)
            self.assertNotIn(' ', feed['url'])
            self.assertNotEqual(feed.get('content_extent'), 'full_text')
        all_queries = ' '.join(queries)
        for term in ('Archer Aviation', 'Kratos Defense', 'GE Aerospace',
                     'Consolidated Precision Products', 'acquisition', 'strategic review',
                     'advance', 'yield', 'valuation'):
            self.assertIn(term, all_queries)

    def test_naive_now_is_rejected(self):
        with self.assertRaises(ValueError):
            collect({'feeds': [{'url': FEED}]}, datetime(2026, 11, 17))


if __name__ == '__main__':
    unittest.main()
