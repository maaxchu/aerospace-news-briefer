# Weekly Watchlist Recap

Add a Weekly Recap tab to the local dashboard for catching up on developments across the current watchlist.

## Coverage and ranking

Use today and the previous six calendar days in America/New_York, based on each saved digest's date. Count each published digest with a matching assessment once, including days with no selected stories. Show the date range and the number of covered days out of seven.

Group saved stories by the currently watched companies they match. For each company, show up to five stories ordered by the saved importance rating (high, medium, low), then by newest digest date, then by original order within that digest. A story that matches multiple watched companies may appear under each one. Reuse the saved story summaries, ratings and original source links.

## Dashboard workflow

When the operator opens the local dashboard, the program reads the current watchlist and published daily briefings. It derives the recap in the existing dashboard response. The operator selects Weekly Recap to read the results. The view uses the same saved state and local access controls as the other dashboard tabs. It performs no news fetch, model call or write.

Show a clear message for an empty watchlist and for companies with no matching stories in the date window. Missing daily briefings reduce the coverage count. Saved-data errors use the dashboard's existing error handling.

## Verification

Verify both date-window boundaries, future-date exclusion, coverage for empty and missing digests, watchlist membership changes, ranking and source preservation. Verify that the tab renders grouped stories and an empty state from the dashboard response.
