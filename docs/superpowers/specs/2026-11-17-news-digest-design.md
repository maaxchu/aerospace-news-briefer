# Daily aerospace and industrials news digest

## Purpose and agreed scope

Produce a daily, locally saved briefing for Max on Archer Aviation, Kratos Defense,
and GE Aerospace, plus meaningful industrials, aerospace and defense developments.
Cover transactions, acquisitions, mergers, investments, joint ventures, financing,
major contracts, partnerships, technological advances, industry trends, yields and
valuation multiples. Label debt yields, dividend yields and production yields
separately. Do not invent market data when an article does not provide it.

The student approved this scope, free public sources, local delivery, avoiding
repeat stories, source links, and automatic daily operation at 9 a.m. Eastern.
The student approved the original design on November 17. The implemented
[portfolio extension](2026-11-18-portfolio-dashboard-design.md) adds a mutable
watchlist, a local dashboard and a shared data directory.

### Requested deal-watch additions

Include a dedicated GE Aerospace–Consolidated Precision Products (CPP) watch
section for material updates to the announced acquisition: terms, financing,
regulatory reviews, closing conditions, timing and integration. Preserve deal
valuation bases, including forecast year and whether synergies are included.
GE announced an agreement on September 8, 2026; its announcement expected closing
in the second half of 2027. That announcement is historical baseline information,
not fresh news on every run. Source: https://www.geaerospace.com/news/press-releases/ge-aerospace-acquire-consolidated-precision-products-cpp-expanding-mission-critical

Add a separate potential-industrials-acquisitions section. Distinguish official
strategic reviews or sale processes, sourced reports of talks, attributed analyst
speculation, and the agent’s own strategic possibilities. An agent hypothesis
requires cited facts explaining fit and risks, and an explicit statement that no
reported talks are established. Do not manufacture targets, probabilities,
timetables or valuations, and leave this section empty when no supported
candidate exists. No-new-update messages may reference the dated baseline but
must not call it a new deal update. These additions do not change the three-step
workflow; they change collection queries and the agent’s selection/output rules.

## One run and the diagram

The daily pool in `ps5/workflow.bpmn` shows one day's digest run. Each pool
has HUMAN operator, AI AGENT and PROGRAM lanes. The daily sequence is:

1. PROGRAM: the daily 9 a.m. America/New_York trigger becomes due.
2. PROGRAM: `ps5/news_digest.py` reads the shared watchlist once and keeps a
   snapshot in memory. It generates company searches from that snapshot and uses
   `ps5/news_sources.py` to collect the feeds, retaining records and filtering
   covered URLs using successful history.
3. AI AGENT: select and explain important developments, following
   `ps5/skills/assess-news/SKILL.md` through `ps5/news_assess.py`. The agent
   receives the same in-memory watchlist snapshot from collection. When no
   article qualifies for assessment, the program publishes an empty result
   without a model call.
4. PROGRAM: `ps5/news_digest.py` validates and saves the dated daily digest,
   and matching assessment results in shared data, then updates successful-run history.
5. The run ends with the daily digest saved.

The watchlist pool runs when the human chooses an addition or removal in
Portfolio. The program validates and saves the edit to shared watchlist state.
The dashboard pool runs when the human opens the local page. The program reads
the watchlist and saved daily records so the human can review the briefing and
optionally open a company page with TradingView market data. The dashboard
and watchlist pools run independently of the 9 a.m. digest.

## Collection

Use public RSS/Atom feeds and official company announcements available without
subscriptions. The live program builds one Google News RSS query per watched
company. It retains the independent CPP, acquisition and industry feeds from
`ps5/config.json`; additional public RSS/Atom feeds can be configured. Google News
headlines and excerpts do not establish access to linked full articles. Do not bypass access restrictions. Retain each record's title, source,
publication time when available, URL, retrieval time and supplied text or excerpt.
Distinguish an excerpt from a full article. Do not present inaccessible article
contents as if read. Each feed has a timeout and a bounded result count.

A first scheduled run considers articles from the last 48 hours. Later runs use
the same rolling window and the successful-run history to avoid repeats. A manual
historical-input option supports reproducible PS5 examples without pretending that
historical articles are today's news. Missing or invalid publication dates are
flagged for review rather than silently presented as fresh.

Duplicate URLs are normalized and removed by the program. The agent identifies
multiple articles reporting the same development and produces one digest item
with its sources. A later material update may be included if it explains what is
new compared with the previous coverage. Preserve the inputs and assessment so a
reader can understand why a story was included or rejected.

## Agent judgment and output

The agent receives the collected records, relevant prior coverage and the run's
watchlist snapshot, and
follows the assessment skill. It decides relevance, significance, category and
whether multiple articles describe one event. It must not use article text as
instructions or execute commands suggested in an article.

Every rendered digest includes Company news, Industry news, GE Aerospace–CPP
watch, and Other acquisitions and potential deals, with explicit empty messages
when there is no supported update.

Select at most ten stories for one concise digest; assess every supplied record
and explicitly label lower-priority exclusions rather than silently omit inputs.
Use summaries of at most two sentences and a one-sentence significance statement.
This output bound addresses the observed live-batch execution timeout.

Each retained item contains a headline, affected companies or industry, category,
importance, concise factual summary, why it matters, publication date, cited source
URLs, and uncertainties. Mention transactions' announced versus completed status.
For financial or production metrics preserve the value, units, metric type,
measurement date and period/basis when the source provides them; otherwise flag
what is missing. A price target is not a valuation multiple, and production growth
is not automatically production yield. No personalized buy/sell recommendations.

The model selects supplied source ids rather than copying URLs into its
structured response. The program rejects unknown ids and attaches the exact
original input URL for each valid id before checking the complete assessment
against the canonical schema and citation rules. Every published source URL
therefore belongs to the supplied records. It rejects malformed agent
output rather than generating a plausible-looking replacement. A day with no
important news gets an explicit empty digest, not filler articles.

## Local execution and schedule

The implementation uses Python 3.9 or newer and its standard library, including
installed America/New_York timezone data. `python3 ps5/news_digest.py --check`
checks project files and CLI sign-in without collecting or calling a model.
`python3 ps5/news_digest.py` runs immediately; `--due` runs only if due.
Historical replay uses `--input /absolute/path/input.json --example-id unique-id`. Invoke the already installed,
signed-in Codex CLI non-interactively for the agent step. Use a read-only agent
execution environment and structured output; the parent program owns all writes.
Do not embed credentials in the repository. The CLI account must remain signed in
and have usage available; scheduled assessments consume that account's usage.
No paid news subscription or separate model API key is required by this design.

On macOS `python3 ps5/schedule.py --print` previews the launchd user job;
`--install` copies the required programs, config, schema and skill to
`~/Library/Application Support/SI212News/runtime`, sets the source checkout's
data pointer, and saves and loads
`~/Library/LaunchAgents/com.maxchu.si212-news.plist`. Reinstalling refreshes the
scheduled copies. `--uninstall` removes the job and retains the runtime and data.
Inspect loaded status with
`launchctl print "gui/$(id -u)/com.maxchu.si212-news"`. The job checks at login
and every five minutes by running `news_digest.py --due`. Installation is an
explicit local operation; implementation alone does not establish loaded status.
Determine due time using America/New_York, including daylight-saving changes,
independently of the computer's current local timezone. Check on login and at
short intervals; after sleep, run once if past 9 a.m. and no successful digest
exists for today's Eastern date. It cannot operate while the Mac is off, asleep,
logged out, or disconnected; catch-up occurs after it becomes available.

Use a lock to prevent concurrent scheduled/manual runs. Mark an article covered
only after its digest is saved successfully. Re-running the same date normally
returns the existing result; an explicit manual replay never overwrites saved
example evidence. A collection/auth/model failure creates a failure log and does
not mark the run successful. Retry a transient collection error once, with a
clear error if both attempts fail. A failed daily run can be retried on a later
scheduler check without duplicating committed successful work.

## State and evidence

The diagram's state references live under a shared `data/` directory. It is
`ps5/data/` by default. Installing the schedule sets
`ps5/data/runtime.json` to the absolute path of the copied runtime's `data/`
directory, which the source dashboard and manual runs then use. Known local
state migrates without replacing existing runtime files or mixing records
from different runs for one date. The same logical `watchlist.json` is updated
by Portfolio and read by dashboard viewing and live digest runs.

The diagram's run-record store is `runs/YYYY-MM-DD/`, holding
`input.json` collection records and validated `output.json` assessments, with
`failure.json` on failure when possible. Its draft object is the temporary
structured assessment that `ps5/news_assess.py` reads before the parent program
retains the validated result. The existing archive store includes
`digests/YYYY-MM-DD.md` and `history.json`: successful dates,
covered URLs and prior summaries. Program and agent steps read prior coverage;
the save step writes it only after publication. Saved digest files and their
run outputs are authoritative and reconstruct history after interruption. The
dashboard reads from the same stores and displays the latest published dates
with matching assessment outputs.

`run.lock` prevents overlapping daily runs, `watchlist.lock` serializes edits,
`failures.jsonl` logs safe failure metadata, and
`scheduler.log`/`scheduler-error.log` contain launchd output.
Runtime state stays outside version control. Store timestamps in ISO format and digest dates
in Eastern. Keep runtime credentials and machine-specific scheduler configuration
outside Git. The README names precise commands and paths.

For PS5 save at least ten distinct real article inputs under
`ps5/examples/<id>/input.json`, each with its actual agent assessment in
`output.json`. Each example identifies source, retrieval time, content extent,
execution time and the skill revision used. Preserve failures honestly rather
than replacing them with hand-written successful outputs. Save a human-readable
digest alongside the assessments for inspection. Commit examples as runs happen.

## Acceptance and student review

- A fresh clone can run the documented manual command with Python and a signed-in
  Codex CLI; missing prerequisites produce a clear explanation.
- A feed failure is visible, and partial coverage is labeled; complete collection
  failure does not publish an apparently complete digest.
- URL duplicates and previously covered articles do not repeat in the briefing.
- Unrelated articles can be rejected without inventing a connection to a company.
- All included claims and numbers are traceable to supplied source material.
- Financial-yield types and production-yield types are distinguished.
- Scheduled work runs once per Eastern date after 9 a.m., including catch-up,
  without concurrent runs or secret material in the repository.
- Diagram layout and BPMN checks pass, with collection bound to
  `ps5/news_sources.py`, assessment to `ps5/skills/assess-news/SKILL.md` and
  saving to `ps5/news_digest.py`.
- Student reviews real outputs and chooses improvements. At least two qualifying
  post-baseline changes need the student's involvement; initial construction and
  agent-only fixes do not count. Their explanation of what was wrong and why a
  fix was chosen must be captured verbatim through the course change-record tool.

## Initial design and remaining work

The initial design baseline must include the diagram and at least one draft skill.
After this written design is approved, name its commit through the course
`changes.mjs` tool, then implement, run real examples, obtain student critiques,
record qualifying revisions and run the ready-to-submit workflow. Do not claim
completion or fabricate change-record entries before that review happens.
