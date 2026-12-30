# Trend Intelligence

For **X and LinkedIn text with an image**, use [per-post keyword and trend research](../POSTS.md). [Native browser search](../BROWSER.md) can gather fresh posts on request. That route counts distinct authors in a dated sample. The video baselines below apply to clips only.

Open a saved post in the [local clip workflow](../production/MEDIA.md) to review the opening, transcript, screen text and comparison video.

Find posts that outperform a creator's usual reach and inspect the opening before choosing a reference. The `trends` command works offline with Node and Python 3.9+ (standard library). It requires no API account, browser, extension, running MCP server, model or paid service. It never refreshes a profile over the network.

```mermaid
flowchart LR
    A[Product research and local snapshots] --> C[Scoped collection]
    B[Optional OpenOutlier SQLite file] --> C
    C --> D[Compare with 12 prior posts]
    D --> E[Preliminary cumulative lift]
    D --> F[Matched organic 72h lift]
    E --> G[Hook and format library]
    F --> G
    F --> H[Research shortlist]
    I[Reviewed openings and local scans] --> G
```

## Run it

From a configured product checkout, with `agent` pointing to the shared `smm.mjs` file:

```sh
node "$agent" trends
node "$agent" trends --library /absolute/path/to/openoutlier.db
```

From the agent checkout, use `node smm.mjs trends --studio <slug>` for an existing private studio product. The library is optional on either command. Select a local database file explicitly. The reader uses SQLite read-only mode and queries posts and snapshots only for in-scope account IDs. It never calls the bridge. A repeat run recalculates the same input without accumulating copies.

Open the printed **trends/index.html** path. The file embeds its styles and makes no background requests. Clicking a source link opens the platform. **trends/report.json** contains the measured counts, denominators, IDs, source history, growth, exclusions and checkpoint scores. **trends/hooks.json** contains the annotated reference library, topic links and patterns. These outputs stay in the product workspace.

For automatic local updates, use the optional [Continuous Trend Watcher](../ops/WATCHER.md). A later offline run reads its scoped SQLite snapshots alongside the original sources. The watcher has its own live dashboard.

## Growth radar

Open **Growth radar** at the top of the offline trends report. It shows brand-linked TikTok and Reels videos from the past seven days with a precise publication time. Advertised videos are excluded. Unknown promotion stays separate from confirmed organic posts.

A card requires three precise readings from the same source. Each interval is 1–24 hours and the latest reading must be at most 24 hours old. Speed must increase by at least 1.5× from a positive rate with at least five more views. A rollback or conflicting reading breaks the comparison. The card shows all three times (UTC), both rates, absolute gain and any available benchmark. Speed and lift over the creator's median answer different questions.

Each author gets one vote per platform, format, placement and evidence class. A majority of that author's measurable examples must accelerate. One supporting creator is a lead. Two or more give a rising format. Structural signals still need visual review. A video can appear before anyone reviews its opening.

Use the exact platform and ID from the card. Keep the same product and library arguments for review.

```sh
node "$agent" trends --library /path/to/openoutlier.db --review tiktok:123456789123456 --decision save
```

- `save` keeps the source in the analysis list even when its growth slows. `snooze` defers it for 24 hours. `hide` moves it out of the queue. `reset` clears the decision. These choices change only the local report. No script, post or campaign is created.
- `new_alerts` counts new threshold crossings. Subsequent runs do not repeat a crossing. Another requires a measured slowdown followed by renewed acceleration at least 24 hours after the previous alert. Missing readings cannot rearm it. The latest 100 crossings and current decisions live in private `trends/radar-*.json` files. Only sources in the current scope are retained.
- The live watcher has a separate, direct-read radar and [optional count-only macOS notifications](../ops/WATCHER.md). Offline review decisions do not control the public watcher.

## OpenOutlier observation history

Use `trends --library` after each refresh of your local library. A run captures the current `posts.data.seenAt` for each validated post in scope. Repeat after at least an hour for a separate measurement. The source must have a new observation time. Three runs against an unchanged database still give one observation. The agent never fills missing times with import time.

OpenOutlier can timestamp changed `snapshots` at delivery. These legacy rows are counted as unverified and never treated as extra observations. Historical times that were never saved cannot be recovered. Repeated counts at distinct observed times are valid. The new private `trends/observations-*.json` keeps counters and promotion flags scoped to product, market, library path and library sync ID when present. Only the latest in-scope posts are retained on each capture. The files contain no caption text. An explicit different library starts a separate series. Without `--library` these files are ignored.

A live database is read through a read-only transaction. If SQLite cannot open a closed WAL file in read-only mode, the reader checks for absent sidecars and stable file identity, verifies a private temporary copy and removes it after use. If the source changes during copying, retry after sync or use a consistent SQLite backup.

`discover --library` searches captions from allowed accounts. `content --library` reads the same observed counters. These two commands do not extend the history. Promotion flags exclude a post from organic comparisons. A caption match alone cannot verify a scene. For a shared post ID across platforms use `platform:id` keys in hook-audit records and `production/signals/platform-id.json` for the corresponding scan. The trends reader ignores ambiguous unqualified evidence.

## Discover videos by keyword

Run once from the product directory. Use `node smm.mjs discover --studio <slug>` inside the agent checkout.

```sh
node "$agent" discover
node "$agent" discover --library /absolute/path/to/openoutlier.db --query "version history"
node "$agent" discover --query "version history" --query "restore a file" --channel reels
node "$agent" discover --public --query "version history" --limit 6
```

**Offline by default.** The first command indexes local profile captions, opening reviews, saved results and the latest discovery snapshot. The second restricts matching to the supplied queries. The third sends the supplied phrase to TikTok and Instagram and checks public profile metadata once. Only use public keywords. No browser session, cookies, API token, enrichment vendor or paid model is needed. No background task starts.

Use the product's topic keywords, `discovery.json` search terms and `topicTerms` aliases. Add optional context and account hints to the private `trend-sources.json` alongside existing fields.

```json
{
  "topicTerms": {"version history": ["file revisions", "restore a file"]},
  "relatedTerms": ["lost work", "backup"],
  "searchProfiles": [{"platform": "reels", "creator": "example"}]
}
```

- Match phrases with word boundaries, ignoring case, punctuation and spacing in hashtags. Multiword terms and explicit hashtags count as topic matches. Treat single words and related terms as adjacent ideas. Related terms are local filters. Up to 80 primary terms are indexed. Repeat `--query` to override the default set.
- With `--public`, try the first three queries per platform. Prefer authors of matching cards and saved results, then selected handles and name hints from the product's existing publisher and competitor lists. Skip accounts in the research library for profile expansion. Never visit publisher domains. A name match is a lead and requires identity review. Check up to eight additional profiles per platform by default (1–16), up to 20 posts each. TikTok profiles use local `yt-dlp`, public HTML uses `/usr/bin/curl`.
- Search pages may require login or return an empty shell. A restriction stops requests to that platform and pauses discovery there for 24 hours. An empty page can still leave public profiles available. Coverage is partial. The market field identifies the workspace and does not geo-filter public results.
- To use a saved results page, place `search-tiktok.html` or `search-reels.html` in the private product directory. Only readable video cards with an identifiable author can be indexed. No scripts execute. HTML file dates cannot establish view counts. Keep session data out of saved pages. Alternatively provide `search-results.json` as an array of objects with `url`, `creator`, `caption`, optional ISO `published` and optional integer `views` with ISO `measured`. Use canonical TikTok video or Instagram Reel links.
- Inspect `trends/discovery/index.html` and `report.json`. New means outside the current research library. Seven and thirty days are publication windows. Look for a lift of 1.5× or higher, read the evidence class and check ordinary examples. Search-selected results cannot supply the comparison group. Profile snapshots and local history supply up to 12 prior videos. Missing or early measurements can prevent a score. A lead cannot grant a brand affiliation, create planner evidence or schedule a post.
- After verifying an account and its relevance, use the existing private account configuration for future research. Discovery keeps its own snapshot and leaves `trends`, the watcher and the calendar independent.

## Run a one-time review

1. Choose the product, market, channels, search phrases and reviewed sources. Search by problem and task as well as by competitor. If public access is approved, use `node "$agent" watcher run --public` to check due profiles once. This respects existing cooldowns and creates no timer. Record unavailable accounts. Public search results need a verified permalink and a measured count before comparison.
2. Run `node "$agent" trends`. The first section checks the last seven days, then the last 30 including those seven. The window uses publication time. Review the matching terms and open the strongest and weakest examples. The table shows up to ten candidates per window. All decisions are in `report.json` under `review`.
3. The search matches product keywords and optional synonyms in reviewed local captions, opening descriptions and labels. Existing direction references also link a post to a topic. For example, in the private `trend-sources.json` add `"topicTerms": {"version history": ["file revisions", "approval history"]}`. The key must match a profile keyword. This is a local text search. Check newly collected posts without opening evidence manually.
4. Keep brand and topic relevance separate from creator reach. Compare each post with its author's prior 12. Report independent creators and include ordinary executions. A repeated signal needs two creators each at a median of at least 1.5× in the same group and window. Report unknown distribution, sparse coverage and unequal exposure. A single snapshot cannot prove acceleration or conversion.
5. End with one decision. Cite the original and a counterexample, explain the hook, identify what the product can prove and specify the success metric. When recent evidence is weak, label any historical adaptation as an experiment. Stop before scripting or calendar actions unless requested.

## Supply observations

Use existing local `intel.json`, `profiles.json`, `history.sqlite` and monitor readings. The source names refer to past measurements. An old export can contain values from a service without connecting to that service again. The optional library reader supports the local OpenOutlier schema with `posts` and `snapshots`. The same platform and post ID count once, with one observation per timestamp. Earlier input sources take precedence when counters conflict. Check the conflicts count before relying on a report.

For a new project, use the product's own `trend-sources.json` with reviewed accounts or manually recorded posts. Replace these illustrative values with the actual platform, handle, permalink and counts. Repeat a post with its original publication time and a new measurement time to track growth.

```json
{
  "accounts": [
    {"platform":"reels","creator":"example"}
  ],
  "posts": [
    {
      "platform":"reels","creator":"example","brand":"Example",
      "url":"https://www.instagram.com/reel/Example01/",
      "published":"2026-01-10T09:00:00Z","measured":"2026-01-13T09:10:00Z",
      "views":4200,"placement":"unknown","provider":"local review"
    }
  ]
}
```

- The account list also includes reviewed posts and `discovery.json` watch entries. Unlinked profile and library posts provide context for the median. Only supply `official: true` and a `brand` on an account if every library post should be attributed to that brand. Promotion status is independent. Never infer organic placement from the owner.
- Use `platform` equal to `tiktok` or `reels`. Specify `type: "carousel"` and measured `comments` for a carousel. Keep unknown counts blank. Supply a timezone for each timestamp. Date-only values can support a conservative screen.
- A library mirror adds no new evidence for a post at an already recorded time. For current trends, supply current snapshots. Retrieve them separately under the product owner's instructions. This command starts no polling or scheduling.

## Read the result

1. **Local collection.** The seven-day count uses publication dates. Older examples remain in the archive. The latest two comparable readings at least an hour apart give average growth per hour. Counter resets and imprecise timestamps cannot give a reliable speed.
2. **Outlier detection.** Divide the measured total by the median of the 12 immediately preceding eligible posts for that account, platform, post type and placement. Exclude paid posts and ambiguous publication order. Missing history, unmeasured baselines and zero medians yield no score. Tiers start at 1.5×, 2×, 5× and 10×. The screen uses totals measured after at least 72 hours and can include unknown promotion. The matched series uses explicit organic placement and the first reading within the hour starting at 6, 24, 48 or 72 hours, with the same checkpoint available on all 12 baseline posts. Early checkpoints stay diagnostic.
3. **Hook and format library.** Store reviewed `creator`, `platform`, `visual`, `level`, `hook`, `format`, `scene` and `lesson` in `hook-audit.json` under `records[post_id]`. The existing `kind` label is a fallback. Local frame scans supply text density, scene changes and brand hits in the first three seconds. They cannot establish what a scene means. Existing `direction.json` references add topics. Each creator contributes one median across all scored visual examples of a pattern, including ordinary posts. Two creators each at or above 1.5× at 72 hours confirm replication in this sample. Caption-only records never vote.

Run `node "$agent" research` separately to annotate the local shortlist. Only matched organic outliers can move ahead of the raw-view ranking, and only with a matching product and unchanged intel file. Refresh trends after changing other inputs. No report writes planner observations, scripts, attribution, calendar entries or approvals. Treat lift as a creative hypothesis. Measure conversion from your own attributed events.

## Verify offline

```sh
python3 -B -m unittest discover -s tests -p 'test_trends.py'
node --test tests/workspace.test.js
```

The CLI disables Python site packages and installs an audit hook to reject sockets and child processes. The test suite exercises both guards, cross-product isolation, replay, matched windows, missing data, paid posts, captions, carousels, independent creators and the shortlist handoff.
