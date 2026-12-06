# Daily news digest implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the approved 9 a.m. Eastern news digest with CPP and future-deal watch sections.
**Architecture:** Standard-library Python collects RSS/Atom and optional approved company announcement URLs. A read-only Codex CLI invocation assesses supplied records using a skill and JSON schema. The program validates and atomically saves the digest and history; a macOS launchd checker schedules catch-up.
**Tech Stack:** Python 3.9+, standard library, installed signed-in Codex CLI, macOS launchd.
**Spec:** ps5/docs/superpowers/specs/2026-11-17-news-digest-design.md

## Global Constraints

- Work in /Users/maxchu/Documents/SI212/assignments; user chose current folder. Do not modify another problem set or course-materials.
- Python standard library only; support Python 3.9 with zoneinfo America/New_York.
- 9 a.m. Eastern daily, once per Eastern date after success, catch-up after sleep; no overlapping runs.
- Read-only Codex subprocess; no bypass flags; no secrets in Git; no model name pinned.
- Free public sources only. No paywall bypass or fabricated article bodies.
- Every output URL must belong to inputs; financial units/date/basis preserved; inference labeled.
- CPP means Consolidated Precision Products, not the pension fund. Potential deals must distinguish official process, reported talks, attributed speculation, strategic hypothesis.
- No hand-editing CHANGES.md, no invented user critiques or run outputs. No launchd installation or Git push during task implementation.
- Test behavior, then implement, then run focused tests. Commit only owned files.

## Task 1: Article collection and durable input records

**Files:** Create ps5/news_sources.py, ps5/config.json, ps5/tests/test_sources.py.
**Interfaces:** produce collect(config: dict, now: datetime) -> dict with articles and feed_errors; canonical_url(url: str) -> str. Each article is {id,title,url,source,published_at,retrieved_at,text,content_extent}; content_extent is headline, excerpt or full_text. Store metadata sufficient for traceability.

- [ ] Write unittest cases for RSS, Atom, relative/invalid links, URL tracking normalization, duplicate ids, UTC publication parsing, stale and missing dates, limits, malformed XML and mixed feed success.
```python
self.assertEqual(canonical_url('https://example.com/a?utm_source=x&item=2#top'), 'https://example.com/a?item=2')
```
- [ ] Run `python3 -m unittest discover -s ps5/tests -p test_sources.py -v` and save the expected missing-module failure.
- [ ] Implement feed XML parsing with ElementTree; use urllib GET with timeout 20 seconds and maximum response 2 MB, retry a transient network error once. HTMLParser extracts supplied feed text without fetching arbitrary article URLs. Reject non-http(s) URLs. Bound each feed to 12 recent records and total batch to 60 records. Retain only last 48 hours in live mode; report missing/invalid dates separately. Surface partial feed failures, fail total-source failure.
- [ ] Configure separate Google News RSS search feeds using encoded watchlist queries, including full company names, Consolidated Precision Products, industry acquisitions/strategic reviews, advances, yields and valuation. RSS records contain excerpts/headlines only. Permit configured official company feeds when available; no guessed full-text content.
- [ ] Run focused tests and commit `feat: collect traceable public news records`.

## Task 2: Assessment, validation, digest persistence and scheduler

**Files:** Create ps5/news_assess.py, ps5/news_digest.py, ps5/assessment.schema.json, ps5/schedule.py, ps5/tests/test_workflow.py, ps5/.gitignore. Do not change Task 1 files except fixing a concrete integration failure.
**Interfaces:** consume collect/canonical_url. Expose validate_assessment(result: dict, articles: list) -> None (raise ValueError for invalid output); assess(articles: list, prior: list, project: Path) -> dict; run(project: Path, input_path: Path|None=None, example_id: str|None=None, now: datetime|None=None) -> Path; scheduler due(now, successful_dates) is a testable pure function.

- [ ] Write tests for unprovided citations/ids, missing assessments, conflicting include flags, missing metric basis, unknown sections, malformed JSON, duplicate-day retry, no-news digest, lock contention, atomic persistence, failed assessment not marking history, Eastern timezone and DST, and before/after-9 catch-up.
```python
with self.assertRaises(ValueError):
    validate_assessment({'items':[{'source_urls':['https://not-in-input.test']} ]}, [])
```
- [ ] Run focused tests and capture expected missing-module failures.
- [ ] Implement JSON Schema requiring per-article assessments and digest items. Each item carries section (company_news, industry_news, cpp_watch, acquisition_watch), status (confirmed, official_process, reported_talks, attributed_speculation, strategic_hypothesis), headline, entities, category, importance, summary, why_it_matters, published_at, source_ids, source_urls, uncertainties and metrics. Metric fields: name, value, units, as_of, basis (nullable values explicitly unavailable). Each article has exactly one assessment (include, reason); a selected item must cite at least one included article. Require at least one selected-item reference for every included article. Empty arrays are valid. Future-acquisition hypotheses require explicit no-talks-established text in uncertainties. Validate all these constraints in Python as well as using CLI schema.
- [ ] Call `codex exec --sandbox read-only --ephemeral --output-schema SCHEMA -o RESULT -` with skill, articles and prior coverage sent on stdin. Discover CLI via shutil.which or installed app path; timeout 240 seconds, no shell=True. Request no tools and rely only on provided records. Use caller-owned temporary output path; log clean errors without auth contents. Keep result provenance (timestamp and skill SHA256).
- [ ] Persist runtime under ps5/data (gitignored): daily run inputs/results, digests/YYYY-MM-DD.md and history.json. Use flock nonblocking and atomic writes. A successful saved digest is authoritative on retry even if the history write was interrupted; no article is marked covered on failure. Program-owned URL dedup plus prior digest summaries to agent prevent repetition. Live empty input skips model and saves a transparent no-news result. A partial-feed digest must disclose missing sources. Historical --input replays are visibly marked historical and never update live history. Example ids validated as safe folder components; refuse overwrites. Save input.json and output.json plus provenance in examples/<id>.
- [ ] Render the four digest sections, including explicit no-new-CPP-update and no-supported-acquisition-candidate messages. Every item shows sources, evidence status and relevant metric caveats. CLI: `python3 ps5/news_digest.py [--input FILE --example-id ID]`; live mode without input. `--due` checks Eastern schedule and returns without collection when not due; `--check` validates prerequisites without a model call.
- [ ] Generate launchd configuration via `python3 ps5/schedule.py --print` or `--install`; --install writes ~/Library/LaunchAgents/com.maxchu.si212-news.plist with absolute executable/project paths, RunAtLoad, StartInterval 300, and logs under data. It must call --due. Do not install automatically during development; remove via --uninstall. Launchctl subprocesses must be argument lists. Catch-up needs awake/logged-in/network conditions explained in docs.
- [ ] Run all PS5 tests and commit `feat: assess and schedule daily news digests`.

## Task 3: User documentation and bound diagram

**Files:** Update ps5/README.md, ps5/workflow.bpmn and spec; create ps5/examples/README.md update if necessary. Do not modify CHANGES.md.
**Interfaces:** use Task 2 CLI; keep existing README headings exactly and diagram ids/layout.

- [ ] Document exact fresh-clone prerequisites, signed-in CLI, free-source limitations, commands, four output sections, paths, schedule install/uninstall/status and costs/account usage.
- [ ] Bind collect_articles to ps5/news_sources.py, assess_news to ps5/skills/assess-news/SKILL.md, save_digest to ps5/news_digest.py; add second-line labels and documentation. Preserve diagram ids. Draw history as part of the existing data store, with associations for prior coverage if needed. Use course layout/validation tools; never hand edit diagram positions.
- [ ] Update spec to exact program paths/state layout. Verify `python3 ps5/news_digest.py --check`, unittest suite, BPMN DI check and bpmnlint. Document actual results without claiming a live agent run or scheduler install happened if they did not.
- [ ] Commit `docs: explain and bind news workflow implementation`.

## Controller integration after implementation

Collect at least ten real public article inputs with titles, dates, links and bounded factual excerpts; mark content extent honestly. Run the actual assessment skill and preserve each real output, not an invented answer. Commit each example batch as it is produced. Show representative output to student and obtain their critique before making recordable improvements. Install requested local schedule only with authorized filesystem access and report verified status. Push only when authorized. Use course ready-to-submit check and identify missing student-owned baseline/record/attestation work; do not fabricate it.
