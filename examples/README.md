# Examples

One folder per real input your workflow has run on, such as `examples/acme-intern/`, holding the
input as `input.<ext>` and what the workflow produced from it as `output.<ext>`. You need at
least ten. Commit each one when you run it, so the record shows the workflow running over the
course of the work. If an input has someone's personal details in it, replace them with made-up
ones first.

## News digest evidence

`verified-real-batch/` preserves a real Codex CLI assessment of ten dated public
source records. `article-01/` through `article-10/` preserve each input and its
actual selection from that same batch, with the derivation stated in provenance.
They are ten article examples, not ten independent model invocations. The inputs
contain bounded research summaries/excerpts and source links, not downloaded full
articles. These historical replays are labeled as such in their digests.

Each successful folder holds `input.json`, `output.json` and `digest.md`. Inspect
retrieval and publication dates, `content_extent`, execution time and skill hash
before using an example as evidence. A failed replay may instead contain
`failure.json`; preserve failures rather than writing replacement assessments.

For a new replay, provide a JSON object with an `articles` array. Every record
requires nonempty `id`, `title`, `url`, `source`, `retrieved_at`, `text` and
`content_extent` fields. Use unique ids; URLs are normalized and deduplicated.
`content_extent` must be `headline`, `excerpt` or `full_text`, reflecting the
actual supplied material. Include `published_at` when known, and distinguish an
unknown exact time from a verified publication time. Use only public material
and preserve attribution. From the assignments root:

```sh
python3 ps5/news_digest.py --input /absolute/path/input.json --example-id new-example
```

Choose an unused id containing letters, digits, hyphens or underscores, starting
with a letter or digit (maximum 80 characters). The program refuses to overwrite
an existing example folder, calls the assessment skill on supplied records and
leaves live daily history unchanged. Commit newly produced real evidence as it
happens. Review the output with the student before claiming improvements or
writing the student's own change record.
