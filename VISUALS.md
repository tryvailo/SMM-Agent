# Local visual direction for campaign ads

This optional path uses a product's own research and reviewed script package. The classic compositor remains the default. Neither path uploads a cut.

## 1. Measure the references

Run these examples in an initialized product workspace with `agent` pointing at the checkout's `smm.mjs`. In the agent checkout, add `--studio <slug>` to each command instead. Keep product data in its private workspace.

```sh
node "$agent" visual-patterns
# Optional fresh scans of approved local files
node "$agent" visual-patterns --media /absolute/path/to/approved-clips
# Optional macOS Vision sampling with swiftc
node "$agent" visual-patterns --media /absolute/path/to/approved-clips --faces
```

Visual Pattern Intelligence reads the [research](production/README.md) ranking from `production/ranking.json` and cached measurements from `production/signals/<id>.json`. Fresh scans need FFmpeg, ffprobe, Tesseract and the product's OCR languages, NumPy and Pillow. Supply authorized vertical MP4s named by ranked ID, each 0.25–120 seconds long. A changed file under a previously scanned ID stops the run. Verify the original and retire its old scan and notes explicitly before replacing it.

Open the returned `patterns.html` next to `patterns.json` in `production/patterns/<snapshot>/`. Each timeline marks large image changes sampled at 4 fps. A pan can trigger a change. OCR counts include interface labels. Optional face sampling records the largest detected face's approximate size and zone once a second. Missing measurements remain unknown. An OCR brand hit alone cannot establish when the product was demonstrated.

For reviewed observations add `production/shot-notes.json`, keyed by ranked ID. Use the full scan SHA-256 and a real source reference. Omit unknown fields.

```json
{
  "clip_42": {
    "sha256": "<replace with scan sha256>",
    "source": "Reviewed local clip, frames 32 and 64",
    "presenter": "corner",
    "captions": "phrase",
    "camera": "push",
    "product": 3.5,
    "proof": 8,
    "cta": 16
  }
}
```

Times are seconds from the start. Presenter accepts full, corner, absent or mixed. Caption styles are static, phrase, word or absent. Camera accepts fixed, push, pan, cut or mixed.

## 2. Direct a reviewed take

Generate a [script package and private production recipe](AD_SCRIPTS.md#render-a-selected-script-locally). Set `PACKAGE` to its ID. Preview the proposed shots without synthesizing or installing Remotion.

```sh
node "$agent" campaign storyboard launch --package "$PACKAGE" --slot 2 --channel tiktok --take A
```

The Visual Storytelling Engine writes an estimated `storyboard.json` under the campaign's `storyboards/`. Check the source snapshot, channel, reference IDs, reasons, camera, presenter, captions, evidence and closing action. The engine preserves script order and claims. It uses the approved media in the recipe. Competitor footage never enters a cut.

- Each platform is separate. Identical footage counts once per channel. Each creator has one vote. Continuous measurements use the median of creator medians.
- If a local trend report exists, only same-creator matched 72-hour view ratios qualify for the comparison. This visual module uses a 2× threshold. Both groups need at least three creators before the higher group drives direction. Otherwise the channel sample is descriptive. Fewer than three creators or no research means explicit defaults.
- A typical opening with zero changes holds the first frame layout. One or more changes per ten seconds speeds up entrances. Dominant central text or small faces favor a corner presenter. Static captions for at least half of creators favor phrase captions. Reviewed stage times are context for the editor. They never override the narration or evidence.
- These rules are creative hypotheses. They do not predict clicks or sales.

## 3. Render with Remotion

Follow the [local production setup](production/engine/README.md) for speech, media and the local viewer audit. Install the locked optional packages once from the agent checkout. Check [Remotion licensing](https://www.remotion.dev/docs/license/pricing) before commercial use. Eligibility depends on organization size and use. A paid license may be required.

```sh
npm ci --prefix production/motion --ignore-scripts --no-fund --no-audit
export SMM_CHROME="/absolute/path/to/chrome-headless-shell"
```

Return to the product workspace. Use an installed Chrome Headless Shell. The adapter requires a local executable, serves prepared assets over loopback and uses local fonts. It needs no hosted rendering, browser download, API key or external inference. Allow temporary disk space for the image sequence. Use only a consented presenter.

```sh
node "$agent" campaign render launch --package "$PACKAGE" --slot 2 \
  --channel tiktok --take A --voice-provider local --voice af_heart \
  --visual-engine remotion
```

The renderer rebuilds the board from current inputs, including any [CTA revision](AD_SCRIPTS.md#improve-the-cta-on-a-finished-cut) requested with `--improve-cta --max-attempts 1`. The final board follows recorded speech and clip timing. Review the resulting local MP4, subtitles, audio, timeline, storyboard, input hashes and audit under `campaigns/<campaign>/cuts/`. Check text fit, crops and the closing action on a phone. A held cut exits with status 2. Remotion requires overall and click scores of at least 8/10, a passing local audit and no blockers for owner review. Approval and publishing are separate.

## 4. Compare three visual treatments of one finished ad

Start with a verified campaign cut, including a held draft if its audit is current. Set `CUT` to the directory name under `campaigns/launch/cuts/`. The selected campaign, product, package, take, recipe, media and any CTA revision must still match. Use the local Remotion setup above.

```sh
node "$agent" campaign concepts launch --source "$CUT"
```

The command checks the source and reuses its recorded voice, exact AAC stream, script, scene boundaries and subtitles. No speech request is made. Two Remotion renders run sequentially. Each new cut receives the local viewer audit. The control uses its saved audit under the same model and rubric version.

| Treatment | Hypothesis |
|---|---|
| Control | Retain the existing campaign cut as the reference. |
| Paper | A steady document on a light background with a small presenter and phrase captions may make the proof easier to read. |
| Spotlight | A larger presenter in the opening, an animated card and word emphasis may hold attention. |

Open the returned `index.html` in the private campaign's `concepts/` directory. Seek all three videos together, watch without sound and check the action. Each completed experiment has its own folder. Inspect `comparison.json` for the evidence snapshot, source ID, AAC hash, measured motion and ranking. The final encodes are sampled at 8 fps. Pixel changes are descriptive and carry no scoring bonus.

The gate requires the local audit to pass with no blockers, both overall quality and click motivation at least 8/10, and matching source audio, narration, timing and subtitles. Among eligible cuts, click motivation ranks first and overall quality breaks a tie. A tie on both scores or zero eligible cuts returns exit status 2 with no winner. A failed or incomplete run has no valid comparison. Nothing is automatically approved, scheduled or published.

This is a controlled creative comparison. The viewer model reads OCR, transcript and technical evidence. It can vary between runs and cannot measure real clicks, retention or sales. A concept changes several visual choices together, so the result cannot isolate a single cause.

## Reading full scans and sampled reviews

The report separates full scans, sparse visual reviews and missing evidence. If a product has `hook-audit.json`, records must match the ranked ID, platform, creator and brand and be marked visual. Reviewed format counts are unique creators per label. Player timestamps and untimed fragment notes do not enter timing statistics or outlier groups. Caption-only entries do not count as footage.

A full scan reports the first second, seconds 1–3, middle and final three seconds separately. On short clips the opening takes priority. Each phase includes image change, peak time, sampled OCR word count and, for new scans, the most active cell in a 3×3 grid. Changes measure image differences and can come from a cursor, text or camera motion. They cannot identify gaze or confirm an edit.

```sh
node "$agent" visual-patterns --media /absolute/path/to/approved-clips --fps 8 --faces
```

The default is 4 fps. Selecting 8 fps also samples OCR every half second in the first three seconds. Omit `--faces` when Vision is unavailable. Higher sampling and spatial measurements require the original approved MP4. Reusing an older scan without media leaves unobserved zones unknown. Run the same command without `--media` for a read-only analysis of cached evidence.
