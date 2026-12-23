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
