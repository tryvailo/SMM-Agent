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

- **Automatic first draft.** A product demo, feature demo, problem/solution or before/after idea can reuse the profile when its topic occurs exactly once, the proof is unchanged and the campaign matches the profile language and market. The engine pairs the opening of the selected angle with the profile's pain line, adds the product action, holds on the proof with scene audio, shows the result and resolves the campaign CTA. Both openings must be short and distinct. Check that both still fit the specific claim.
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
