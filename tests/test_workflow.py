"""Offline assessment and persistence tests; no model or scheduler is invoked."""
import copy
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from news_assess import assess, find_codex, validate_assessment
from news_digest import atomic_write, run
from news_sources import CollectionError
from schedule import due, launchd_config

NOW = datetime(2026, 11, 17, 15, tzinfo=timezone.utc)
ARTICLE = {'id': 'a', 'title': 'New contract', 'url': 'https://example.test/a',
           'source': 'Example', 'published_at': '2026-11-17T14:00:00+00:00',
           'retrieved_at': NOW.isoformat(), 'text': 'A new contract was announced.',
           'content_extent': 'excerpt'}


def selection():
    return {'assessments': [{'source_id': 'a', 'include': True, 'reason': 'Material contract.'}],
            'items': [{'section': 'company_news', 'status': 'confirmed',
                'headline': 'New contract', 'entities': ['GE Aerospace'], 'category': 'contract',
                'importance': 'high', 'summary': 'A contract was announced.',
                'why_it_matters': 'Adds work.', 'published_at': ARTICLE['published_at'],
                'source_ids': ['a'], 'source_urls': [ARTICLE['url']],
                'uncertainties': ['Only an excerpt is available.'], 'metrics': []}],
            'explanation': 'One material development.'}


def cli_selection():
    result = selection()
    for item in result['items']:
        del item['source_urls']
    return result


def batch(articles=None, errors=None):
    return {'articles': [copy.deepcopy(ARTICLE)] if articles is None else articles,
            'feed_errors': errors or [], 'date_errors': [], 'record_errors': [],
            'retrieved_at': NOW.isoformat(), 'mode': 'live'}


class ValidationTests(unittest.TestCase):
    def test_valid_selection_and_empty_selection(self):
        validate_assessment(selection(), [ARTICLE])
        validate_assessment({'assessments': [], 'items': [], 'explanation': 'No news.'}, [])

    def test_rejects_unprovided_urls_and_ids(self):
        for key, value in [('source_urls', ['https://not-in-input.test/']), ('source_ids', ['x'])]:
            result = selection()
            result['items'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_assessment(result, [ARTICLE])

    def test_missing_duplicate_or_unknown_assessments(self):
        for assessments in [[], selection()['assessments'] * 2,
                            [{'source_id': 'x', 'include': False, 'reason': 'Unrelated.'}]]:
            result = selection()
            result['assessments'] = assessments
            with self.subTest(assessments=assessments), self.assertRaises(ValueError):
                validate_assessment(result, [ARTICLE])

    def test_included_articles_and_selected_sources_must_agree(self):
        result = selection()
        result['assessments'][0]['include'] = False
        with self.assertRaises(ValueError):
            validate_assessment(result, [ARTICLE])
        result = selection()
        result['items'] = []
        with self.assertRaises(ValueError):
            validate_assessment(result, [ARTICLE])

    def test_missing_metric_basis_unknown_section_and_bad_types(self):
        mutations = [lambda i: i.update(section='rumors'),
                     lambda i: i.update(metrics=[{'name': 'Debt yield', 'value': 4,
                         'units': '%', 'as_of': None}]),
                     lambda i: i.update(source_ids='a'),
                     lambda i: i.update(importance=3)]
        for mutate in mutations:
            result = selection()
            mutate(result['items'][0])
            with self.assertRaises(ValueError):
                validate_assessment(result, [ARTICLE])

    def test_ten_selected_stories_are_valid_but_eleven_are_rejected(self):
        result = {'assessments': [], 'items': [], 'explanation': 'Highest priority stories.'}
        articles = []
        for index in range(11):
            source_id, url = str(index), 'https://example.test/story-' + str(index)
            articles.append(dict(ARTICLE, id=source_id, url=url))
            result['assessments'].append({'source_id': source_id, 'include': True, 'reason': 'Material.'})
            result['items'].append(dict(selection()['items'][0], source_ids=[source_id], source_urls=[url]))
        with self.assertRaisesRegex(ValueError, 'at most 10'):
            validate_assessment(result, articles)
        result['items'].pop()
        result['assessments'][-1].update(include=False, reason='Lower priority than the selected stories.')
        validate_assessment(result, articles)

    def test_nullable_metrics_preserve_unavailable_values(self):
        result = selection()
        result['items'][0]['metrics'] = [{'name': 'Debt yield', 'value': None,
            'units': None, 'as_of': None, 'basis': None}]
        validate_assessment(result, [ARTICLE])

    def test_url_must_belong_to_cited_id(self):
        second = dict(ARTICLE, id='b', url='https://example.test/b')
        result = selection()
        result['assessments'].append({'source_id': 'b', 'include': False, 'reason': 'Unrelated.'})
        result['items'][0]['source_urls'] = [second['url']]
        with self.assertRaises(ValueError):
            validate_assessment(result, [ARTICLE, second])

    def test_hypothesis_requires_no_talks_statement(self):
        result = selection()
        result['items'][0].update(section='acquisition_watch', status='strategic_hypothesis')
        with self.assertRaises(ValueError):
            validate_assessment(result, [ARTICLE])
        result['items'][0]['uncertainties'].append('No reported talks are established by the provided sources.')
        validate_assessment(result, [ARTICLE])


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)
        (self.project / 'skills/assess-news').mkdir(parents=True)
        (self.project / 'skills/assess-news/SKILL.md').write_text('Use provided records only.')
        (self.project / 'config.json').write_text('{"feeds": []}')
        (self.project / 'assessment.schema.json').write_text(
            (Path(__file__).resolve().parents[1] / 'assessment.schema.json').read_text())

    def execute(self, payload=None, **kwargs):
        with patch('news_digest.collect', return_value=payload or batch()), \
             patch('news_digest.assess', return_value=selection()):
            return run(self.project, now=NOW, **kwargs)

    def test_duplicate_day_retry_uses_authoritative_saved_digest(self):
        path = self.execute()
        (self.project / 'data/history.json').unlink()
        with patch('news_digest.collect', side_effect=AssertionError('must not recollect')):
            self.assertEqual(run(self.project, now=NOW), path)
        self.assertIn('https://example.test/a', (self.project / 'data/history.json').read_text())

    def test_no_news_skips_assessment_and_renders_four_sections(self):
        with patch('news_digest.collect', return_value=batch([])), \
             patch('news_digest.assess', side_effect=AssertionError('no model needed')):
            path = run(self.project, now=NOW)
        text = path.read_text()
        self.assertIn('No new CPP update', text)
        self.assertIn('No supported acquisition candidate', text)
        self.assertIn('Company news', text)
        self.assertIn('Industry news', text)
        self.assertIn('No new qualifying articles', text)

    def test_lock_contention_does_not_publish(self):
        data = self.project / 'data'
        data.mkdir()
        with (data / 'run.lock').open('w') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError, 'already running'):
                self.execute()
        self.assertFalse((data / 'digests').exists())

    def test_atomic_failure_preserves_previous_file(self):
        path = self.project / 'state.json'
        path.write_text('old')
        with patch('news_digest.os.replace', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                atomic_write(path, 'new')
        self.assertEqual(path.read_text(), 'old')
        self.assertEqual(list(self.project.glob('.state.json.*')), [])

    def test_failed_assessment_never_marks_history(self):
        with patch('news_digest.collect', return_value=batch()), \
             patch('news_digest.assess', side_effect=ValueError('invalid output')):
            with self.assertRaises(ValueError):
                run(self.project, now=NOW)
        self.assertFalse((self.project / 'data/history.json').exists())
        self.assertFalse((self.project / 'data/digests/2026-11-17.md').exists())
        self.assertTrue((self.project / 'data/failures.jsonl').exists())

    def test_invalid_assessment_is_rejected_even_if_caller_returns_it(self):
        with patch('news_digest.collect', return_value=batch()), \
             patch('news_digest.assess', return_value={'items': []}):
            with self.assertRaises(ValueError):
                run(self.project, now=NOW)
        self.assertFalse((self.project / 'data/history.json').exists())

    def test_partial_feed_is_disclosed(self):
        text = self.execute(batch(errors=[{'feed': 'Kratos source', 'message': 'timeout'}])).read_text()
        self.assertIn('Partial coverage', text)
        self.assertIn('Kratos source', text)

    def test_collection_retries_complete_failure_once(self):
        error = CollectionError([{'feed': 'Example', 'message': 'offline'}])
        with patch('news_digest.collect', side_effect=[error, batch([])]):
            self.assertTrue(run(self.project, now=NOW).exists())

    def test_previous_urls_are_removed_and_prior_summaries_retained(self):
        self.execute()
        tomorrow = datetime(2026, 11, 18, 15, tzinfo=timezone.utc)
        with patch('news_digest.collect', return_value=batch()), \
             patch('news_digest.assess', side_effect=AssertionError('covered story')):
            path = run(self.project, now=tomorrow)
        self.assertIn('No new qualifying articles', path.read_text())

    def test_historical_replay_never_changes_live_history_or_overwrites(self):
        source = self.project / 'replay.json'
        source.write_text(json.dumps(batch()))
        with patch('news_digest.assess', return_value=selection()):
            path = run(self.project, input_path=source, example_id='historical-01', now=NOW)
        self.assertIn('HISTORICAL REPLAY', path.read_text())
        self.assertTrue((path.parent / 'input.json').exists())
        self.assertTrue((path.parent / 'output.json').exists())
        self.assertFalse((self.project / 'data/history.json').exists())
        with self.assertRaises(FileExistsError):
            run(self.project, input_path=source, example_id='historical-01', now=NOW)

    def test_example_ids_are_safe_and_required(self):
        for value in [None, '..', '../escape', '/absolute', 'a/b', '.hidden']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                run(self.project, input_path=self.project / 'anything', example_id=value, now=NOW)

    def test_model_cli_parses_json_and_keeps_provenance(self):
        def fake_cli(command, **kwargs):
            self.assertEqual(command[1:5], ['exec', '--sandbox', 'read-only', '--ephemeral'])
            self.assertIn('--output-schema', command)
            self.assertEqual(kwargs['timeout'], 240)
            self.assertIn('Use provided records only.', kwargs['input'])
            self.assertIn('at most 10 selected stories', kwargs['input'])
            Path(command[command.index('-o') + 1]).write_text(json.dumps(cli_selection()))
            return subprocess.CompletedProcess(command, 0, '', '')
        with patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', side_effect=fake_cli):
            result = assess([ARTICLE], [], self.project)
        self.assertEqual(len(result['provenance']['skill_sha256']), 64)
        self.assertIn('assessed_at', result['provenance'])

    def test_cli_schema_omits_unsupported_uniqueness_but_local_validation_retains_it(self):
        def fake_cli(command, **kwargs):
            schema_path = Path(command[command.index('--output-schema') + 1])
            schema = json.loads(schema_path.read_text())
            entities = schema['properties']['items']['items']['properties']['entities']
            self.assertNotIn('uniqueItems', entities)
            self.assertNotIn('uniqueItems', schema_path.read_text())
            Path(command[command.index('-o') + 1]).write_text(json.dumps(cli_selection()))
            return subprocess.CompletedProcess(command, 0, '', '')
        with patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', side_effect=fake_cli):
            assess([ARTICLE], [], self.project)
        canonical = json.loads((self.project / 'assessment.schema.json').read_text())
        self.assertTrue(canonical['properties']['items']['items']['properties']['entities']['uniqueItems'])
        result = selection()
        result['items'][0]['entities'] = ['GE Aerospace', 'GE Aerospace']
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            validate_assessment(result, [ARTICLE])

    def test_cli_uses_ids_and_program_attaches_exact_long_urls(self):
        article = dict(ARTICLE, url='https://news.google.com/rss/articles/' + 'A' * 500 + '?oc=5&hl=en')
        def fake_cli(command, **kwargs):
            schema = json.loads(Path(command[command.index('--output-schema') + 1]).read_text())
            item_schema = schema['properties']['items']['items']
            self.assertNotIn('source_urls', item_schema['properties'])
            self.assertNotIn('source_urls', item_schema['required'])
            self.assertEqual(schema['properties']['items']['maxItems'], 10)
            self.assertIn('Do not return source_urls', kwargs['input'])
            Path(command[command.index('-o') + 1]).write_text(json.dumps(cli_selection()))
            return subprocess.CompletedProcess(command, 0, '', '')
        with patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', side_effect=fake_cli):
            result = assess([article], [], self.project)
        self.assertEqual(result['items'][0]['source_urls'], [article['url']])
        validate_assessment(result, [article])

    def test_cli_unknown_ids_and_unexpected_urls_are_rejected(self):
        unknown = cli_selection()
        unknown['items'][0]['source_ids'] = ['not-provided']
        for payload in [unknown, selection()]:
            def fake_cli(command, **kwargs):
                Path(command[command.index('-o') + 1]).write_text(json.dumps(payload))
                return subprocess.CompletedProcess(command, 0, '', '')
            with patch('news_assess.find_codex', return_value='/installed/codex'), \
                 patch('news_assess.subprocess.run', side_effect=fake_cli):
                with self.assertRaises(ValueError):
                    assess([ARTICLE], [], self.project)

    def test_cli_failure_exposes_bounded_error_without_prompt_or_auth_data(self):
        error = {'error': {'message': 'Invalid schema: uniqueItems is not permitted.'}}
        stderr = 'Prompt and unrelated text MUST_NOT_LEAK\nERROR: ' + json.dumps(error)
        with patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', return_value=subprocess.CompletedProcess([], 1, '', stderr)):
            with self.assertRaises(RuntimeError) as caught:
                assess([ARTICLE], [], self.project)
        self.assertIn('Invalid schema: uniqueItems is not permitted.', str(caught.exception))
        self.assertNotIn('MUST_NOT_LEAK', str(caught.exception))
        for message in ['Authentication failed: Bearer SECRET_AUTH_CONTENT', 'x' * 2000]:
            with patch('news_assess.find_codex', return_value='/installed/codex'), \
                 patch('news_assess.subprocess.run', return_value=subprocess.CompletedProcess(
                     [], 1, '', 'ERROR: ' + json.dumps({'error': {'message': message}}))):
                with self.assertRaises(RuntimeError) as caught:
                    assess([ARTICLE], [], self.project)
            self.assertNotIn('SECRET_AUTH_CONTENT', str(caught.exception))
            self.assertLess(len(str(caught.exception)), 600)

    def test_sanitized_cli_failure_summary_is_saved_for_diagnosis(self):
        stderr = 'ERROR: ' + json.dumps({'error': {'message': 'Invalid schema: unsupported uniqueItems'}})
        with patch('news_digest.collect', return_value=batch()), \
             patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', return_value=subprocess.CompletedProcess([], 1, '', stderr)):
            with self.assertRaises(RuntimeError):
                run(self.project, now=NOW)
        failure = json.loads((self.project / 'data/failures.jsonl').read_text().strip())
        self.assertIn('Invalid schema: unsupported uniqueItems', failure['detail'])

    def test_cli_discovery_finds_chatgpt_when_launchd_has_minimal_path(self):
        installed = '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex'
        with patch('news_assess.shutil.which', return_value=None), \
             patch('news_assess.Path.is_file', lambda path: str(path) == installed):
            self.assertEqual(find_codex(), installed)

    def test_malformed_json_and_auth_failure_are_clean(self):
        def fake_cli(command, **kwargs):
            Path(command[command.index('-o') + 1]).write_text('not JSON')
            return subprocess.CompletedProcess(command, 0, '', '')
        with patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', side_effect=fake_cli):
            with self.assertRaisesRegex(ValueError, 'JSON'):
                assess([ARTICLE], [], self.project)
        with patch('news_assess.find_codex', return_value='/installed/codex'), \
             patch('news_assess.subprocess.run', return_value=subprocess.CompletedProcess([], 1, '', 'SECRET AUTH')):
            with self.assertRaises(RuntimeError) as caught:
                assess([ARTICLE], [], self.project)
        self.assertNotIn('SECRET', str(caught.exception))


class ScheduleTests(unittest.TestCase):
    def test_before_and_after_nine_catchup_and_duplicate_day(self):
        self.assertFalse(due(datetime(2026, 11, 17, 13, 59, tzinfo=timezone.utc), []))
        self.assertTrue(due(datetime(2026, 11, 17, 14, tzinfo=timezone.utc), []))
        self.assertFalse(due(NOW, ['2026-11-17']))
        self.assertTrue(due(datetime(2026, 11, 18, 2, tzinfo=timezone.utc), []))

    def test_dst_and_eastern_day_are_independent_of_local_zone(self):
        for month, day, hour in [(3, 8, 13), (11, 1, 14)]:
            self.assertTrue(due(datetime(2026, month, day, hour, tzinfo=timezone.utc), []))
            self.assertFalse(due(datetime(2026, month, day, hour - 1, 59, tzinfo=timezone.utc), []))
        self.assertFalse(due(datetime(2026, 11, 18, 3, tzinfo=timezone.utc), ['2026-11-17']))
        with self.assertRaises(ValueError):
            due(datetime(2026, 11, 17, 9), [])

    def test_launchd_invokes_due_check_with_absolute_paths(self):
        config = plistlib.loads(launchd_config(Path('/tmp/example-ps5')))
        self.assertIn('--due', config['ProgramArguments'])
        self.assertEqual(config['StartInterval'], 300)
        self.assertTrue(config['RunAtLoad'])
        self.assertIn('/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS',
                      config['EnvironmentVariables']['PATH'])
        for path in (config['ProgramArguments'][0], config['ProgramArguments'][1],
                     config['StandardOutPath'], config['StandardErrorPath']):
            self.assertTrue(Path(path).is_absolute())


if __name__ == '__main__':
    unittest.main()
