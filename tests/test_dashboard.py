"""Exercise the dashboard and shared data with a real loopback server and temp files."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from datetime import date, datetime, timedelta
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from test_workflow import ARTICLE, NOW, batch, cli_selection, selection

from dashboard import _state, create_server
from news_assess import assess
from news_digest import run
from news_state import atomic_write, state_dir
from schedule import launchd_config, main as schedule_main, prepare_runtime
from watchlist import add_company, build_config, load_watchlist, match_symbols, remove_company

PROJECT = Path(__file__).resolve().parents[1]
NEW = {'name': '  North & West  ', 'symbol': 'nasdaq:nw.b', 'aliases': ['N&W']}
CLEAN = dict(NEW, name='North & West', symbol='NASDAQ:NW.B')


class TemporaryProject(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.project = self.root / 'Documents' / 'project'
        self.project.mkdir(parents=True)
        for name in ('config.json', 'assessment.schema.json'):
            shutil.copyfile(PROJECT / name, self.project / name)
        shutil.copytree(PROJECT / 'skills', self.project / 'skills')

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding='utf-8')

    def publish(self, day, items, executed_at=NOW.isoformat()):
        data = state_dir(self.project)
        output = data / 'runs' / day / 'output.json'
        self.write_json(output, {'items': items, 'provenance': {'executed_at': executed_at}})
        digest = data / 'digests' / (day + '.md')
        digest.parent.mkdir(parents=True, exist_ok=True)
        digest.write_text('Saved daily digest.', encoding='utf-8')
        return output


class WatchlistTests(TemporaryProject):
    def test_defaults_edits_and_explicit_empty_list(self):
        defaults = load_watchlist(self.project)
        self.assertEqual([company['symbol'] for company in defaults],
                         ['NYSE:ACHR', 'NASDAQ:KTOS', 'NYSE:GE'])
        self.assertEqual(add_company(self.project, NEW)[-1], CLEAN)
        self.assertEqual(load_watchlist(self.project)[-1], CLEAN)
        with self.assertRaises(FileExistsError):
            add_company(self.project, CLEAN)
        for company in load_watchlist(self.project):
            remove_company(self.project, company['symbol'].lower())
        self.assertEqual(load_watchlist(self.project), [])
        with self.assertRaises(KeyError):
            remove_company(self.project, CLEAN['symbol'])

    def test_match_explicit_entities_only_and_ignore_ambiguous_alias(self):
        companies = load_watchlist(self.project)
        self.assertEqual(match_symbols({'entities': ['  ge Aerospace  ']}, companies), ['NYSE:GE'])
        self.assertEqual(match_symbols({'entities': ['General Electric']}, companies), ['NYSE:GE'])
        for name in ('GE Vernova', 'GE', 'General Electric and others'):
            self.assertEqual(match_symbols({'entities': [name], 'headline': 'GE Aerospace'}, companies), [])
        self.assertEqual(match_symbols({'entities': ['Kratos Defense & Security Solutions']}, companies),
                         ['NASDAQ:KTOS'])
        companies = add_company(self.project, dict(NEW, aliases=['Archer']))
        self.assertEqual(match_symbols({'entities': ['Archer']}, companies), [])
        self.assertEqual(match_symbols({'entities': ['Archer Aviation']}, companies), ['NYSE:ACHR'])

    def test_parallel_adds_do_not_lose_updates(self):
        entries = [dict(name='Company ' + str(i), symbol='NYSE:CO' + str(i)) for i in range(10)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(lambda entry: add_company(self.project, entry), entries))
        self.assertEqual(len(load_watchlist(self.project)), 13)

    def test_only_selected_names_generate_company_feeds(self):
        base = json.loads((self.project / 'config.json').read_text())
        config = build_config(base, [CLEAN])
        self.assertEqual({feed['name'] for feed in config['feeds']}, {
            'North & West', 'GE Aerospace CPP deal watch', 'Industrials acquisition watch',
            'Industry advances and yields'})
        company_feed = next(feed for feed in config['feeds'] if feed['name'] == CLEAN['name'])
        url = urlsplit(company_feed['url'])
        self.assertEqual((url.scheme, url.hostname), ('https', 'news.google.com'))
        self.assertIn('"North & West"', parse_qs(url.query)['q'][0])
        self.assertFalse(any(feed['name'] == CLEAN['name'] for feed in base['feeds']))

    def test_run_feeds_and_model_prompt_use_selected_companies_from_pointer(self):
        data = self.root / 'shared'
        data.mkdir()
        self.write_json(self.project / 'data/runtime.json', {'data_dir': str(data)})
        for company in load_watchlist(self.project):
            remove_company(self.project, company['symbol'])
        add_company(self.project, NEW)
        def collect(config, now):
            self.assertEqual([feed['name'] for feed in config['feeds'] if feed['name'] in (
                'Archer Aviation', 'Kratos Defense', 'GE Aerospace', CLEAN['name'])], [CLEAN['name']])
            return batch()
        def cli(command, **kwargs):
            self.assertIn('--skip-git-repo-check', command)
            content = json.loads(kwargs['input'].split('\n\nSUPPLIED DATA:\n')[1])
            self.assertEqual(content['watchlist'], [CLEAN])
            Path(command[command.index('-o') + 1]).write_text(json.dumps(cli_selection()))
            return subprocess.CompletedProcess(command, 0, '', '')
        with patch('news_digest.collect', side_effect=collect), \
             patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', side_effect=cli):
            self.assertEqual(run(self.project, now=NOW).parent, data / 'digests')
            self.assertTrue((data / 'history.json').is_file())
            assess([ARTICLE], [], self.project)
        self.assertFalse((self.project / 'data/history.json').exists())

    def test_historical_output_stays_with_source_project(self):
        data = self.root / 'shared'
        data.mkdir()
        self.write_json(self.project / 'data/runtime.json', {'data_dir': str(data)})
        source = self.root / 'input.json'
        source.write_text(json.dumps(batch()))
        with patch('news_digest.assess', return_value=selection()):
            output = run(self.project, input_path=source, example_id='replay', now=NOW)
        self.assertEqual(output, self.project / 'examples/replay/digest.md')
        self.assertFalse((data / 'runs').exists())


class DashboardClassificationTests(TemporaryProject):
    def test_general_acquisition_categories_and_corporate_deals(self):
        story = selection()['items'][0]
        self.publish('2026-11-17', [
            dict(story, section='industry_news', category='Defense acquisition policy'),
            dict(story, section='industry_news', category='customer acquisition'),
            dict(story, section='industry_news', category='Merger agreement'),
            dict(story, category='operations and acquisition update'),
            dict(story, section='acquisition_watch', category='Corporate announcement'),
            dict(story, section='acquisition_watch', category='Strategic options',
                 status='reported_talks'),
        ])

        view = _state(self.project)
        self.assertEqual([(item['ui_category'], item.get('acquisition_group'))
                          for item in view['items']],
                         [('general', None), ('general', None), ('acquisitions', 'active'),
                          ('acquisitions', 'active'), ('acquisitions', 'active'),
                          ('acquisitions', 'potential')])


class WeeklyRecapTests(TemporaryProject):
    def test_coverage_ranking_and_current_watchlist(self):
        story = dict(selection()['items'][0], entities=['GE Aerospace'],
                     source_urls=['https://example.com/ge'])
        high = dict(story, headline='High at cutoff', importance='high')
        today = dict(story, headline='Today', importance='medium')
        self.publish('2026-11-12', [high])
        self.publish('2026-11-13', [high])
        self.publish('2026-11-17', [])
        self.publish('2026-11-19', [today, dict(today, headline='Unwatched', entities=['Other'])])
        self.publish('2026-11-20', [high])
        self.write_json(state_dir(self.project) / 'runs/2026-11-18/output.json', {'items': []})

        with patch('dashboard.datetime') as clock:
            clock.now.return_value = datetime(2026, 11, 19, 12)
            recap = _state(self.project)['weekly_recap']
            remove_company(self.project, 'NYSE:GE')
            updated = _state(self.project)['weekly_recap']

        self.assertEqual((recap['start_date'], recap['end_date'], recap['covered_days']),
                         ('2026-11-13', '2026-11-19', 3))
        groups = {group['company']['symbol']: group['stories'] for group in recap['groups']}
        self.assertEqual([item['headline'] for item in groups['NYSE:GE']], ['High at cutoff', 'Today'])
        self.assertEqual(groups['NYSE:GE'][0]['source_urls'], story['source_urls'])
        self.assertEqual(groups['NYSE:ACHR'], [])
        self.assertNotIn('NYSE:GE', [group['company']['symbol'] for group in updated['groups']])


class DashboardTests(TemporaryProject):
    def setUp(self):
        super().setUp()
        (self.project / 'web').mkdir()
        (self.project / 'web/index.html').write_text('<h1>Dashboard</h1>')
        (self.project / 'private.txt').write_text('Private file')
        self.server = create_server(self.project, 0)
        self.addCleanup(self.server.server_close)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01})
        self.thread.start()
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]
        self.origin = 'http://127.0.0.1:' + str(self.port)

    def request(self, method, path, data=None, **headers):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            connection.request(method, path, body=data, headers=headers)
            response = connection.getresponse()
            body = response.read()
            self.assertIsNone(response.getheader('Access-Control-Allow-Origin'))
            if response.getheader('Content-Type', '').startswith('application/json'):
                body = json.loads(body)
            return response.status, body
        finally:
            connection.close()

    def writes(self):
        _, view = self.request('GET', '/api/state')
        return {'Origin': self.origin, 'X-CSRF-Token': view['csrf_token'],
                'Content-Type': 'application/json'}

    def test_read_news_exclusively_and_preserve_original_story_fields(self):
        example = json.loads((PROJECT / 'examples/verified-real-batch/output.json').read_text())
        cpp, legacy = example['items'][:2]
        general = dict(selection()['items'][0], section='industry_news', headline='General news')
        potential = dict(general, section='acquisition_watch', status='reported_talks')
        ordinary = selection()['items'][0]
        output = self.publish('2026-11-17', [cpp, legacy, general, potential, ordinary])
        original = output.read_bytes()
        self.write_json(state_dir(self.project) / 'runs/2026-11-18/output.json', example)
        status, view = self.request('GET', '/api/state')
        self.assertEqual(status, 200)
        self.assertEqual(view['latest_date'], '2026-11-17')
        self.assertEqual(view['generated_at'], NOW.isoformat())
        self.assertEqual([item['ui_category'] for item in view['items']],
                         ['acquisitions', 'acquisitions', 'general', 'acquisitions', 'company'])
        self.assertEqual([view['items'][i]['acquisition_group'] for i in (0, 1, 3)],
                         ['cpp', 'active', 'potential'])
        for index, saved in enumerate((cpp, legacy, general, potential, ordinary)):
            self.assertEqual({key: view['items'][index][key] for key in saved}, saved)
            self.assertEqual(view['items'][index]['digest_date'], view['latest_date'])
            self.assertEqual(view['items'][index]['executed_at'], NOW.isoformat())
        self.assertEqual(len({item['id'] for item in view['items']}), 5)
        status, details = self.request('GET', '/api/company?symbol=NYSE%3AGE')
        self.assertEqual(status, 200)
        self.assertEqual(details['news'], [view['items'][2], view['items'][4]])
        self.assertEqual(details['acquisitions'], [view['items'][0], view['items'][3]])
        self.assertEqual(output.read_bytes(), original)
        self.assertEqual(self.request('GET', '/api/company?symbol=NYSE%3AMISSING')[0], 404)

    def test_only_thirty_latest_saved_digests_are_loaded(self):
        start = date(2026, 10, 1)
        for offset in range(31):
            self.publish((start + timedelta(days=offset)).isoformat(), [selection()['items'][0]])
        _, view = self.request('GET', '/api/state')
        self.assertEqual(view['latest_date'], '2026-10-31')
        self.assertEqual(len(view['items']), 30)
        self.assertEqual(view['items'][-1]['digest_date'], '2026-10-02')

    def test_host_origin_token_and_body_checks(self):
        headers = self.writes()
        body = json.dumps(NEW).encode()
        for alteration in ({'Host': 'example.test'}, {'Origin': 'https://elsewhere.test'},
                           {'Origin': ''}, {'X-CSRF-Token': 'incorrect'}):
            with self.subTest(alteration=alteration):
                self.assertEqual(self.request('POST', '/api/watchlist', body,
                                              **dict(headers, **alteration))[0], 403)
        self.assertEqual(self.request('GET', '/api/state', Host='example.test')[0], 403)
        self.assertEqual(self.request('POST', '/api/watchlist', body,
                                      **dict(headers, **{'Content-Type': 'text/plain'}))[0], 415)
        self.assertEqual(self.request('POST', '/api/watchlist', b' ' * 16385, **headers)[0], 413)
        for invalid in (b'broken', b'[]', b'{"symbol":"NYSE:BRK B","name":"Berkshire"}',
                        b'{"symbol":"GE","name":"GE"}', b'{"symbol":"NYSE:A","name":" "}',
                        b'{"symbol":"NYSE:A","name":"A","aliases":["<script>"]}'):
            self.assertEqual(self.request('POST', '/api/watchlist', invalid, **headers)[0], 400)
        status, view = self.request('POST', '/api/watchlist', body, **headers)
        self.assertEqual(status, 201)
        self.assertEqual(view['watchlist'][-1], CLEAN)
        self.assertEqual(self.request('POST', '/api/watchlist', body, **headers)[0], 409)
        delete = json.dumps({'symbol': CLEAN['symbol']}).encode()
        self.assertEqual(self.request('DELETE', '/api/watchlist', delete, **headers)[0], 200)
        self.assertEqual(self.request('DELETE', '/api/watchlist', delete, **headers)[0], 404)

    def test_only_allowlisted_static_assets_are_served(self):
        self.assertEqual(self.server.server_address[0], '127.0.0.1')
        self.assertEqual(self.request('GET', '/'), (200, b'<h1>Dashboard</h1>'))
        for path in ('/web', '/private.txt', '/web/../private.txt', '/%2e%2e/private.txt',
                     '/data/watchlist.json', '/config.json'):
            self.assertEqual(self.request('GET', path)[0], 404)


class RuntimeTests(TemporaryProject):
    def test_invalid_pointer_falls_back_to_local_data(self):
        for pointer in ({'data_dir': 'relative'}, {'data_dir': str(self.root / 'missing')}, []):
            self.write_json(self.project / 'data/runtime.json', pointer)
            self.assertEqual(state_dir(self.project), self.project / 'data')

    def copy_runner_files(self):
        for name in ('news_digest.py', 'news_assess.py', 'news_sources.py', 'news_state.py',
                     'schedule.py', 'watchlist.py'):
            shutil.copyfile(PROJECT / name, self.project / name)

    def test_runtime_migrates_data_and_refreshes_only_named_files(self):
        self.copy_runner_files()
        (self.project / 'credentials.json').write_text('Excluded')
        original = self.publish('2026-11-17', selection()['items'])
        add_company(self.project, NEW)
        target = self.root / 'Library/Application Support/SI212News/runtime'
        self.assertEqual(prepare_runtime(self.project, target), target)
        self.assertEqual(state_dir(self.project), target / 'data')
        self.assertEqual(state_dir(target), target / 'data')
        self.assertEqual(load_watchlist(target)[-1], CLEAN)
        self.assertEqual(original.read_bytes(),
                         (target / 'data/runs/2026-11-17/output.json').read_bytes())
        self.assertEqual((target / 'data/digests/2026-11-17.md').read_text(), 'Saved daily digest.')
        self.assertFalse((target / 'credentials.json').exists())
        self.assertFalse((target / 'examples').exists())
        self.assertFalse((target / 'data/runtime.json').exists())
        for name in ('news_digest.py', 'news_assess.py', 'news_sources.py', 'news_state.py',
                     'schedule.py', 'watchlist.py', 'config.json', 'assessment.schema.json',
                     'skills/assess-news/SKILL.md'):
            self.assertTrue((target / name).is_file(), name)
        subprocess.run([str(Path(shutil.which('python3'))), '-B', str(target / 'news_digest.py'), '--help'],
                       check=True, capture_output=True, cwd=target)
        remove_company(target, CLEAN['symbol'])
        (target / 'data/history.json').write_text('shared history')
        (self.project / 'data/history.json').write_text('old history')
        (self.project / 'skills/assess-news/SKILL.md').write_text('New skill')
        prepare_runtime(self.project, target)
        self.assertEqual((target / 'skills/assess-news/SKILL.md').read_text(), 'New skill')
        self.assertEqual((target / 'data/history.json').read_text(), 'shared history')
        self.assertNotIn(CLEAN, load_watchlist(self.project))

    def test_runtime_migration_preserves_existing_dates_as_units(self):
        self.copy_runner_files()
        complete, output_only, digest_only = ('2026-11-16', '2026-11-17', '2026-11-18')
        for day in (complete, output_only, digest_only):
            source = self.publish(day, selection()['items'])
            self.write_json(source.with_name('input.json'), batch())

        target = self.root / 'runtime'
        data = target / 'data'
        for day in (complete, output_only):
            self.write_json(data / 'runs' / day / 'output.json', {'items': [], 'from': 'runtime'})
        for day in (complete, digest_only):
            digest = data / 'digests' / (day + '.md')
            digest.parent.mkdir(parents=True, exist_ok=True)
            digest.write_text('Destination digest.')

        messages = StringIO()
        with redirect_stderr(messages):
            prepare_runtime(self.project, target)

        self.assertFalse((data / 'digests' / (output_only + '.md')).exists())
        self.assertFalse((data / 'runs' / digest_only).exists())
        for day in (complete, output_only):
            run_dir = data / 'runs' / day
            self.assertEqual(json.loads((run_dir / 'output.json').read_text()),
                             {'items': [], 'from': 'runtime'})
            self.assertFalse((run_dir / 'input.json').exists())
        for day in (complete, digest_only):
            self.assertEqual((data / 'digests' / (day + '.md')).read_text(), 'Destination digest.')
        self.assertEqual((self.project / 'data/digests' / (output_only + '.md')).read_text(),
                         'Saved daily digest.')
        self.assertIn(output_only, messages.getvalue())
        self.assertIn(digest_only, messages.getvalue())
        self.assertNotIn(complete, messages.getvalue())

    def test_runtime_migration_retry_finishes_interrupted_publication(self):
        self.copy_runner_files()
        day = '2026-11-17'
        output = self.publish(day, selection()['items'])
        self.write_json(output.with_name('input.json'), batch())
        source = state_dir(self.project)
        target = self.root / 'runtime'
        data = target / 'data'
        digest = data / 'digests' / (day + '.md')

        def fail_before_publish(path, contents):
            if path == digest:
                raise OSError('interrupted before digest publication')
            atomic_write(path, contents)

        with patch('schedule.atomic_write', side_effect=fail_before_publish):
            with self.assertRaisesRegex(OSError, 'interrupted before digest publication'):
                prepare_runtime(self.project, target)
        self.assertEqual(state_dir(self.project), source)
        self.assertTrue((data / 'runs' / day / 'output.json').is_file())
        self.assertFalse(digest.exists())

        prepare_runtime(self.project, target)

        self.assertTrue(digest.is_file(), 'Retry should publish the interrupted digest')
        self.assertEqual(state_dir(self.project), data)
        for path in (output, output.with_name('input.json'), source / digest.relative_to(data)):
            self.assertEqual((data / path.relative_to(source)).read_bytes(), path.read_bytes())
        self.assertEqual(_state(self.project)['latest_date'], day)

    def test_launchd_preview_targets_application_support_without_writing(self):
        home = self.root / 'home'
        with patch('schedule.Path.home', return_value=home), patch('builtins.print') as print_config:
            self.assertEqual(schedule_main(['--print']), 0)
        parsed = plistlib.loads(print_config.call_args.args[0].encode())
        expected = home / 'Library/Application Support/SI212News/runtime'
        self.assertEqual(parsed['WorkingDirectory'], str(expected))
        self.assertEqual(parsed['ProgramArguments'][1:], [str(expected / 'news_digest.py'), '--due'])
        self.assertEqual(parsed['StandardOutPath'], str(expected / 'data/scheduler.log'))
        self.assertEqual(parsed['StandardErrorPath'], str(expected / 'data/scheduler-error.log'))
        self.assertNotIn('Documents', json.dumps(parsed))
        self.assertFalse(home.exists())
        self.assertEqual(plistlib.loads(launchd_config(self.project, runtime=expected)), parsed)


if __name__ == '__main__':
    unittest.main()
