# Portfolio watchlist and separated news dashboard

The student approved the design on November 18. The dashboard, watchlist and
shared background runtime are implemented.

## Purpose

Extend the approved local PS5 news workflow with a browser dashboard. The student
requested a portfolio tab for companies they watch, a clickable page for each
company with stock chart, key financials and that company's news, and clear
separation of general news, company news and acquisitions.

This is a watchlist rather than a brokerage account. Do not introduce trading,
account connections, positions, portfolio returns or fabricated market values.
Keep source, programs, skill changes and run evidence under ps5. Preserve existing
digests and historical examples. Do not publish the assignment to a hosted Site.

## Dashboard navigation

Four clearly separated top-level tabs:

1. General News: industrials, aerospace and defense developments across the sector.
2. Company News: ordinary business developments for watched companies, with a
   company filter. Acquisition items belong in Acquisitions instead.
3. Acquisitions: confirmed or announced transactions, the dedicated GE
   Aerospace–Consolidated Precision Products watch, and possible future deals.
   Visually separate CPP, other active deals, and potential acquisitions. Keep
   official processes, reported talks, attributed speculation and strategic
   hypotheses labeled; never present a possibility as a completed transaction.
4. Portfolio: a persistent watchlist of companies with an add-company form and
   remove controls. Start with Archer Aviation (NYSE:ACHR), Kratos Defense
   (NASDAQ:KTOS) and GE Aerospace (NYSE:GE). Entries open company detail pages.

Each story has one top-level news destination, even if it concerns several
companies. A company detail page can show company-filtered news and deals in
separate sections; that filtered view does not change the original category.
Show the digest date and when it was generated. Use honest empty/stale states.

## Company page

- Company name and exchange-qualified symbol.
- Interactive stock chart with date-range controls.
- Key financials using the external provider's available metrics and tables.
  Aim to expose valuation, revenue, earnings, EPS, profitability, cash and debt
  where available. Do not promise every metric exists for every security.
- Company news from the locally saved, assessed digest history.
- A separate company acquisition section, including CPP updates on GE's page.
- Source links and date labels; no simulated prices or invented financials.

Use official TradingView embed widgets for charts, symbol information and
fundamentals, retaining required attribution. Market-data freshness and coverage
are provider-dependent and must not be described as guaranteed real-time.
Loading a widget sends the selected public ticker to TradingView; the portfolio
contains no holdings or private account data. If the provider is blocked, offline
or lacks the security, explain that data is unavailable and provide a direct
provider link. News remains readable without the widgets.

Official references checked November 18, 2026:
- https://www.tradingview.com/widget-docs/widgets/charts/advanced-chart/
- https://www.tradingview.com/widget-docs/widgets/symbol-details/fundamental-data/

## Watchlist and workflow behavior

Adding/removing a company changes future company-feed collection and the agent's
matching rules, rather than merely changing a display card. Adding a company does
not pretend that older digests already contain coverage for it. Explain that its
news fills after the next run. Accept a company name plus exchange-qualified
symbol, validate formats, disallow duplicate symbols, and save changes atomically.
An unsupported market-data symbol must not crash the dashboard or invent values.

The diagram shows three independently triggered pools, each with HUMAN operator,
AI AGENT and PROGRAM lanes. One watchlist run starts when the human chooses a
company to add or remove in Portfolio. The program validates and saves the
change to the shared watchlist. Duplicate symbols are rejected. Defaults apply
only when no watchlist file exists, and an empty saved list stays empty.

One daily run begins when the 9 a.m. Eastern digest becomes due. Collection
reads the saved watchlist once and passes the same in-memory snapshot to
assessment. Portfolio edits made after that snapshot take effect on the
next run. The program publishes validated results and the dated digest to
shared data, then updates history. The independent industry and CPP searches
continue regardless of the watchlist.

One dashboard viewing run starts when the human opens the local page. The
program reads the saved watchlist and published runs. The human can browse
the briefing, or open a company page to review its news, acquisitions and
available market data. The browser requests the selected ticker's widgets from
TradingView only on the company page.

## Local implementation boundary

Run `python3 ps5/dashboard.py` from the assignments root and open
`http://127.0.0.1:8765`. The Python standard-library server binds to IPv4
loopback and serves the buildless dashboard assets under `ps5/web/` and the
explicit JSON routes. The four tabs and company detail pages use hash navigation.

API responses read saved assessments and watchlist state. Writes are restricted
to validated watchlist changes, with same-origin checks and bounded request size.
Render article strings as text rather than executable HTML. News viewing and
watchlist editing do not launch a model call on every page view.

| API route | Data and behavior |
| --- | --- |
| `GET /api/state` | Watchlist, news items from the latest 30 dates with both a digest and assessment, latest digest date and timestamp, freshness status and write token. |
| `GET /api/company?symbol=NYSE%3AGE` | The watched company and its separate saved news and acquisitions lists. |
| `POST /api/watchlist` | Add a company with `name`, `symbol` and optional `aliases`. |
| `DELETE /api/watchlist` | Remove a company by exchange-qualified `symbol`. |

The API gives each story one dashboard category and groups deals as CPP, active
or potential. A company match requires an explicit assessed entity matching its
name, exchange-qualified symbol or unambiguous alias. Dashboard classification
and current watchlist edits leave the published assessment files intact. The
same-origin JSON writes also require the server's write token.

Style: readable financial briefing, clear navigation, restrained navy/teal
accents, responsive cards and generous spacing. Company pages should have a
clear back link and remain usable on a narrow screen.

## Acceptance checks

- All four tabs work, including reload/direct navigation and keyboard access.
- Company add/remove persists across server restarts; defaults appear only when
  no watchlist has been saved. Removing all companies does not restore defaults.
- Every company card opens the matching chart/financial/news page; exchanging
  companies cannot leave the prior symbol's widgets or news visible.
- Acquisition stories never appear in the general/company top-level news tabs.
- CPP and speculative future deals remain visibly distinct from other news.
- New companies enter the next collection/assessment run, and old outputs are
  not silently rewritten or assigned unsupported entity links.
- Offline/unsupported widget behavior is explicit; no sample financial numbers.
- Existing collection, citation, history, locking and schedule tests still pass.
- Validate the revised BPMN and visually verify desktop and narrow layouts.

## Shared runtime and verification

The original job's background read of the Documents checkout was denied by macOS.
`python3 ps5/schedule.py --install` now installs the named digest programs,
config, schema and skill in `~/Library/Application Support/SI212News/runtime`
and loads the job from there. The source checkout's `ps5/data/runtime.json`
points to the runtime's `data/` directory so the local dashboard, manual digest
and schedule share watchlist and daily results. The installer preserves existing
runtime data and source files. Reinstalling refreshes the copied files, and
uninstalling removes the job while retaining its data.

The installed job exited successfully and published the November 18 daily digest.
The source dashboard API served the saved results from shared data. The dashboard
shows when a newer digest is due, and the shared failure and scheduler logs
provide run diagnostics. The installation used the narrower runtime directory
with existing macOS permissions. Desktop, narrow-screen and TradingView browser
checks remain unverified because browser control was unavailable.
