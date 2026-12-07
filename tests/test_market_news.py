"""Verify attribution and coverage selection from bounded RSS results."""
from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import patch

import market_news
from news_sources import CollectionError


class MarketNewsTests(TestCase):
    def test_attribution_stays_with_the_index_that_the_report_explains(self):
        now = datetime(2026, 12, 7, 21, tzinfo=timezone.utc)
        titles = [
            'S&P 500 falls 1.2% after jobs report',
            'Dow falls, Nasdaq Composite rallies as chip shares climb',
            'Nasdaq 100 rises as earnings beat forecasts',
            'U.S. stocks finish lower amid rate fears',
            'Local baseball team wins',
        ]
        records = [
            dict(title=title, text=title, content_extent='headline', source='Example News',
                 published_at=now.isoformat(), url=f'https://example.com/article/{index}')
            for index, title in enumerate(titles)
        ]
        with patch.object(market_news, 'collect', return_value={
            'articles': records, 'feed_errors': [{'feed': 'U.S. index moves'}],
        }) as collect:
            result = market_news.latest_market_news(now)

        collect.assert_called_once_with({'feeds': market_news.FEEDS}, now)
        story, = result['groups']['spx']
        self.assertEqual(story['title'], titles[0])
        self.assertEqual(story['url'], records[0]['url'])
        self.assertEqual(story['source'], 'Example News')
        self.assertEqual(story['published_at'], now.isoformat())
        self.assertEqual([item['title'] for item in result['groups']['ixic']], [titles[1]])
        self.assertEqual(result['groups']['dji'], [])
        self.assertEqual([item['title'] for item in result['context']], [titles[3]])
        self.assertEqual(result['failed_feeds'], ['U.S. index moves'])
        self.assertFalse(result['unavailable'])

    def test_all_feed_failures_are_visible(self):
        failure = CollectionError([{'feed': 'Market wrap', 'message': 'timed out'}])
        with patch.object(market_news, 'collect', side_effect=failure):
            result = market_news.latest_market_news(datetime.now(timezone.utc))
        self.assertTrue(result['unavailable'])
        self.assertEqual(result['failed_feeds'], ['Market wrap'])
        self.assertFalse(any(result['groups'].values()))
