# Competitor intelligence

Run `node ../SMM-Agent/smm.mjs ci` from the product folder for an offline report. The collector uses Python 3.9+, SQLite and system curl. Public post collection needs yt-dlp on `PATH`. It reads metadata without browser cookies, video downloads, paid API calls or publishing.

## Choose sources

For direct commands from the agent checkout, set `PRODUCT` to the absolute `directory` returned by `status`. The first command uses local files. The second opts into public requests. Each flag works independently.

```sh
python3 -m ci "$PRODUCT"
python3 -m ci "$PRODUCT" --discover --watch --refresh
python3 -m unittest discover -s tests -p 'test_*.py'
```

`discovery.json` starts with empty `searches`, `sites` and `watch` lists. Review any changes to this configuration before running requests.

1. **Discover candidates.** Add `term` and `entity` (`software` or `macSoftware`) to each search and use a two-letter market. `--discover` queries [Apple Search](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/Searching.html). Products sharing a publisher domain can merge. App ID is the fallback. For Google results, Codex can supply a Serpstat snapshot in `serpstat.json` with `se`, `date` and `results` containing `query`, `url` and `position`. The collector spends no Serpstat quota. It excludes the profile's `site` and `excludedDomains`.
2. **Verify sites.** Add reviewed `brand` and `host` pairs to `sites`. Discovery checks homepages for social links. A missing link leaves account ownership unresolved.
3. **Watch creators.** `--watch` checks discovered TikTok profiles and selected creators, up to 20 posts per profile by default. Third-party posts require a matching mention in `terms`. Other posts await review. `official` indicates a site association. Failed checks retain the previous counters and date.
4. **Refresh posts.** `--refresh` checks up to 25 URLs from `links.json` by default. Supply `creator`, `brand` and `url`. For external measurements also supply `views`, `source`, `provider` and `measured`. Login prompts or rate limits stop requests to that platform. Keep missing counts unknown and platform totals separate.
5. **Review evidence.** Rank views per platform. Codex can add `title`, `kind`, `summary`, `test`, `level` and `source` in `notes.json` keyed by `tiktok:ID` or `reels:SHORTCODE`. Absent notes leave only available captions or counters. Revisit `editorial.json` hypotheses when measurements change.
6. **Read outputs.** Open `report.html` or use `intel.json` and `research.csv`. `history.sqlite` records source timestamps and deduplicates snapshots. Cumulative views alone cannot recover a 72-hour baseline, traffic type or sales. Use a separate workspace for a new product.

## Compare formats

For `plan`, supply one post per row in the product's top-level [observations.csv](../templates/observations.csv). Preserve the headers. The [synthetic rows](../examples/quickstart/observations.csv) illustrate the structure. Keep `research.csv` and `metrics/observations.csv` separate.

- Match `platform` (`tiktok` or `reels`), `market`, a `creator` listed in the profile and a `topic` matching a profile keyword, ignoring case. Use `demo`, `pov` or `before_after` for `format`. Supply the post URL as `source`. Document the measurement date and method separately.
- Keep `post_id` unique per market and platform. The last matching row wins. Leave unknown values blank.
- Use `placement=organic`, `age_hours=72` and measured `views`. Provide a positive `baseline_median` based on at least ten previous comparable posts from that creator on the same platform at the same age. Record the count in `baseline_n`.
- For each topic and format, the planner computes median views relative to baseline per creator. It ranks by the number of creators reaching 1.5×, then by median lift across creators. Without eligible rows, it proposes a hypothesis without a numerical score.

## Import OpenOutlier data

[OpenOutlier](https://github.com/codelasak/openoutlier) supports a browser workflow, [CSV format](https://github.com/codelasak/openoutlier/blob/main/src/metrics.js) and local MCP. Filter an export to one creator and brand. Set `MEASURED` to the actual ISO 8601 measurement time with offset.

```sh
python3 -m ci "$PRODUCT" --openoutlier reels.csv --creator account --brand Brand --measured "$MEASURED"
```

Local import checks URLs, skips photos and omits full captions. Tests cover expected headers and both platform formats. The original pilot used fixtures without a live browser extension export.

## Reused components

- [Viral Scout](https://github.com/disit-tech/viral-scout/tree/005598a007e81664fcb8b017fae74f5dc2cd2253/viral_scout) supplies `Item` and `Store` under its original MIT license in `vendor/viral_scout/`. Git blob IDs are `436b60bd5760e5592d767d8c11710a27a615a22d` for `db.py` and `fccbf40d19f85f0482cd3fe78d7c61f1b2869e65` for `models.py`. This integration excludes Gemini, Apify and ad-account code.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) supplies public metadata. [Instaloader](https://github.com/instaloader/instaloader) and [TikTok-Api](https://github.com/davidteather/TikTok-Api) were considered and remain outside the collector.
- [DarkUGC](https://darkugc.com/mcp) is a separate authenticated creator search option. No scraper or copy of its library is bundled.
