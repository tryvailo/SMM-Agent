# Continuous Trend Watcher

The watcher discovers new public posts, measures view counts and tracks changes for one product. It uses a local SQLite database, the installed yt-dlp executable for TikTok and curl for public Instagram HTML. It sends profile or post requests directly to the platforms. It needs no hosted scraper, browser session, model, API key or subscription. It does not download the video files.

```mermaid
flowchart LR
    P[Product watchlist] --> Q[Local queue]
    T[30 minute timer] --> Q
    Q --> A[Public TikTok profile]
    Q --> B[Public Instagram page]
    A --> C[Validate counts and brand matches]
    B --> C
    C --> D[(Private view history)]
    D --> E[Live local report]
    D --> F[Offline trends command]
    D --> Q
```

## Start from the product folder

Use an existing workspace. Set `agent` to the shared `smm.mjs` path. The runtime requires Python 3.9+, the project's Node version and a recent yt-dlp with support for disabling remote components and plugins. Scheduling uses the current macOS user's launchd session. On other systems use a local scheduler for the run command and adjust the curl path if necessary.

```sh
node "$agent" watcher status
node "$agent" watcher run --public
node "$agent" watcher schedule --public
node "$agent" watcher status
node "$agent" trends
```

For an existing studio workspace, run from the agent checkout and append `--studio <slug>` to each command. The watcher only accesses public pages after an explicit `run --public` or `schedule --public`. Running again respects the existing cooldowns. After editing the list or updating the code, repeat the schedule command to sync the worker. Use `node "$agent" watcher stop` to remove this timer and retain its history. The separate daily metrics timer, content calendar and production settings stay unchanged.

## Scope and attribution

Use the same reviewed profile links in `accounts.json` and watch entries in `discovery.json` as [daily monitoring](README.md#choose-competitors). To add or override a profile for this watcher, use `trend-sources.json` in the private product directory. Replace the following examples with reviewed public handles.

```json
{
  "accounts": [
    {"platform":"tiktok","creator":"brand_handle","brand":"Example","official":true},
    {"platform":"reels","creator":"reviewer_handle","brand":"Example","terms":["Example app","exampleapp"]}
  ]
}
```

Only mark an account official if its posts can be attributed to that brand. For independent creators, require a known post association or an explicit term match in the public caption. Missing captions, unrecognized words and purely visual mentions need human review. Other posts contribute to the creator's baseline only. A brand match says nothing about paid placement. The collector discards captions after matching.

## Cadence and coverage

- The queue runs at load and every 30 minutes while the user session is available. Routine successful profile checks are spaced at least three hours apart, except when a checkpoint is due. The worker reads at most 20 profile entries per request and budgets 20 fetch operations per tick. One operation can involve multiple HTTP requests.
- The first measured count in each hour starting at 6, 24, 48 and 72 hours after publication is retained as a checkpoint. A due post that has dropped out of a readable feed can be checked directly. Sleep, first discovery after a deadline, hidden counts, missing publication times and request limits can leave gaps. No interpolation or retroactive measurements are made.
- A sign-in requirement or rate limit pauses that platform for 24 hours. Empty public data and transient failures defer routine polling for 12 hours. Instagram frequently exposes no public counts. A missing measurement never becomes a zero or replaces the last reading.
- The worker does not use cookies, login automation, proxy services or account credentials. Local reports make no background requests. Clicking a source link opens the platform.

## Read the output

The status command prints the live report path and the most recent heartbeat. An idle tick can complete with zero requests. The coverage table shows the last profile result. The report updates on disk after each tick. Refresh an open tab to see it.

The private directory under `~/Library/Application Support/SMM-Agent/watch-<path-hash>/` contains the worker, minimal config, `watch.sqlite`, `watch.json`, `heartbeat.json` and `index.html`. Include the database in backups. No product assets, sales records, recordings or secrets are copied. A different product path creates a separate history.

The seven-day table uses precise publication times. First seen posts can be older than seven days. The growth column compares two measurements at least one hour apart, including compatible pre-existing local readings. Decreasing counters show a signed change with no inferred velocity. The [offline trends report](../trends/README.md) incorporates this database the next time you run `trends`. It does not trigger content creation, reprioritize sales, or publish anything on its own.


## Live growth radar

The new worker evaluates the [same growth rule](../trends/README.md#growth-radar) after each normal tick. It reads only the watcher's own counters. It does not open the product's OpenOutlier library, read scripts or change the collection schedule. The local dashboard shows the three observations, interval speeds and acceleration. The heartbeat includes `new_alerts`, `accelerating` and `notification`.

Notifications default to off. If you want count-only macOS alerts with a separately authorized public run, use `node "$agent" watcher run --public --notify`. For the recurring worker use `node "$agent" watcher schedule --public --notify`. Both commands sync the worker and its notification preference. To update an existing scheduled worker without notifications, repeat the schedule command without `--notify`. No additional timer is installed.

The worker asks Notification Center once per tick with new crossings. Only the number of signals is sent locally. A failed request leaves the dashboard available. A request does not guarantee the OS displayed a notification. The worker persists crossings in `watch.sqlite`. Local decisions in the separate offline report do not suppress these notifications.
