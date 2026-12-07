# Market Overview

Add a Market Overview tab to the local dashboard for the S&P 500, Nasdaq Composite, Dow Jones Industrial Average, and Russell 2000. Show the latest level and available point and percentage moves relative to the previous close. Use the dashboard's existing TradingView integration and provide a direct quote link for each index. Show the provider's timing or market status where supplied, and explain that quotes may be delayed. If a widget is unavailable, keep its quote link accessible.

## Market coverage

Under the quotes, show recent market reporting with the published headline, source, publication time, excerpt when available, and an article link. Use a fixed set of public market-news RSS queries and the existing bounded feed collector. The local dashboard requests this data only when the operator visits Market Overview. The endpoint accepts no feed URL or search query from the browser. Feed failures are visible alongside any coverage returned.

Prefer coverage that reports a market move and a driver in the supplied headline or excerpt. Group it by named index only when the reporting identifies that index and links the move to the driver. Other relevant stories appear as broader market context. Display publisher attribution and source text. A driver unsupported by the available text is left unexplained. Include article timestamps so users can see when reporting predates a quote.

The user opens Market Overview, the browser requests quote widgets and market news independently, and the operator reads the two views together. This operation does not change the watchlist, bookmarks, or saved briefing archive. Quote and news failures have independent states, and navigation away cancels the browser's pending news request.

## Verification

Use fixtures to check the four index symbols, index-specific and broader article grouping, attribution and link preservation, stale article exclusion, and independent quote and news failures.
