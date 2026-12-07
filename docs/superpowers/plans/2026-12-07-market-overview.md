# Market Overview Implementation Plan

**Goal**  
Display four U.S. index quotes beside attributed market reporting.

**Spec**  
[Market Overview](../specs/2026-12-07-market-overview-design.md)

- Add a market-news adapter using fixed RSS queries and the existing live collector. Keep publisher text and links, and classify index-specific drivers only when a clause explicitly links an index, its move, and a driver.
- Add a read-only endpoint in `dashboard.py` under the existing local host check. Return distinct results for partial and total feed failure.
- Add the Market Overview route and four provider widgets with quote links. Render headlines, publication times, attribution and excerpts. Abort the news request on navigation and keep independent quote and news states.
- Verify the collector contract and classification with fixed fixtures. Check route rendering and quote fallback, run the available test suite, and document the tab.
