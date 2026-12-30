# Advertising Script Engine

Turn owner-selected [advertising ideas](ADVERTISING.md) into paired short scripts. Every take has estimated subtitles, a narrator track in plain text and a timed shot list. Planning and scripting run offline with Node and the Python standard library. The engine does not synthesize audio, render footage, modify the active production plan or publish anything.

## Ask Codex

> Use the current SMM Agent campaign. Write scripts for my selected ideas on both requested channels. Check each handoff, inspect the private demonstration files and apply the recommended edits. Write two distinct spoken openings for each platform. Keep the rest of each pair identical. Use the campaign CTA. Give me the offline preview and ZIP for review. Stop before production.

## Run from a product workspace

First complete the [campaign brief](CAMPAIGNS.md) and [idea assessment](ADVERTISING.md). Use the actual campaign slug and the slot numbers the owner selected.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" campaign plan launch
node "$agent" campaign handoff launch --slot 2 --channel tiktok
node "$agent" campaign scripts launch --slot 2 --slot 1
# For a single platform
node "$agent" campaign scripts launch --slot 2 --channel instagram
```

From the agent checkout, use `node smm.mjs` and append `--studio <product-slug>`. Each `--slot` selects one distinct idea. Omitting `--channel` requests all campaign platforms. The command checks the current saved plan and requires a shortlist decision for every requested combination. A missing or changed plan, an ineligible combination or duplicate selections stop the batch. A score of 8/10 is the minimum idea score. It gives no permission to produce a cut.

### Where the writing comes from

- **Automatic first draft.** A product demo, feature demo, problem/solution or before/after idea can reuse the profile when its topic occurs exactly once, the proof is unchanged, the campaign matches the profile language and market, and the assignment has no complaint record. The engine pairs the opening of the selected angle with the profile's pain line, adds the product action, holds on the proof with scene audio, shows the result and resolves the campaign CTA. Both openings must be short and distinct. Check that both still fit the specific claim.
- **Complaint-led writing.** For a [reported problem](ADVERTISING.md#from-a-complaint-to-a-demonstration), write specific copy from the checked evidence. The record stays in the editor’s brief. Keep the customer anonymous and distinguish any hypothetical stakes from the report.
- **Codex-assisted writing.** If the command returns `needs_copy`, give Codex the returned template, handoff, approved materials and product constraints. This prevents a shared keyword from mixing different demonstrations. Codex can also customize an automatic draft. The CLI never calls a writing service.

Save the completed cards as `script-copy.json` beside the private `request.json`. Use the returned `script-template.json` as the starting point and preserve existing valid cards. Rerun the same scripts command. The template binds each card to its assignment and assessment. Keep `slot`, `key`, `angle`, product and market unchanged. Revisit the campaign when the claim, angle or proof changes.

| Card field | What to supply |
| --- | --- |
| `openings.tiktok`, `openings.reels` | Two distinct `hooks`, one shared first `shot`, optional `overlay` and a short `rationale` for the test. Use the requested channels. |
| `action` | A spoken `line` and `shot` showing the product doing one specific task. |
| `proof` | Show the deciding detail. Use a spoken line, an empty line for two seconds of scene audio, or the exact transcript line with a clip. |
| `result` | Resolve the initial problem visibly and in the narration. Each scene accepts a short `overlay`. |
| `assets` | A list of approved file paths relative to this product's `media/`. The engine fingerprints the files. An empty list means the visuals still need preparation. |

For an original recording, add a top-level field to the relevant card.

```json
{
  "clip": {
    "wav": "demo/approved-excerpt.wav",
    "transcript": "demo/segments.json",
    "row": 2
  }
}
```

The PCM WAV must contain just the specified excerpt. The transcript is an array of rows with `text`, `start` and `end` in seconds. Rows are zero-based. The engine checks exact text and duration within 100 ms. Listen to the source and check usage rights separately. The original line appears in the shot list and SRT only. No WAV or raw footage goes into the ZIP.

## Review the package

Open the returned `index.html` or extract `scripts.zip`. The preview links each pair's TXT and SRT files. The two variants share the same opening duration, shots, proof, result and CTA. The first spoken line and corresponding subtitle vary. Timing estimates use word and character counts, with a three-second opening limit and a 30-second total limit. Check timing against the real audio before editing.

- `direction.json` contains scene instructions in the existing direction format. Research examples stay separate from the active reference list.
- `briefs.json` records the plan revision, evidence, product checks, example links, asset fingerprints and resolved A/B takes. Keep this private. Scores belong to the original ideas. They do not rate the new scripts or predict conversions.
- `campaigns/<campaign>/scripts/<id>/` holds each immutable draft. Changing a selected asset or line creates another package. Rerunning with unchanged inputs verifies existing outputs.

Review the opening without a caption. Check whether a viewer can identify the problem, see the proof, understand the outcome and act on the final line. Compare variants within the same channel. Obtain owner direction before preparing a production recipe. The standalone video runner chooses its own inputs and does not import this package automatically.

## Render a selected script locally

Use `campaign render` after the owner requests a cut. This path takes the exact selected script through the Production Engine. The normal `run` workflow remains independent. Use the [engine setup](production/engine/README.md) for the local Kokoro voice, FFmpeg, fonts, Python dependencies, Tesseract and a local llama-server model. The campaign command accepts local English narration only. It has no paid provider or remote portrait generation path.

1. Run `campaign scripts` and keep its `package` value. Decide which channel, slots and opening to produce. Recheck the scripts after a changed plan or new UTC date.
2. Have Codex prepare a private `ad-production.json` beside `request.json` using the selected storyboard and approved files under the product's `media/`. Check the headline, destination, claims, media rights and disclosure. Each key in `stories` is the script ID without the final take letter. Provide one visual scene for every script block, including the opening and CTA. Do not change spoken lines in this file.
3. Run the command below from the product workspace, using the actual package ID. Repeat `--slot` to render several selected scripts with the same channel and take. To use different openings, run separate commands. From the agent checkout use `node smm.mjs` and add `--studio <slug>`.

```sh
node "$agent" campaign render launch --package "$PACKAGE" --slot 2 \
  --channel tiktok --take A --voice-provider local --voice af_heart
```

This fictional example uses a five-block script. The screenshot must also appear in the script card's `assets`. Coordinates refer to pixels in the original image.

```json
{
  "product": "Your exact product name",
  "package": "0123456789abcdef0123",
  "descriptor": "Document editor",
  "destination": "Your verified destination",
  "disclosure": "Demo project · AI presenter and voice",
  "presenter": "studio/speaker.mp4",
  "logo": "studio/mark.png",
  "stories": {
    "ad-02-tiktok": {
      "focus": ["revision", "restore"],
      "scenes": [
        {"layout":"message","headline":"Wrong revision?","label":"DRAFT","lines":["Ready to send"],"button":"Send"},
        {"layout":"evidence","headline":"Open history","label":"DEMO","image":"history.png","crop":[20,40,720,240],"lines":["Select the saved edit"]},
        {"layout":"evidence","headline":"Read the line","label":"SAVED VERSION","image":"history.png","crop":[50,120,700,235],"lines":["Check the paragraph"]},
        {"layout":"message","headline":"Revision restored","label":"UPDATED","lines":["Ready for review"],"button":"Draft","corrected":true,"note":"Checked"},
        {"layout":"cta","headline":"Try it today","label":"DOCUMENT EDITOR","lines":["Restore your next edit"],"button":"Get the editor"}
      ]
    }
  }
}
```

- Optional `presenter` uses a cleared square MP4 of the speaking avatar with its original reference speech and matching video and audio start times. Include a quiet listening interval at least as long as the longest excerpt. The engine retimes continuous sequences using speech energy and frequency bands. It hides the speaker during a clip if no sufficiently quiet interval exists. Check lip movement manually. Matching timing does not guarantee matching phonemes.
- Optional `bg` and `bg_seconds` play a silent background clip across a scene. Without a background the canvas is solid. `message` accepts up to three lines. Use `corrected` and `note` for the outcome. The final `cta` accepts up to two lines.
- An `evidence` scene uses an original `image` with a `crop` of left, top, right and bottom or a landscape `capture` with `capture_width`, `capture_height`, `offset` and `seconds`. For a capture set `lines` to an empty list. Both kinds must be fingerprinted script assets. Keep labels short and mask private information before adding the source.
- Speech determines the actual frame durations. For a long caption set `split` to the word boundary, or use 0 for one short line. Original WAV excerpts retain their own audio and captions. Verify spoken names, numbers, the full condition of each claim and the exported SRT.
- Each cut is private under `campaigns/<campaign>/cuts/`. The command checks the saved package and media, then exports H.264 1080 × 1920 at 30 fps with AAC 48 kHz. Review the MP4, SRT, clean speech WAV, input record, timeline and `audience.json`. The local evaluator uses loopback, measures audio and OCR against the finished MP4 and scores the viewer experience. The [campaign ad check](METHODOLOGY.md#5-interpret-quality-and-outcomes) requires at least 8/10 overall, at least 8/10 for click motivation and no blockers on every take. Read the returned `ready_for_review` or `held` status separately from the general audit. A held batch exits with code 2. An unavailable audit leaves the cut private. No calendar, scheduling, approval or publication changes are made.

## Improve the CTA on a finished cut

Use this option when the owner asks to revise the closing invitation. Start with an audited original campaign cut. Keep the offer, channel, take, voice and destination fixed. The original script package and cut remain available for comparison.

Create `ad-cta.json` beside `ad-production.json`. Use the exact product name, package, take ID and original cut directory name. Derive the three phrases from the demonstrated task and the permitted action. Avoid unverified promises about pricing, access, urgency or results.

```json
{
  "product": "Your exact product name",
  "package": "0123456789abcdef0123",
  "stories": {
    "ad-02-tiktok-A": {
      "source": "ad-02-tiktok-A-1234567890abcdef0123",
      "action": "Open the editor",
      "benefit": "Restore the right revision",
      "moment": "before you share",
      "spoken_destination": "editor dot example"
    }
  }
}
```

Use English phrases up to 31 characters each for the action, benefit, moment and spoken address, without trailing punctuation. Use a lowercase initial for the time clause. The spoken address must match the production destination, here `editor.example`. This version supports bare domains with spaces for pronunciation and “dot” for periods. Check the pronunciation in the final audio.

Optional take fields let the agent show the actual next step. Verify them against the product before rendering. The engine checks the domain and file integrity. It cannot confirm business terms or button labels.

- `test_title` turns the last card into a short exercise. Use a heading like “Run a restore test”, a safe task in `benefit` such as “Delete a sample line”, and a check in `moment` such as “then restore it from history”. The action and domain stay visible. This layout has room for the task, check and optional qualifier. Omit `offer`, `device` and `control` for this layout.
- `offer` is a confirmed incentive of up to 31 characters. It stays on screen. Action-first versions also say it aloud.
- `device` is a short phrase such as “your laptop”. Supply the actual control as the action, for example “Click Restore”. The card shows two numbered steps. The voice can walk through the device, site, control and first useful task.
- `control` and `control_sha256` pin an optional real crop of the landing page button under the product media folder. Supply a relative path and its lowercase SHA-256 digest together. Use a wide image (aspect ratio 1.5–5) showing the exact control and any essential offer details for this device. It replaces the drawn button and incentive text. The domain stays above it. Check the pointer position in the export.
- `qualifier` is a prerequisite or restriction of up to 48 characters. It replaces the footer on the last scene only. Include any required disclosure there.

```sh
node "$agent" campaign render launch --package "$PACKAGE" --slot 2 \
  --channel tiktok --take A --voice-provider local --voice af_heart \
  --improve-cta --max-attempts 3
```

The command validates the source files and audit. If the click score is below 8, it combines the action, destination and situational benefit into alternative endings. Feedback about a missed link prioritizes saying the address first. Feedback about a passive invitation prioritizes the demonstrated benefit. Use the actual destination control for the intended device when writing the action. Each attempt uses a different order, regenerates narration, captions and the closing card, then grades the exported MP4 with the same local evaluator. The verified address first appears beneath the product name on the shot immediately before the end card. It remains prominent throughout the invitation.

- A passing original needs no render. The first version with both click motivation and overall quality at least 8/10 and no blockers is ready for owner review.
- The limit is 1–3 new versions per take per run, default 3. A blocker, an unavailable audit or a qualifying click score with weak overall quality stops the loop for separate review. Held results exit with code 2. Invalid inputs stop before rendering that take.
- Inspect the returned `review` file under `cta-reviews/` for the original and each attempt. Use its final status for CTA review. The standard `audience.json` still reports the general quality gate. Neither report measures real click-through rate. No calendar entry or post is created.

## Send one cut to calendar review

Use this step when the owner selects a completed campaign ad. Set `cut` to the **directory name** of the chosen export under `campaigns/launch/cuts/`. Use the full name including the final fingerprint. Do not pass a path, an experiment or a script ID.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" campaign review launch --source "$cut"
node "$agent" calendar
```

The first command checks the current plan, package, layout, spoken lines, audit and media. A changed recipe needs a current export. A held cut needs a genuine revision. Both scores must reach 8/10 with zero blockers. The command leaves every other take private.

The returned JSON includes the campaign, package, variant, source, run, platform, score, click motivation, placement code, optional link and local report path. Append `calendarQuery` to the printed loopback address to open that cut. Refresh an existing calendar after registration. The [calendar](calendar/README.md#review-a-campaign-ad) reads the original files in place. Keep the package and cut directories intact. Registration preserves the decision and code for an unchanged selection. A new cut starts a separate review. No monitoring job, upload or publishing action runs.

### Connect a placement to a sale

1. Check the channel. A Reels cut maps to `instagram` and a TikTok cut to `tiktok`. If the product restricts `channels` in `metrics.json`, the selected channel must be enabled.
2. Review the file with sound. Request a revision or approve and plan locally. Use `node "$agent" revisions` to see feedback with the exact source and code.
3. Carry the code into first-party records. Optionally set an HTTPS `destination` and query `parameter` in `metrics.json` to get a tagged link. Your product must preserve the code through checkout. A common profile URL alone cannot identify a cut.
4. After actual publication, set `code`, `post_id` and `published_at` from the placement and the live post. Include the time zone. Supply trusted [events and refunds](ops/README.md#attribute-sales) in the product’s `metrics/events.csv`.

```sh
node "$agent" metrics post "$code" "$post_id" "$published_at"
node "$agent" metrics status
```

The post command records a publication that already happened. You can also use `metrics/posts.csv`. Open the placement link from the calendar to see matching events, net sales and refunds. Payments qualify from publication until just before day 30. Record seven-day views for sales per thousand views. A second publication needs a new code via `metrics repeat "$run" second`. Keep the original review card.

For legacy products under the agent checkout, run `node smm.mjs campaign review launch --studio "$slug" --source "$cut"`, then `node calendar/server.mjs`. Use `python3 -B -m ops "products/$slug" status` and the other [standalone metrics commands](ops/README.md).
