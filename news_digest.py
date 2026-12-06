"""Collect, assess and save one traceable daily briefing with Python's stdlib."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from news_assess import AssessmentError, assess, find_codex, validate_assessment
from news_sources import CollectionError, canonical_url, collect
from news_state import atomic_write, locked_state, state_dir, write_json as _json_write
from schedule import EASTERN, due
from watchlist import build_config, load_watchlist


def _saved_history(data):
    """Saved digests are authoritative even if a history replacement was interrupted."""
    dates, urls, prior = [], set(), []
    for path in sorted((data / 'digests').glob('????-??-??.md')):
        date = path.stem
        dates.append(date)
        output = data / 'runs' / date / 'output.json'
        if not output.is_file():
            continue
        result = json.loads(output.read_text(encoding='utf-8'))
        for item in result['items']:
            urls.update(canonical_url(url) for url in item['source_urls'])
            prior.append({'date': date, 'headline': item['headline'], 'summary': item['summary'],
                          'source_urls': item['source_urls']})
    return {'successful_dates': dates, 'covered_urls': sorted(urls), 'prior_coverage': prior}


def _input_batch(payload, historical):
    if isinstance(payload, list):
        payload = {'articles': payload}
    if not isinstance(payload, dict) or not isinstance(payload.get('articles'), list):
        raise ValueError('Input JSON must contain an articles array')
    result = dict(payload)
    result['mode'] = 'historical' if historical else 'live'
    for key in ('feed_errors', 'date_errors', 'record_errors'):
        result.setdefault(key, [])
        if not isinstance(result[key], list):
            raise ValueError('Input error fields must be arrays')
    records, ids, urls = [], set(), set()
    for original in result['articles']:
        if not isinstance(original, dict):
            raise ValueError('Each input article must be an object')
        for key in ('id', 'title', 'url', 'source', 'retrieved_at', 'text', 'content_extent'):
            if not isinstance(original.get(key), str) or not original[key].strip():
                raise ValueError('Each article requires nonempty ' + key)
        if original['content_extent'] not in ('headline', 'excerpt', 'full_text'):
            raise ValueError('Article content_extent must be headline, excerpt or full_text')
        article = dict(original)
        article['url'] = canonical_url(article['url'])
        if article['url'] in urls:
            continue
        if article['id'] in ids:
            raise ValueError('Input article ids must be unique')
        ids.add(article['id'])
        urls.add(article['url'])
        records.append(article)
    result['articles'] = records
    return result


def _provenance(project, now, mode):
    return {'executed_at': now.isoformat(), 'mode': mode,
            'skill_sha256': hashlib.sha256((project / 'skills/assess-news/SKILL.md').read_bytes()).hexdigest()}


def render_digest(result, payload, date, historical=False):
    lines = ['# Aerospace and industrials news — ' + date, '']
    if historical:
        lines += ['**HISTORICAL REPLAY — not today’s live news.**', '']
    lines += ['Executed: ' + result['provenance']['executed_at'],
              'Skill SHA256: `' + result['provenance']['skill_sha256'] + '`', '']
    if payload.get('feed_errors'):
        missing = ', '.join(str(error.get('feed', 'unnamed source')) for error in payload['feed_errors'])
        lines += ['**Partial coverage. Missing sources:** ' + missing + '.', '']
    if payload.get('date_errors') or payload.get('record_errors'):
        lines += ['Collection withheld or flagged %d date issues and %d malformed records; see input.json.' %
                  (len(payload.get('date_errors', [])), len(payload.get('record_errors', []))), '']
    lines += [result['explanation'], '']
    sections = [('company_news', 'Company news', 'No material new company news.'),
                ('industry_news', 'Industry news', 'No material new industry news.'),
                ('cpp_watch', 'GE Aerospace–CPP watch', 'No new CPP update in the supplied records.'),
                ('acquisition_watch', 'Other acquisitions and potential deals',
                 'No supported acquisition candidate in the supplied records.')]
    records = {article['id']: article for article in payload['articles']}
    for section, title, empty in sections:
        lines += ['## ' + title, '']
        items = [item for item in result['items'] if item['section'] == section]
        if not items:
            lines += [empty, '']
        for item in items:
            lines += ['### ' + item['headline'], '',
                      '**Evidence status:** ' + item['status'].replace('_', ' ') +
                      ' · **Importance:** ' + item['importance'],
                      '**Entities:** ' + ', '.join(item['entities']) + ' · **Category:** ' + item['category'],
                      '**Published:** ' + (item['published_at'] or 'Unavailable'), '', item['summary'], '',
                      '**Why it matters:** ' + item['why_it_matters'], '']
            for metric in item['metrics']:
                def available(value):
                    return 'unavailable' if value is None else str(value)
                lines += ['- **' + metric['name'] + ':** ' + available(metric['value']) +
                          '; units: ' + available(metric['units']) + '; as of: ' + available(metric['as_of']) +
                          '; basis: ' + available(metric['basis'])]
            if item['metrics']:
                lines.append('')
            if item['uncertainties']:
                lines += ['**Uncertainties:** ' + ' '.join(item['uncertainties']), '']
            lines += ['**Sources:**']
            for source_id in item['source_ids']:
                article = records[source_id]
                lines += ['- [' + article['source'] + '](' + article['url'] + ') — ' +
                          article['content_extent'].replace('_', ' ') + '; retrieved ' + article['retrieved_at']]
            lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def run(project: Path, input_path=None, example_id=None, now=None) -> Path:
    project = Path(project).resolve()
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('now must include a timezone')
    historical = input_path is not None
    if historical and (not isinstance(example_id, str) or
                       not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', example_id)):
        raise ValueError('Historical replay requires a safe --example-id (letters, digits, hyphens, underscores).')
    if not historical and example_id is not None:
        raise ValueError('--example-id requires --input')
    date = now.astimezone(EASTERN).date().isoformat()
    stage, evidence = 'initialization', None
    with locked_state(project, 'run.lock', 'A news digest run is already running.') as data:
        try:
            history = _saved_history(data)
            digest = data / 'digests' / (date + '.md')
            if not historical and digest.exists():
                _json_write(data / 'history.json', history)
                return digest
            stage = 'collection'
            companies = load_watchlist(project)
            if historical:
                # Refuse replacement before any model call or evidence write.
                evidence = project / 'examples' / example_id
                if evidence.exists():
                    raise FileExistsError('Example already exists: ' + example_id)
                payload = _input_batch(json.loads(Path(input_path).read_text(encoding='utf-8')), True)
                evidence.mkdir(parents=True, exist_ok=False)
                digest = evidence / 'digest.md'
            else:
                config = json.loads((project / 'config.json').read_text(encoding='utf-8'))
                if config.get('mode', 'live') != 'live':
                    raise ValueError('Live runs require config mode live; use --input for historical replay')
                config = build_config(config, companies)
                for attempt in range(2):
                    try:
                        payload = _input_batch(collect(config, now), False)
                        break
                    except CollectionError:
                        if attempt:
                            raise
                covered = set(history['covered_urls'])
                payload['previously_covered'] = [article for article in payload['articles']
                                               if article['url'] in covered]
                payload['articles'] = [article for article in payload['articles'] if article['url'] not in covered]
                evidence = data / 'runs' / date
                evidence.mkdir(parents=True, exist_ok=True)
            _json_write(evidence / 'input.json', payload)
            stage = 'assessment'
            if payload['articles']:
                result = assess(payload['articles'], [] if historical else history['prior_coverage'],
                                project, companies=companies)
            else:
                result = {'assessments': [], 'items': [],
                          'explanation': 'No new qualifying articles were available; no model assessment was needed.'}
            validate_assessment(result, payload['articles'])
            result['provenance'] = dict(result.get('provenance', {}),
                                         **_provenance(project, now, payload['mode']))
            stage = 'persistence'
            _json_write(evidence / 'output.json', result)
            # Publication comes before history; retries recover from this authoritative file.
            atomic_write(digest, render_digest(result, payload, date, historical))
            if not historical:
                _json_write(data / 'history.json', _saved_history(data))
            return digest
        except Exception as exc:
            failure = {'failed_at': now.isoformat(), 'stage': stage,
                       'error_type': type(exc).__name__,
                       'message': 'Run failed during ' + stage + '; no additional articles were marked covered.'}
            if isinstance(exc, AssessmentError):
                failure['detail'] = str(exc)
            # Do not log subprocess stderr, credentials or arbitrary article text.
            with (data / 'failures.jsonl').open('a', encoding='utf-8') as handle:
                handle.write(json.dumps(failure) + '\n')
            if evidence is not None and evidence.is_dir() and not isinstance(exc, FileExistsError):
                _json_write(evidence / 'failure.json', failure)
            raise


def check(project):
    for relative in ('config.json', 'assessment.schema.json', 'skills/assess-news/SKILL.md'):
        if not (project / relative).is_file():
            raise RuntimeError('Missing required project file: ' + relative)
    config = json.loads((project / 'config.json').read_text(encoding='utf-8'))
    if not config.get('feeds'):
        raise ValueError('Configure at least one public news feed in config.json.')
    json.loads((project / 'assessment.schema.json').read_text(encoding='utf-8'))
    executable = find_codex()
    try:
        status = subprocess.run([executable, 'login', 'status'], capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('Could not check Codex sign-in; open Codex and sign in.') from None
    if status.returncode:
        raise RuntimeError('Codex is not signed in. Open Codex and sign in before scheduling.')
    print('Prerequisites ready: Python, Eastern timezone, project files and signed-in Codex CLI. No model called.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, help='Historical input JSON; requires --example-id')
    parser.add_argument('--example-id', help='New evidence folder name (never overwritten)')
    parser.add_argument('--due', action='store_true', help='Run only when today is due after 9 a.m. Eastern')
    parser.add_argument('--check', action='store_true', help='Check prerequisites without collecting or calling a model')
    args = parser.parse_args(argv)
    project = Path(__file__).resolve().parent
    try:
        if args.check:
            check(project)
            return 0
        if args.due and (args.input is not None or args.example_id is not None):
            parser.error('--due cannot be combined with historical replay')
        now = datetime.now(timezone.utc)
        if args.due and not due(now, _saved_history(state_dir(project))['successful_dates']):
            print('No daily digest is due.')
            return 0
        print(run(project, args.input, args.example_id, now))
        return 0
    except (ValueError, OSError, RuntimeError, KeyError) as exc:
        print('News digest failed: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
