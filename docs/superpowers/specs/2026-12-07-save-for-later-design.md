# Save for Later

Add a Save for Later button to every story card in the local dashboard, including Weekly Recap and company profiles. A Saved Stories tab lists bookmarked story cards in newest-saved order. A saved card offers Remove bookmark in every view where it appears.

## Workflow and state

The operator opens the dashboard, then saves or removes a story using its card. The browser program reads or updates a versioned bookmark list in local storage for the dashboard origin. It keys each bookmark by the original saved digest story ID so copies of the same card share one bookmark. A saved entry keeps the story snapshot, including its summary, evidence and original source links, so the browser can show it after it leaves the digest archive or recap. The Saved Stories tab reads the same list and can display entries independently of the daily digest response.

The feature uses the same browser profile and dashboard address across visits. It requires no account, external request or changes to the saved daily briefings. Repeated saves of the same story yield one entry. Removing a bookmark removes its saved copy and updates its controls. An empty list shows a plain empty state. If browser storage cannot be read or written, the dashboard communicates the failure and avoids claiming the bookmark was changed.

## Verification

Exercise saving, removing, reopening the dashboard with the same stored state, and displaying a story absent from the current digest response. Check that copies of a story share the same bookmark and that original source links remain available. Verify the empty view and unavailable-storage behavior.
