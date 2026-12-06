"""Collect bounded, traceable public RSS/Atom records without visiting articles.

``collect`` returns JSON-serializable articles, feed_errors, date_errors and
record_errors. A parsed empty feed is a success; failure of every configured
source raises CollectionError. Live records must have a date in the last 48
hours. ``mode: historical`` permits older/undated records for explicit replays.
The caller owns persistence of the returned input batch.
"""
import hashlib
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import IncompleteRead
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

MAX_BYTES = 2 * 1024 * 1024
XML_BASE = '{http://www.w3.org/XML/1998/namespace}base'
TRACKING_KEYS = {'fbclid', 'gclid', 'dclid', 'msclkid', 'mc_cid', 'mc_eid'}


class CollectionError(RuntimeError):
    """No source could be read; details remain available to the run logger."""

    def __init__(self, feed_errors):
        self.feed_errors = feed_errors
        super().__init__('All configured news sources failed: ' + '; '.join(
            error['feed'] + ': ' + error['message'] for error in feed_errors))


def canonical_url(url: str) -> str:
    """Validate a web URL and remove fragments/tracking without dropping data."""
    if not isinstance(url, str) or re.search(r'\s|[\x00-\x1f\x7f]', url):
        raise ValueError('URL contains whitespace or control characters')
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError as exc:
        raise ValueError('Invalid URL') from exc
    scheme = parts.scheme.lower()
    if scheme not in ('http', 'https') or not host or parts.username is not None:
        raise ValueError('Only absolute HTTP(S) URLs without credentials are allowed')
    if any(char in host for char in ('\\', '%', '/', '?', '#')):
        raise ValueError('Invalid URL host')
    host = host.lower()
    if ':' in host:
        host = '[' + host + ']'
    netloc = host
    if port is not None and (scheme, port) not in (('http', 80), ('https', 443)):
        netloc += ':' + str(port)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if not key.lower().startswith('utm_') and key.lower() not in TRACKING_KEYS]
    return urlunsplit((scheme, netloc, parts.path or '/', urlencode(sorted(query)), ''))


class _FeedText(HTMLParser):
    """Read supplied markup as inert text, dropping script/style contents."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        elif tag in ('p', 'div', 'br', 'li', 'tr', 'h1', 'h2', 'h3') and not self.hidden:
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
        elif tag in ('p', 'div', 'li', 'tr', 'h1', 'h2', 'h3') and not self.hidden:
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _plain(markup):
    parser = _FeedText()
    parser.feed(markup)
    parser.close()
    return ' '.join(''.join(parser.parts).split())


def _tag(element):
    return element.tag.rsplit('}', 1)[-1]


def _child(element, *names):
    return next((node for node in element if _tag(node) in names), None)


def _value(element):
    return '' if element is None else ''.join(element.itertext()).strip()


def _supplied_text(element):
    if element is None:
        return ''
    if len(element):
        return _plain(ET.tostring(element, encoding='unicode'))
    return _plain(element.text or '')


def _date(raw):
    if not raw:
        return None
    try:
        parsed = parsedate_to_datetime(raw)
    except (ValueError, TypeError, OverflowError):
        try:
            parsed = datetime.fromisoformat(raw.replace('Z', '+00:00'))
        except (ValueError, TypeError, OverflowError):
            return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _fetch(url):
    """GET only configured feed URLs, bounded to 2 MiB and two attempts."""
    url = canonical_url(url)
    for attempt in range(2):
        try:
            request = Request(url, headers={
                'User-Agent': 'SI212-Public-News-Digest/1.0',
                'Accept': 'application/atom+xml, application/rss+xml, application/xml, text/xml',
                'Accept-Encoding': 'identity',
            }, method='GET')
            with urlopen(request, timeout=20) as response:
                resolved = canonical_url(response.geturl())
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError('Feed exceeds the 2 MiB response limit')
                return body, resolved
        except HTTPError as exc:
            if attempt or exc.code not in (408, 425, 429, 500, 502, 503, 504):
                raise
        except (URLError, OSError, IncompleteRead):
            if attempt:
                raise


def _feed_records(body, feed, fetched_url):
    root = ET.fromstring(body)
    kind = _tag(root)
    if kind == 'feed':
        parent = root
        records = [node for node in root if _tag(node) == 'entry']
    elif kind == 'rss':
        parent = _child(root, 'channel')
        if parent is None:
            raise ValueError('RSS feed has no channel')
        records = [node for node in parent if _tag(node) == 'item']
    elif kind == 'RDF':
        parent = _child(root, 'channel')
        records = [node for node in root if _tag(node) == 'item']
    else:
        raise ValueError('Response is not an RSS or Atom feed')
    feed_title = _value(_child(parent, 'title')) if parent is not None else ''
    base = urljoin(fetched_url, root.get(XML_BASE, ''))
    if parent is not None and parent is not root:
        base = urljoin(base, parent.get(XML_BASE, ''))
    return kind, records, feed_title, base


def _article(node, kind, feed, feed_title, base, retrieved_at):
    base = urljoin(base, node.get(XML_BASE, ''))
    if kind == 'feed':
        link = next((child for child in node if _tag(child) == 'link'
                     and child.get('rel', 'alternate') == 'alternate'
                     and child.get('href')), None)
        raw_url = '' if link is None else link.get('href', '')
        if link is not None:
            base = urljoin(base, link.get(XML_BASE, ''))
        date_node = _child(node, 'published')
        if date_node is None:
            date_node = _child(node, 'updated')
        summary = _child(node, 'summary')
        content = _child(node, 'content')
    else:
        raw_url = _value(_child(node, 'link'))
        date_node = _child(node, 'pubDate', 'date')
        summary = _child(node, 'description')
        content = _child(node, 'encoded')
    if not raw_url:
        raise ValueError('Article has no usable link')
    url = canonical_url(urljoin(base, raw_url))
    title = _plain(_value(_child(node, 'title')))
    if not title:
        raise ValueError('Article has no title')
    raw_date = _value(date_node)
    published = _date(raw_date)
    # Only an explicitly trusted full-content feed may claim full_text. A
    # description/summary is an excerpt even if that feed was so configured.
    full = _supplied_text(content)
    excerpt = _supplied_text(summary)
    text = full or excerpt or title
    extent = ('full_text' if full and feed.get('content_extent') == 'full_text'
              else 'excerpt' if full or excerpt else 'headline')
    source_node = _child(node, 'source')
    source = (_value(_child(source_node, 'title')) if kind == 'feed' and source_node is not None
              else _value(source_node))
    source_url = None
    if source_node is not None and source_node.get('url'):
        try:
            source_url = canonical_url(urljoin(base, source_node.get('url')))
        except ValueError:
            pass
    return {
        'id': hashlib.sha256(url.encode('utf-8')).hexdigest(),
        'title': title, 'url': url, 'source': source or feed_title or feed.get('name', feed['url']),
        'published_at': published.isoformat() if published else None,
        'retrieved_at': retrieved_at, 'text': text, 'content_extent': extent,
        'feed_url': feed['url'], 'feed_name': feed.get('name', feed['url']),
        'source_url': source_url, 'published_at_raw': raw_date or None,
    }, published


def collect(config: dict, now: datetime) -> dict:
    """Collect fresh records; failures and withheld dates stay visible to callers."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('now must include a timezone')
    now = now.astimezone(timezone.utc)
    mode = config.get('mode', 'live')
    if mode not in ('live', 'historical'):
        raise ValueError('mode must be live or historical')
    result = {'articles': [], 'feed_errors': [], 'date_errors': [], 'record_errors': [],
              'retrieved_at': now.isoformat(), 'mode': mode}
    successes = 0
    seen = set()
    for feed in config.get('feeds', []):
        name = feed.get('name', feed.get('url', 'unnamed feed'))
        try:
            body, resolved_url = _fetch(feed['url'])
            kind, nodes, title, base = _feed_records(body, feed, resolved_url)
        except (ValueError, KeyError, ET.ParseError, URLError, OSError, IncompleteRead) as exc:
            result['feed_errors'].append({'feed': name, 'url': feed.get('url'),
                                          'message': str(exc)})
            continue
        successes += 1
        recent = []
        for node in nodes:
            try:
                article, published = _article(node, kind, feed, title, base, now.isoformat())
            except (ValueError, TypeError) as exc:
                result['record_errors'].append({'feed': name, 'message': str(exc)})
                continue
            date_reason = ('missing_date' if not article['published_at_raw']
                           else 'invalid_date' if published is None
                           else 'future_date' if published > now else None)
            if date_reason:
                result['date_errors'].append({'feed': name, 'url': article['url'],
                    'title': article['title'], 'published_at_raw': article['published_at_raw'],
                    'reason': date_reason})
                if mode == 'live':
                    continue
            if mode == 'live' and published < now - timedelta(hours=48):
                continue
            recent.append(article)
        recent.sort(key=lambda article: article['published_at'] or '', reverse=True)
        for article in recent[:12]:
            if article['id'] not in seen:
                seen.add(article['id'])
                result['articles'].append(article)
    if not successes:
        if not result['feed_errors']:
            result['feed_errors'].append({'feed': 'configuration', 'url': None,
                                          'message': 'No feeds configured'})
        raise CollectionError(result['feed_errors'])
    result['articles'].sort(key=lambda article: article['published_at'] or '', reverse=True)
    result['articles'] = result['articles'][:60]
    return result
