---
title: Aerospace News Briefer
---

# Aerospace News Briefer

The Aerospace News Briefer is a local workflow for readers who follow aerospace, defense, and industrial companies. It collects recent reporting, assesses which developments are worth following, and publishes a daily digest with source links. Readers can manage a watchlist, catch up in Weekly Recap, save individual stories, and view major U.S. indices beside attributed market coverage.

## Workflow diagram

[![BPMN diagram showing digest publication, watchlist editing, and dashboard review](workflow.png)](workflow.png)

## Who does each step

The operator maintains the company watchlist and reviews the output. Python collects headlines and excerpts, then gives that material and prior coverage to a Codex agent. The agent selects developments and explains why they matter. Python validates the assessment and publishes the digest. This lets the agent exercise judgment while the program enforces a predictable output format. [Assessment skill](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/skills/assess-news/SKILL.md) · [Digest runner](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/news_digest.py#L124)

## What triggers it

A macOS launch agent checks on login and every five minutes. The digest is due after 9 a.m. Eastern if the day has no successful run, which allows a missed morning run to catch up after sleep. The operator can also open the dashboard on demand, independently of digest generation. [Schedule and due check](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/schedule.py#L23) · [Dashboard workflow](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/workflow.bpmn#L143)

## Where state lives

The local data directory holds the watchlist, dated Markdown digests and corresponding run outputs. The dashboard reads published pairs, and the runner uses saved outputs to reconstruct coverage history. The browser stores bookmarks separately, so a saved story can outlast its appearance in the recap. [State directory](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/news_state.py#L10) · [Dashboard reader](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/dashboard.py#L45) · [Bookmark implementation](https://github.com/maaxchu/aerospace-news-briefer/commit/822bd25)

## What each part can access

The collector reads configured public feeds. The assessment runs in a read-only sandbox using supplied article records. The program maps selected source IDs back to their original links. The dashboard binds to loopback and checks the browser origin and token for watchlist edits. Those boundaries give the agent enough context to assess coverage and keep local writes in the program. [Collector configuration](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/config.json) · [Agent invocation](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/news_assess.py#L147) · [Local dashboard server](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/dashboard.py#L115)

## How failures are handled

The workflow records failures by stage and only publishes after validation succeeds. A later due check can retry while the previous digest stays available. On Market Overview, quote and news loading are independent, so a failed news feed can be reported beside available quotes and direct provider links. [Validation and publishing](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/news_digest.py#L124) · [Market Overview](https://github.com/maaxchu/aerospace-news-briefer/blob/2590ad9720083eb0caa583da2ef56493baca248a/web/app.js#L650)

## The two rounds

- **Weekly Watchlist Recap** brings together ranked stories for each watched company from the most recent seven days. It shows how many days have saved briefings and keeps the original source links. [Spec](https://github.com/maaxchu/aerospace-news-briefer/blob/4191c7b/docs/superpowers/specs/2026-12-06-weekly-watchlist-recap-design.md) · [Plan](https://github.com/maaxchu/aerospace-news-briefer/blob/34de585/docs/superpowers/plans/2026-12-06-weekly-watchlist-recap.md) · [Implementation](https://github.com/maaxchu/aerospace-news-briefer/commit/80ef8c4)
- **Save for Later** lets readers bookmark individual stories and revisit their summaries and links under Saved Stories, even after the stories leave the recap. [Spec](https://github.com/maaxchu/aerospace-news-briefer/blob/ad582da/docs/superpowers/specs/2026-12-07-save-for-later-design.md) · [Plan](https://github.com/maaxchu/aerospace-news-briefer/blob/1fd3e44/docs/superpowers/plans/2026-12-07-save-for-later.md) · [Implementation](https://github.com/maaxchu/aerospace-news-briefer/commit/822bd25)
