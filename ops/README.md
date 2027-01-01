# Monitoring, attribution and feedback

Run commands from your product folder with Node.js 24+ and Python 3.9+. In standalone mode, use `python3 -m ops "$PRODUCT"` from the agent checkout in place of `node "$agent" metrics`. Set `PRODUCT` to the directory containing `product.json`.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" metrics run
node "$agent" metrics status
```

`run` reads local files by default. Add `--public` for a single public check. `status` also rereads exports, updates the report and shows the schedule. Open `metrics/index.html` or refresh the calendar. Back up `metrics/metrics.sqlite` and the CSV files with your profile. A malformed CSV rolls back that file's import, marks the report and returns exit code 2.

For frequent discovery and timed view measurements without sales or production actions, use [Continuous Trend Watcher](WATCHER.md). It runs independently of the daily job below.

## Schedule monitoring

On macOS, `node "$agent" metrics schedule --at 09:00` installs a daily local check. Append `--public` to enable direct public requests. Use `node "$agent" metrics stop` to stop the schedule while keeping history. Stop and reinstall to change the time.

The user LaunchAgent runs in an active session at local time when the Mac is available. Inspect `metrics/heartbeat.json` for the last scheduled result. Further automatic runs on a day with a public measurement only reconcile local files. Runs for the same product exclude one another. Use a single `run` with other schedulers.

### Scheduled storage

Installation creates a directory under `~/Library/Application Support/SMM-Agent/` keyed by product path. It moves `metrics/` there and leaves a symlink to keep one database. Include the target contents in backups. Before migrating, stop the job, copy the actual contents as a regular directory and reinstall the schedule on the new computer.

The background copy includes the worker, product name, market, link rules and selected public sources. Media, private recordings and accounts are excluded by default. Run `metrics status` after adding cuts or changing goals, sources or code to sync the worker, sources and codes. Each tick reads incoming CSV files directly.

## Choose competitors

The worker reads `accounts.json`, `discovery.json` → `watch` and `links.json`. Give each account a `creator` without `@`, `brand` and `platform` (`tiktok` or `reels`). Set `official` to true for brand accounts. List allowed mentions in `terms` for independent creators. Each run rotates through up to 16 profiles with 20 recent posts each and up to four individual links per platform. Discover and curate sources separately.

Public polling uses yt-dlp without cookies, sign-in or video downloads. Login requirements or rate limits stop remaining requests to that platform. Alternatively, import an authorized export into `metrics/observations.csv` using its generated header. Use the source timestamp for `measured` or `YYYY-MM-DD` when only the date is known. One post and timestamp make one observation. A new post is one first seen after the baseline snapshot. Compare growth rates over equivalent intervals.

The `ci` and `research` commands can use updated measurements. The scheduler leaves approved cuts intact.

## Attribute sales

For a campaign ad, [register the selected cut](../AD_SCRIPTS.md#send-one-cut-to-calendar-review) to create one primary code. The resulting card links to its row in the report. Each campaign placement is distinct even when another campaign uses identical media. The campaign name, revision, slot, take, KPI, package and source are in `metrics/summary.json` under the placement’s `campaign` field. Campaign results stay separate from weekly story rankings.

1. Optionally create `metrics.json` beside `product.json`. Set `channels` (defaults to `tiktok` and `instagram`), `destination` (your HTTPS checkout path), `parameter` (defaults to `campaign`) and `decimals` by currency (defaults to two). Without a URL, pass the code with the order directly.
2. Run `metrics run` after evaluation. Standalone cuts receive codes for enabled channels. Campaign cuts retain their selected channel and code. Verify that your product carries the code through checkout. A shared profile link without a code cannot identify an individual video. For a repost, use `metrics repeat <run> <new-label>`. Use the returned `run` for a campaign cut and the render directory name for standalone work.
3. Once live, record `code,post_id,published_at,views_7d` in `metrics/posts.csv` or use `metrics post <code> <post-id> <ISO-time> [--views N]`. Include the time zone. Wait seven days before supplying views. This records an existing publication.
4. Have your product or operator supply trusted UTF-8 events in `metrics/events.csv`. Write a temporary file and rename it into place. Use opaque event and order IDs. Exclude emails, keys, IP addresses, names, tokens and raw customer data. The file stays on disk. The database stores hashes of event and order IDs.

```csv
event_id,event,at,code,order_id,amount_minor,currency
```

| Event | Fields |
| --- | --- |
| `click`, `download`, `install` | Supply the first four fields. Leave the last three empty. |
| `paid` | Supply a confirmed order ID, positive amount in minor units and three-letter currency. |
| `refund` | Use a new event ID, the same order ID and currency, and the refund amount. |

Leave missing codes empty. Repeated identical rows are safe. The importer rejects duplicate payments for one order and incompatible refunds. Removing a row leaves imported history intact.

An exact placement code, post ID and confirmed publication time are required. The payment window starts at publication and ends just before day 30. Later confirmation recalculates attribution. Refunds reduce revenue even after 30 days. A full refund also removes the sale. Currencies stay separate. With `views_7d`, the report shows net sales per thousand views. Clicks, downloads and installs count only when supplied. A code establishes a match without proving causality.

SMM Agent reads your exports. It does not modify checkout, verify orders against external systems or connect to banking, payment or analytics APIs. Arrange a trusted export or enter verified events manually.

## How the plan changes

After each reconciliation, the agent checks weekly briefs and refreshes `metrics/feedback.json`. Run `metrics status` after creating or editing a week. The scheduler uses synchronized titles, keywords, hooks, slots and reference IDs. The calendar database stays in the project.

**Sales take priority.** Use confirmed posts aged 30–180 days with positive seven-day views. Divide sales after full refunds by total views, separately for each platform. A priority requires at least two distinct posts, 1,000 views and three sales. When both topics qualify, one must lead by more than 25% on a comparable platform. Conflicting channels preserve the order.

**Competitor growth can suggest an experiment.** With insufficient sales evidence, use explicit `refs`. Compare the latest two samples of the same post, creator and provider, 6–96 hours apart. The latest must be at most 48 hours old. Require at least 100 starting views and growth of at least 25 views and 5%. Exclude paid posts, ambiguous IDs, date-only samples and incomplete measurements. Unknown placement supports a hypothesis only. Use the highest daily gain per topic. Growth alone cannot swap two neighboring topics when both show a signal.

**Only one adjacent pair can swap relative to the original week.** Channel sets and times must match. Scripts, both hooks, references and captions travel with the story. Dates, times and day codes stay in their slots. Past dates, the next 24 hours, rendered stories, manual pins and the other half of a locked pair are protected. These editorial thresholds do not establish statistical significance.

**History survives recalculation.** Identical input creates no duplicate revision. A missed measurement preserves an existing experiment. Sufficient sales data can supersede it. Refunds trigger recalculation. Import errors or unmatched refunds pause changes. The `editorial_log` table stores decisions and dates. The interface shows the latest 14.

The calendar validates the original week's digest and all seven stories. Editing that source invalidates the previous permutation. Regenerate static exports with [the calendar exporter](../calendar/README.md#weekly-plans) and verify dates. Approvals, saved jobs and submitted posts stay unchanged. For 48 hours after calculation, `plan` can prioritize matching keywords for the requested channel. A topic priority alone cannot select a winning hook.

Optional `feedback` fields inside `metrics.json` control the rules. Set `enabled` to false to pause changes. List story slugs in `pin` or set `pinned` in the original brief. Map slugs to a shared topic in `groups` for repeat tests across weeks. The default uses one exact slug for A and B. Map keywords to objects containing `slug` and `refs` in `topics` even before you have a week.

## Automatic production

Weekly sales cuts require a [JTBD review](../ADVERTISING.md#jobs-to-be-done). Run `metrics produce` locally to see which input needs review. A missing review stops the build before narration and reports the JSON path. To use a reviewed story in the isolated scheduler, add `jtbd_reviews` to its approved recipe. Use the generated card’s `key` as the property name and the entire completed card as the value. Run `metrics status` to sync. The worker receives only authorized recipes. It never copies the product’s review directory. A change to the selected script, layout, profile or week requires a matching card.

This is opt-in. Create `autoproduction.json` beside `product.json` for prepared stories only. Replace the placeholder names and assets with your own.

```json
{
  "enabled": true,
  "stories": ["example"],
  "localVoice": true,
  "assets": ["media/set/desk.mp4", "media/set/icon.png"]
}
```

Use a [production recipe](../production/engine/README.md) in `recipes/example.json`. Add `scripts` with a `default` sequence and optional `sales`, `experiment` or `shift` sequences. The following fragment assumes a two-scene recipe. Set `seconds` in multiples of 1/30 second.

```json
{
  "scripts": {
    "default": [
      {"seconds": 3, "spoken": "@hook", "overlay": "Before", "action": "Show the original question"},
      {"seconds": 4, "spoken": "@cta", "overlay": "Try it", "action": "Show the action and URL"}
    ]
  }
}
```

- Match the scene count. Begin with `@hook` from variant A. Subsequent lines can use zero-based original blocks such as `@1` and `@2`, the profile's `@cta` or reviewed text. Only `VO` is supported. A local `recording` needs matching `expected` text. For synthesis, omit the recording and configure local voice. Use `week` to restrict a recipe and `notes` to describe the actual demonstration.
- Enable `localVoice` for background speech. The Mac copies installed voice dependencies once using APFS. List exact relative paths in `assets` for backgrounds, logos, sound, proof and cached performances. The worker gets only selected media, the profile, briefs, recipes and standard code. Studio extensions are restricted to their own studio product. Verify the local evaluator. Uncached portrait animation loads resources before opening the image or audio.
- Run `node "$agent" metrics status` after changes. The scheduler uses the latest synchronized snapshot. Use `node "$agent" metrics produce` to process the current revision without polling competitors. Enabled production also follows `run` and the daily tick. Changes to the profile, brief, recipe, assets, date or priority during a build cancel the save.
- Inspect `metrics/production.json`. A `needs_recipe` story lacks production authorization or preparation. A `failed` run retries on the next pass if the priority remains and more than a day is left. Completed runs in `metrics/produced/` include assets and `script.json`. Even a `held` result locks the date.
- To rework a held cut, change its recipe and run `metrics produce --rework <run-name>`. The worker verifies the earlier score, hashes, date and current assignment. It creates another version while preserving the old file. This path cannot replace an accepted cut.
- An encoded cut waiting for evaluation stays in `metrics/pending/`. After evaluator failure, rerun with the same inputs and the same `--rework` argument if applicable. The next run resumes evaluation. A missing audit keeps the cut out of the calendar.

Open `metrics/production.html` for internal previews including held cuts. Refresh the calendar to see eligible versions. It independently checks files and the current audit. Review requires at least 8/10 and zero blockers. Approval, scheduling and publication remain separate owner actions.
