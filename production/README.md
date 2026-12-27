# Video research and shooting briefs

Use [analyze-media](MEDIA.md) for local subtitles, speech recognition, screen text, timed evidence and optional on-device model review. [compare-media](MEDIA.md#compare-similar-stories) pairs local reports by the order of visual motifs.

From your product folder, run `node ../SMM-Agent/smm.mjs research` to rank local snapshots by views. Add `--media /path/to/clips` to analyze footage you have permission to use. For direct commands below, start in the agent checkout and set `PRODUCT` to the `directory` shown by `status`.

```sh
python3 -m ci "$PRODUCT"
python3 production/run.py "$PRODUCT" --local
python3 -m unittest discover -s production
```

Skip the first step if `intel.json` is current. Refresh public counters separately using [competitor intelligence](../ci/README.md). Runs without `--media` reuse existing signals. Use `--cached` to skip MCP. Direct runs without `--local` or `--cached` use the optional OpenOutlier adapter.

Generated files in the product's `production/` directory are replaced on subsequent runs. `kit.zip` contains only the current variants. Keep your measured results separate from the generated `results.csv` template.

## Select clips

`shortlist.json` includes every ranked post by default. The direct runner accepts `--top N` per platform. To refresh only the queue, run `python3 production/run.py "$PRODUCT" --cached --shortlist-only`.

`reviewed` refers to an editorial review in `visuals.json`. The separate `hook_level` and `hook_visible` fields come from `hook-audit.json`. The audit distinguishes measured frames from editorial review, suggests composition types and flags moments for inspection. You need available footage to describe the opening. Rankings based on selected popular posts cannot establish a creator's typical reach or sales.

## Inspect the footage

Use a separate folder of authorized MP4s named after ranking IDs, such as `<id>.mp4`. The reference setup used Python 3.9, Pillow 11.3, NumPy 2.0.2, FFmpeg with ffprobe, Tesseract with English data and Node 26.4.

```sh
python3 production/run.py "$PRODUCT" --local --media /path/to/clips --sheets /path/to/private-preview
```

FFmpeg samples four frames per second over 0.25–120 seconds. Motion uses the mean absolute RGB change across blocks. The threshold is the larger of 0.105 and the median plus four median absolute deviations. Peaks less than 0.75 seconds apart merge. Camera movement can also produce peaks.

OCR checks the first and last frames and every two seconds starting at second one. It stores counts, regions, matches against `name`, `competitors` and `ocrAliases`, a hash and a numeric series. A median of ten or more confident words suggests dense text. Inspect these estimates manually. Frames are discarded by default. Keep optional `--sheets` contact sheets outside the project.

## Write the brief with Codex

1. Review the shortlist against available frames. Map each ID in `visuals.json` to an array containing a title, timestamped observations and a conclusion. Mark partial footage and leave unseen scenes undescribed.
2. Write [direction.json](../templates/direction.json) with `refs`, `props`, two `hooks` and `scenes`. Use an empty reference list for an original idea. Each scene specifies its cumulative end time in seconds, camera direction, overlay, spoken line and audio source (`VO`, `CLIP` or `NAT`). The compiler replaces `hook` and `cta` tokens. See the [worked example](../examples/quickstart/direction.json).
3. Run `research` again in the product folder, or use the direct runner with `--cached`. It checks line lengths, creates variants and exports the brief, subtitles, HTML and ZIP. Review your choices when the shortlist changes. Continue with [local editing](engine/README.md).

## Optional OpenOutlier adapter

`openoutlier.mjs` uses `applySync` to store measured public counters in local SQLite. It starts an MCP client over stdio, checks `bridge_status` and calls `top_reels` separately by platform. It drops unrelated IDs and excludes posts without views. The query limit is 200 posts per platform. The runner withholds the report if counts fail to reconcile beyond that limit. Newer measurements take precedence. In `ranking.json`, `snapshotViews` is the original measurement and `views` is the library value.

To install the pinned [MIT-licensed revision](https://github.com/codelasak/openoutlier/tree/90d56905c8209cd6eec69166f9ce9332a57bfdc6) with Node.js 24+, run these commands once in the agent checkout.

```sh
mkdir -p .local
git clone --filter=blob:none --sparse https://github.com/codelasak/openoutlier.git .local/openoutlier
git -C .local/openoutlier sparse-checkout set src mcp
git -C .local/openoutlier checkout --detach 90d56905c8209cd6eec69166f9ce9332a57bfdc6
npm ci --prefix .local/openoutlier/mcp --ignore-scripts --no-audit --no-fund
```

The direct runner uses `$PRODUCT/.local/library` without global MCP registration. The library needs data and grants no automatic access to social accounts. Git ignores the local installation and database.

## Automatic video inputs

For the [single-video runner](../README.md#run-a-video-from-a-description), optionally add `pipeline.json` next to the active `product.json`. Use approved paths relative to this product's `media/` directory. The following example ties an actual screenshot to a matching topic.

```json
{
  "keyword": "design approval",
  "destination": "example.test/review",
  "logo": "mark.png",
  "image": "approved-version.png",
  "overview": [40, 100, 1140, 760]
}
```

Without a fixed keyword, the runner prefers current planning feedback, comparable creator support, median lift and matching market search demand, in that order. Ties preserve the original topic order. Search volume alone cannot establish conversion. A previous direction file can link the selected keyword to up to three reviewed posts ranked by platform views. It supplies references only. The runner writes a fresh script from the profile.

- `capture` plays an approved screen recording during the action. Supply a clip long enough for the spoken line, cropped for an 856 × 510 frame. It takes precedence over the still image during that scene.
- The optional `example` object requires a matching keyword. Supply `context`, `before`, `after`, `action` and `result` to show a specific correction in the draft. Optional `question`, `instruction`, `source`, `prompt`, `descriptor`, `button` and `cta` fields customize the opening, display labels and closing line. Check these claims against the product before approval.
- `image` shows a real screenshot during the action. `overview` and `crop` are optional left, top, right and bottom coordinates in pixels for the action and audio excerpt respectively.
- To add an approved audio excerpt, supply `clip`, `transcript` and a zero-based `row`. The clip must contain exactly that line. Each transcript row needs `text` and the source `start` time. Verify the transcription against the audio before use.
- A prepared `avatar` uses the [presenter alignment](engine/README.md) for a 24 fps presenter with audio. Supply `perform` with one timing triple per scene in order of hook, action, optional excerpt, result and CTA. Each triple gives speech start, speech end and pause end in seconds. Check lip sync manually.
- Use a matching `keyword` for story-specific images, clips or avatars. The generic compositor uses original typography, a progress bar and the voice waveform. No external media is fetched.

The pipeline saves its immutable input snapshot and generated files under the product's `jobs/` folder. This folder can include local media and research. Keep it private and retain it with approved renders for calendar verification.
