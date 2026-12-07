# Daily aerospace and industrials news digest

## What it does

The daily digest covers a saved company watchlist and industrials, aerospace and
defense developments. The initial watchlist contains Archer Aviation, Kratos
Defense and GE Aerospace. `news_sources.py` collects bounded
RSS/Atom records; the signed-in Codex CLI follows `skills/assess-news/SKILL.md` to
judge importance and explain developments; `news_digest.py` validates the assessment
and saves a local briefing. The dashboard reads saved briefings and their validated
assessments. `workflow.bpmn` shows three workflows with independent triggers for
publishing the daily digest, editing the watchlist and reviewing the dashboard.

Every digest has four sections called **Company news**, **Industry news**, **GE
Aerospace–CPP watch**, and **Other acquisitions and potential deals**. Empty
sections say that no supported update was found. The acquisition watch distinguishes
explicit processes, reported talks, attributed speculation and strategic
hypotheses. Metrics preserve their units, dates and valuation basis; missing
facts stay unavailable. This is a sourced briefing, not buy/sell advice.

The briefing selects at most ten stories. Every input still receives an
include/exclude decision; a relevant story may be omitted for lower priority.
Summaries stay short so the daily assessment fits its execution time limit.

The default configuration uses a free Google News RSS search per watched company
plus three independent feeds over a rolling 48-hour window. Feed headlines/excerpts
are not full articles. Coverage is not
exhaustive, publishers may restrict linked pages, and missing feeds or invalid
dates are flagged. There is no paywall bypass. No news subscription or separate
model API key is required. Assessments use the signed-in Codex account's usage;
its plan, limits and any applicable charges still apply.

## How to run

From the root of this repository, use Python 3.9 or newer with
`America/New_York` timezone data, an installed Codex CLI and internet access.
There are no Python packages to install. Sign into Codex before running it;
`codex login` and `codex login status` are available when the CLI is on your PATH.
The program also finds bundled Codex executables in the supported macOS app paths.

Start the local dashboard from the repository root.

```sh
python3 dashboard.py
```

Open [the local dashboard](http://127.0.0.1:8765) while the command is running.
General News covers sector developments, Company News offers a company filter,
and Acquisitions separates the GE Aerospace–CPP watch, other active deals and
potential deals. In Portfolio, add a company by name and exchange-qualified
symbol such as `NYSE:GE`, optionally supplying aliases, or confirm a removal.
Changes affect collection and assessment the next time a daily run starts.
A newly added company may have no saved coverage until that run. Existing
assessments stay as published.

Open a company card to see its saved news and acquisitions separately, plus a
TradingView quote, chart with date ranges and available financials. Loading the
widgets sends the selected public ticker to TradingView. Chart timing and
financial coverage depend on the provider and symbol. If market data cannot
load, use the provider links on the company page. The dashboard shows the latest
saved digest date and flags when a newer digest is due. To diagnose a failed run,
check the failure and scheduler logs below.

## Weekly Watchlist Recap

Open **Weekly Recap** in the local dashboard to see up to five saved stories per
watched company from today and the previous six Eastern calendar days. The tab
shows how many of the seven days have saved briefings and keeps the original
source links on each story.

## Save for Later

Select **Save for Later** on a story card to keep its summary and source links
in **Saved Stories**. Bookmarks use the same browser profile and dashboard
address across visits. Select **Remove bookmark** to remove an entry.

## Market Overview

Open **Market Overview** for index levels and daily moves from TradingView and
recent linked reports about what moved the market. Quotes may be delayed. The
dashboard loads recent market coverage separately when you visit this tab.

To check prerequisites or run the live digest manually:

```sh
python3 news_digest.py --check
python3 news_digest.py
```

The check verifies files and CLI sign-in without collecting news or calling a
model. The second command collects and assesses now, then prints the digest path.
It returns an existing successful digest for the same Eastern date. Read the
printed Markdown file. Failed assessments publish no replacement digest and can
be retried. The program reads prior successful coverage, removes covered URLs,
and passes prior summaries to the agent to recognize repeated developments.
The agent receives only supplied records and prior coverage and is instructed
not to use tools; the CLI runs with read-only access and structured output. It
selects supplied source ids; the program attaches each valid id's exact original
URL before validating the complete assessment. Unknown source ids are rejected.

To preserve a historical run, prepare an input JSON containing an `articles`
array (see `examples/README.md`) and choose a new, unused evidence folder name:

```sh
python3 news_digest.py --input /absolute/path/input.json --example-id historical-01
```

This writes `examples/historical-01/`, labels its digest as historical and
leaves daily coverage history unchanged. Existing example folders are refused.
Do not use a historical replay to represent today's news.

On macOS, preview, install, inspect or remove the optional local schedule:

```sh
python3 schedule.py --print
python3 schedule.py --install
launchctl print "gui/$(id -u)/com.maxchu.si212-news"
python3 schedule.py --uninstall
```

Installation copies the required digest programs, config, schema and skill to
`~/Library/Application Support/SI212News/runtime`, then writes and loads
`~/Library/LaunchAgents/com.maxchu.si212-news.plist`. The background job runs
from that runtime. The installer copies missing state while preserving existing
runtime dates and source files. Run `--install` again after changing Python,
moving the clone, or editing the scheduled code, config or skill. Uninstalling
removes the job and keeps its runtime files and shared data.

The job checks on login and every five minutes, running once after 9 a.m.
America/New_York, including daylight-saving changes. It catches up after sleep;
it cannot run while the Mac is off, asleep, logged out or offline. A lock prevents
overlapping runs. Inspect the last exit status with the `launchctl print` command.
To make the same due check manually:

```sh
python3 news_digest.py --due
```

Implementation checks: `python3 -m unittest discover -s tests -v`.
Passing checks alone do not establish a successful live assessment or an installed
schedule; inspect their saved evidence/status separately.

## Where its data lives

The shared data directory defaults to `data/`. Installing the schedule
sets `data/runtime.json` to point the source checkout at
`~/Library/Application Support/SI212News/runtime/data/` so manual daily
runs, the dashboard and launchd see the same watchlist and saved results.
The dashboard reads the latest 30 published dates that have matching outputs.

| Path | Contents and use |
| --- | --- |
| `config.json` | Live feed configuration read by collection; edit this to adjust sources. |
| `assessment.schema.json` | Required assessment structure, checked before publication. |
| Shared data → `watchlist.json` | Saved companies and aliases. The initial defaults apply until a watchlist exists. An empty saved list stays empty. |
| Shared data → `runs/YYYY-MM-DD/input.json` | Collection records, content extent, retrieval times, errors and already-covered records. |
| Shared data → `runs/YYYY-MM-DD/output.json` | Validated assessment, selection reasons and execution/skill provenance. Written before publication. |
| Shared data → `digests/YYYY-MM-DD.md` | Published digest, dated in Eastern time. Its existence marks a successful daily run. |
| Shared data → `history.json` | Successful dates, covered URLs and prior summaries. The program reconstructs them from published digests and saved outputs when a run starts. |
| Shared data → `run.lock`, `watchlist.lock` | Locks for concurrent daily runs and watchlist writers. |
| Shared data → `failures.jsonl` | Failure stage/error log. The run folder also gets `failure.json` when available. |
| Shared data → `scheduler.log`, `scheduler-error.log` | launchd's standard output and error logs. |
| `examples/<id>/` | Committed historical input, actual output and digest, or an honest failure record. See its README. |

Runtime state stays outside version control. The agent's temporary structured
result is read and validated before the program writes the retained output.
Credentials remain in Codex's account storage, outside this repository; the
machine-specific schedule stays outside Git. Keep the shared data directory to
preserve the watchlist and repeat coverage history when moving the checkout.
