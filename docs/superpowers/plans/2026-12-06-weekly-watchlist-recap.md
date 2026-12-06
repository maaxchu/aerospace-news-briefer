# Weekly Watchlist Recap Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task by task.

**Goal**  
Add a rolling recap of saved coverage to the local dashboard.

**Architecture**  
Extend the existing read-only dashboard response with a recap built from published digest and assessment pairs. Render it with the existing navigation and story cards.

**Tech stack**  
Python standard library, HTML, browser JavaScript and unittest.

**Spec**  
[Weekly Watchlist Recap](../specs/2026-12-06-weekly-watchlist-recap-design.md)

## Task 1. Build the dashboard recap

- [ ] Add a regression test in `tests/test_dashboard.py` using existing temporary-project fixtures. Freeze Eastern time and seed digests on both boundaries, outside the window, in the future, and on an empty but covered day. Assert count, ranking, watchlist membership and original sources.
- [ ] Run the test to verify that the response currently lacks `weekly_recap`.
- [ ] In `dashboard.py`, use the existing published-day scan to collect coverage dates and matched stories. Return `weekly_recap` with `start_date`, `end_date`, `covered_days`, and `groups` containing `company` and `stories`. Stable-sort by importance so the existing newest-digest and item order breaks ties. Cap each group at five.
- [ ] Run the recap regression test and existing non-network tests.

## Task 2. Display and document the recap

- [ ] Add the Weekly Recap navigation link in `web/index.html` and route in `web/app.js`. Render the window and coverage count, then company sections with existing story cards and empty states.
- [ ] Document where to find Weekly Recap in `README.md`.
- [ ] Check JavaScript syntax, exercise the route with a saved-response fixture, and run the Python suite. Commit the implementation after this plan commit.
