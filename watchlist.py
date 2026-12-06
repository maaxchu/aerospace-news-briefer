"""Persistent portfolio selection and exact matching against assessed entities."""
import json
import re
import unicodedata
from urllib.parse import urlencode

from news_state import locked_state, state_dir, write_json


DEFAULTS = (
    ('Archer Aviation', 'NYSE:ACHR', ('Archer',)),
    ('Kratos Defense', 'NASDAQ:KTOS', ('Kratos', 'Kratos Defense & Security Solutions',
                                   'Kratos Defense & Security Solutions, Inc.')),
    ('GE Aerospace', 'NYSE:GE', ('General Electric', 'General Electric Company')),
)
SYMBOL = re.compile(r'[A-Z][A-Z0-9_]{0,15}:[A-Z0-9][A-Z0-9._-]{0,19}', re.ASCII)
COMPANY_TERMS = ('(acquisition OR merger OR transaction OR financing OR contract OR '
                 'partnership OR technology OR advance OR investment)')


def normalize_symbol(symbol):
    if isinstance(symbol, str):
        symbol = symbol.strip()
        if symbol.isascii() and SYMBOL.fullmatch(symbol.upper()):
            return symbol.upper()
    raise ValueError('Use an exchange-qualified symbol such as NYSE:GE.')


def _name(value, limit, label):
    if isinstance(value, str):
        value = unicodedata.normalize('NFKC', value).strip()
        if (0 < len(value) <= limit and any(char.isalnum() for char in value)
                and all(char.isalnum() or char in " .,&'’()-+/" for char in value)):
            return ' '.join(value.split())
    raise ValueError('%s must be 1–%d characters with letters, numbers or business punctuation.' %
                     (label, limit))


def _key(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def _company(value):
    if not isinstance(value, dict) or set(value) - {'name', 'symbol', 'aliases'}:
        raise ValueError('Provide a company name, symbol and optional aliases.')
    symbol = normalize_symbol(value.get('symbol'))
    name = _name(value.get('name'), 120, 'Company name')
    aliases = value.get('aliases', [])
    if not isinstance(aliases, list) or len(aliases) > 10:
        raise ValueError('Provide an array of up to 10 aliases.')
    aliases = [_name(alias, 120, 'Alias') for alias in aliases]
    aliases = list({_key(alias): alias for alias in aliases if _key(alias) != _key(name)}.values())
    return {'name': name, 'symbol': symbol, 'aliases': aliases}


def _load(data):
    try:
        companies = json.loads((data / 'watchlist.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return [{'name': name, 'symbol': symbol, 'aliases': list(aliases)}
                for name, symbol, aliases in DEFAULTS]
    if not isinstance(companies, list):
        raise ValueError('The saved watchlist is unreadable.')
    return [_company(company) for company in companies]


def load_watchlist(project):
    return _load(state_dir(project))


def add_company(project, company):
    company = _company(company)
    with locked_state(project, 'watchlist.lock') as data:
        companies = _load(data)
        if any(existing['symbol'] == company['symbol'] for existing in companies):
            raise FileExistsError('This symbol is already on the watchlist.')
        companies.append(company)
        write_json(data / 'watchlist.json', companies)
        return companies


def remove_company(project, symbol):
    symbol = normalize_symbol(symbol)
    with locked_state(project, 'watchlist.lock') as data:
        companies = _load(data)
        remaining = [company for company in companies if company['symbol'] != symbol]
        if len(remaining) == len(companies):
            raise KeyError('Company is not on the watchlist.')
        write_json(data / 'watchlist.json', remaining)
        return remaining


def build_config(base, companies):
    """Replace legacy portfolio feeds and keep independent configured feeds."""
    old_names = {name for name, _, _ in DEFAULTS}
    feeds = [feed for feed in base.get('feeds', []) if feed.get('name') not in old_names]
    for company in companies:
        query = urlencode({'q': '"' + company['name'] + '" ' + COMPANY_TERMS + ' when:2d',
                           'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
        feeds.append({'name': company['name'], 'url': 'https://news.google.com/rss/search?' + query,
                      'content_extent': 'excerpt'})
    return dict(base, feeds=feeds)


def match_symbols(item, companies):
    """Match entire explicit entities and discard aliases with multiple owners."""
    owners = {}
    for company in companies:
        for name in [company['name'], company['symbol'], *company['aliases']]:
            owners.setdefault(_key(name), set()).add(company['symbol'])
    matches = set()
    for entity in item.get('entities', []):
        symbols = owners.get(_key(entity), set())
        if len(symbols) == 1:
            matches.update(symbols)
    return [company['symbol'] for company in companies if company['symbol'] in matches]
