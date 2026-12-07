"""Collect attributed U.S. stock-market coverage for the dashboard."""
import re
from urllib.parse import urlencode

from news_sources import CollectionError, collect


INDEX_NAMES = {
    'spx': r'S\s*&\s*P\s+500',
    'ixic': r'Nasdaq(?:\s+Composite)?(?!\s*[- ]\s*100\b|\s+futures\b)',
    'dji': r'Dow(?:\s+Jones(?:\s+Industrial\s+Average)?)?(?!\s+futures\b)',
    'rut': r'Russell\s+2000',
}
MOVE = (r'(?:rise[sn]?|rose|rally|rallied|rallies|gain(?:s|ed)?|jump(?:s|ed)?|'
        r'climb(?:s|ed)?|fall[sn]?|fell|drop(?:s|ped)?|slip(?:s|ped)?|'
        r'sink[sn]?|sank|slide[sn]?|slid|declin(?:e[sd]?|ing)|'
        r'lose[sn]?|lost|tumble[sd]?|surge[sd]?|rebound(?:s|ed)?|'
        r'(?:end|close)(?:s|ed)?\s+(?:higher|lower))')
DRIVER = r'(?:after|as|because(?:\s+of)?|amid|on\s+(?:news|fears|hopes|signs|strong|weak|rising|falling))'
INDEX_DRIVER = {
    key: re.compile(rf'\b{name}\b\s+(?:{MOVE})\b(?:[^,.;!?]|(?<=\d)\.(?=\d)){{0,90}}?\b{DRIVER}\s+\w', re.I)
    for key, name in INDEX_NAMES.items()
}
MARKET = re.compile(
    r'\b(?:wall street|u\.?s\.? stocks|stock market|stocks|equities|'
    + '|'.join(INDEX_NAMES.values()) + r')\b', re.I)


def _feed(name, query):
    args = urlencode({'q': query + ' when:2d', 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
    return {'name': name, 'url': 'https://news.google.com/rss/search?' + args,
            'content_extent': 'excerpt'}


FEEDS = (
    _feed('U.S. market wrap', '("stock market today" OR "Wall Street" OR "U.S. stocks") (rally OR fall OR higher OR lower)'),
    _feed('U.S. index moves', '("S&P 500" OR "Nasdaq Composite" OR "Dow Jones" OR "Russell 2000") (rises OR falls OR climbs OR drops)'),
)


def latest_market_news(now):
    try:
        result = collect({'feeds': FEEDS}, now)
    except CollectionError as error:
        return {'groups': {key: [] for key in INDEX_NAMES}, 'context': [],
                'failed_feeds': [entry['feed'] for entry in error.feed_errors], 'unavailable': True}

    groups = {key: [] for key in INDEX_NAMES}
    context = []
    for article in result['articles']:
        title, text = article['title'], article['text']
        if not MARKET.search(title) and not MARKET.search(text):
            continue
        excerpt = text if article['content_extent'] != 'headline' and text != title else ''
        entry = dict(title=title, excerpt=excerpt, source=article['source'],
                     published_at=article['published_at'], url=article['url'])
        matches = [key for key, pattern in INDEX_DRIVER.items()
                   if pattern.search(title) or pattern.search(excerpt)]
        if matches:
            for key in matches:
                if len(groups[key]) < 4:
                    groups[key].append(entry)
        elif len(context) < 6:
            context.append(entry)
    return {'groups': groups, 'context': context, 'unavailable': False,
            'failed_feeds': [entry['feed'] for entry in result['feed_errors']]}
