"""Serve the local portfolio dashboard and saved daily news on IPv4 loopback."""
import argparse
from datetime import date, datetime, timedelta
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, urlsplit

from market_news import latest_market_news
from news_state import state_dir
from schedule import EASTERN
from watchlist import add_company, load_watchlist, match_symbols, normalize_symbol, remove_company


ASSETS = {
    '/': ('index.html', 'text/html'),
    '/index.html': ('index.html', 'text/html'),
    '/app.js': ('app.js', 'text/javascript'),
    '/style.css': ('style.css', 'text/css'),
}
MAX_BODY = 16 * 1024
LEGACY_DEAL_CATEGORY = re.compile(
    r'operations and acquisition update|'
    r'(?:corporate )?(?:acquisitions?|mergers?|buyouts?|takeovers?|divestitures?|asset sales?|'
    r'business combinations?|m\s*&\s*a)'
    r'(?: (?:agreement|announcement|closing|completion|talks|update))?', re.IGNORECASE)


def _acquisition_group(item):
    section = item['section']
    if section == 'cpp_watch':
        return 'cpp'
    # Older assessments used explicit transaction labels outside the deal sections.
    if section != 'acquisition_watch' and not LEGACY_DEAL_CATEGORY.fullmatch(item['category'].strip()):
        return None
    if any(entity.casefold().strip() in ('cpp', 'consolidated precision products')
           for entity in item['entities']):
        return 'cpp'
    return 'active' if item['status'] == 'confirmed' else 'potential'


def _state(project):
    companies = load_watchlist(project)
    data = state_dir(project)
    items = []
    now = datetime.now(EASTERN)
    recap_end = now.date()
    recap_start = recap_end - timedelta(days=6)
    covered_days = 0
    recap_stories = []
    latest_date = generated_at = None
    saved = 0
    # A run's output is published only when its corresponding digest exists.
    for digest in sorted((data / 'digests').glob('????-??-??.md'), reverse=True):
        day = digest.stem
        try:
            digest_date = date.fromisoformat(day)
        except ValueError:
            continue
        in_recap = recap_start <= digest_date <= recap_end
        if saved >= 30 and not in_recap:
            if digest_date < recap_start:
                break
            continue
        try:
            output = json.loads((data / 'runs' / day / 'output.json').read_text(encoding='utf-8'))
        except FileNotFoundError:
            continue
        executed_at = output.get('provenance', {}).get('executed_at')
        if latest_date is None:
            latest_date, generated_at = day, executed_at
        if in_recap:
            covered_days += 1
        for index, item in enumerate(output['items'], 1):
            group = _acquisition_group(item)
            category = ('acquisitions' if group else
                        'company' if item['section'] == 'company_news' else 'general')
            story = dict(item, id=day + '-' + str(index), ui_category=category,
                         company_symbols=match_symbols(item, companies), digest_date=day,
                         executed_at=executed_at)
            if group:
                story['acquisition_group'] = group
            if saved < 30:
                items.append(story)
            if in_recap:
                recap_stories.append(story)
        saved += 1
    importance_order = {'high': 0, 'medium': 1, 'low': 2}
    recap_stories.sort(key=lambda story: importance_order.get(story.get('importance'), 3))
    weekly_recap = {
        'start_date': recap_start.isoformat(),
        'end_date': recap_end.isoformat(),
        'covered_days': covered_days,
        'groups': [
            {'company': company, 'stories': [
                story for story in recap_stories if company['symbol'] in story['company_symbols']
            ][:5]}
            for company in companies
        ],
    }
    expected = now.date() if now.hour >= 9 else now.date() - timedelta(days=1)
    if latest_date is None:
        status = 'No daily digest has been saved yet.'
    elif latest_date < expected.isoformat():
        status = 'The latest saved digest is from ' + latest_date + '. A newer digest is due.'
    else:
        status = 'Viewing the latest saved daily digest.'
    return {'watchlist': companies, 'items': items, 'latest_date': latest_date,
            'generated_at': generated_at, 'status': status, 'weekly_recap': weekly_recap}


def create_server(project: Path, port: int = 8765) -> ThreadingHTTPServer:
    project = Path(project).resolve()
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, format, *args):
            pass

        def _respond(self, code, body, content_type):
            self.send_response(code)
            self.send_header('Content-Type', content_type + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, value):
            self._respond(code, json.dumps(value, allow_nan=False).encode(), 'application/json')

        def _error(self, code, message):
            self._json(code, {'error': message})

        def _host(self):
            hosts = self.headers.get_all('Host', [])
            port_number = self.server.server_port
            local_hosts = ('127.0.0.1', 'localhost')
            valid_hosts = [host + ':' + str(port_number) for host in local_hosts]
            if port_number == 80:
                valid_hosts.extend(local_hosts)
            return hosts[0] if len(hosts) == 1 and hosts[0] in valid_hosts else None

        def do_GET(self):
            if not self._host():
                return self._error(403, 'Use the local dashboard address.')
            if self.path in ASSETS:
                name, content_type = ASSETS[self.path]
                web = project / 'web'
                path = web / name
                try:
                    if path.resolve() != path:
                        return self._error(404, 'Dashboard asset not found.')
                    body = path.read_bytes()
                except (FileNotFoundError, IsADirectoryError):
                    return self._error(404, 'Dashboard asset not found.')
                except (OSError, RuntimeError):
                    return self._error(500, 'Could not read the dashboard asset.')
                return self._respond(200, body, content_type)

            if self.path == '/api/market-news':
                return self._json(200, latest_market_news(datetime.now(EASTERN)))

            if self.path == '/api/state':
                try:
                    view = _state(project)
                    return self._json(200, dict(view, csrf_token=token))
                except (OSError, ValueError, KeyError, TypeError):
                    return self._error(500, 'Could not read saved dashboard data.')
            if self.path.startswith('/api/company?'):
                params = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                try:
                    symbol, = params.get('symbol', [])
                    symbol = normalize_symbol(symbol)
                except ValueError:
                    return self._error(400, 'Provide an exchange-qualified company symbol.')
                try:
                    view = _state(project)
                    company = next((company for company in view['watchlist']
                                    if company['symbol'] == symbol), None)
                    if company is None:
                        return self._error(404, 'Company is not on the watchlist.')
                    items = [item for item in view['items'] if symbol in item['company_symbols']]
                    return self._json(200, {'company': company,
                        'news': [item for item in items if item['ui_category'] != 'acquisitions'],
                        'acquisitions': [item for item in items if item['ui_category'] == 'acquisitions']})
                except (OSError, ValueError, KeyError, TypeError):
                    return self._error(500, 'Could not read saved dashboard data.')
            return self._error(404, 'Page not found.')

        def _edit_watchlist(self, add):
            host = self._host()
            origins = self.headers.get_all('Origin', [])
            tokens = self.headers.get_all('X-CSRF-Token', [])
            if (not host or origins != ['http://' + host] or len(tokens) != 1
                    or not compare_digest(tokens[0].encode('utf-8'), token.encode('ascii'))):
                return self._error(403, 'Watchlist changes require this dashboard’s origin and token.')
            if self.path != '/api/watchlist':
                return self._error(404, 'Page not found.')
            content_types = self.headers.get_all('Content-Type', [])
            if len(content_types) != 1 or self.headers.get_content_type() != 'application/json':
                return self._error(415, 'Send an application/json request.')
            lengths = self.headers.get_all('Content-Length', [])
            if (self.headers.get('Transfer-Encoding') or len(lengths) != 1
                    or not lengths[0].isascii() or not lengths[0].isdigit()):
                return self._error(400, 'Send a JSON body with a content length.')
            digits = lengths[0].lstrip('0') or '0'
            if len(digits) > len(str(MAX_BODY)) or int(digits) > MAX_BODY:
                return self._error(413, 'The request exceeds 16 KiB.')
            length = int(digits)
            try:
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError('Incomplete JSON body.')
                try:
                    entry = json.loads(body.decode('utf-8'))
                except (ValueError, RecursionError):
                    raise ValueError('Send a valid JSON object.') from None
                if add:
                    return self._json(201, {'watchlist': add_company(project, entry)})
                if not isinstance(entry, dict) or set(entry) != {'symbol'}:
                    raise ValueError('Provide the symbol to remove.')
                return self._json(200, {'watchlist': remove_company(project, entry['symbol'])})
            except FileExistsError:
                return self._error(409, 'This symbol is already on the watchlist.')
            except KeyError:
                return self._error(404, 'Company is not on the watchlist.')
            except ValueError as exc:
                return self._error(400, str(exc))
            except TimeoutError:
                return self._error(408, 'The request body did not arrive in time.')
            except OSError:
                return self._error(500, 'Could not update the saved watchlist.')

        def do_POST(self):
            self._edit_watchlist(add=True)

        def do_DELETE(self):
            self._edit_watchlist(add=False)

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    with create_server(Path(__file__).resolve().parent, args.port) as server:
        print('Local URL: http://127.0.0.1:%d/' % server.server_port, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
