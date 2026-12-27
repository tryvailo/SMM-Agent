# Local clip review

Use a clip you have permission to process. Inside the product directory printed by `status`, put the original in `media/`. For a studio in the agent checkout, this is `products/<slug>/media/`. The command accepts a relative path under that directory. It rejects symlinks, URLs and files outside the workspace. Choose MP4, MOV or M4V, 0.25–120 seconds, up to 1 GiB.

From the agent checkout, replace the studio, language and filename as appropriate. From an external product checkout use the full path to `smm.mjs` and omit `--studio`.

```sh
node smm.mjs analyze-media --studio demo-product --file clip.mp4 --language ru
node smm.mjs analyze-media --studio demo-product --file excerpt.mov --partial --ai off
```

For a [radar](../trends/README.md) post, use its exact ID or `<platform>-<id>` as the file stem. A matching filename and an in-scope video record establish the local association. Check the clip against the original yourself. The agent cannot verify the provenance of a renamed file. Use the same local `--library` as the trend review for OpenOutlier data. Omit it for an existing product archive.

```sh
node smm.mjs analyze-media --studio demo-product --file 1234567891234.mp4 \
  --post tiktok:1234567891234 --language en --library /path/to/openoutlier.db
node smm.mjs trends --studio demo-product --library /path/to/openoutlier.db
```

The next trends report links the latest local analysis on matching radar cards and saved posts. A weaker comparison requires a previous organic video from the same account and platform, with a lower count in the same 6, 24, 48 or 72 hour bucket. The latest shared bucket takes priority, then the most recent qualifying post. This is a selected example. The separate creator baseline uses the existing twelve-post rule. Only a matched 72-hour score measures comparable 72-hour lift. Check placement, data source and measurement dates. Views cannot establish retention, causation or sales.

## Installed tools

Use Python 3.9+, NumPy, Pillow, FFmpeg and ffprobe. The pipeline uses local files and installed engines. It has no downloader, hosted model fallback or API key requirement. macOS backends use the Swift toolchain and macOS 26 SDK with installed, supported languages and models. Engine availability varies by machine.

- `--language ru` selects the clip language. The default is the product language. Model findings use the product language. Prefer UTF-8 `clip.ru.srt` or `clip.ru.vtt`. Generic `clip.srt`, `clip.vtt` and supported embedded text tracks are also checked. Cue times must be ordered and nonoverlapping. Script checks catch obvious language mismatches only. Coverage is a heuristic. Sparse speech can trigger an extra ASR pass.
- `--asr auto|parakeet|whisper|apple|off` applies when usable subtitles are missing or incomplete. Auto tries configured Parakeet Ultra first. If unavailable, the fallback is configured whisper.cpp or Apple SpeechAnalyzer. Explicit engine choices do not switch to another ASR engine. Set `SMM_WHISPER_CLI` to the absolute path of a trusted whisper-cli binary or put it on PATH. Set `SMM_WHISPER_MODEL` to the absolute path of a local model supporting the chosen language. Temporary 16 kHz mono PCM is removed after decoding. Incomplete captions remain marked partial if recognition fails.
- `--ocr auto|tesseract|apple|off` tries Apple Vision first on macOS, then local Tesseract on failure or missing language support. Other systems use Tesseract. A four-frame-per-second scan samples text every half second during the first three seconds, every two seconds thereafter, at strong changes and on the final frame. Each line shows a region, minimum confidence and first/last sampled appearance. Changes may reflect movement. Missing text can reflect sampling or engine limits.
- `--vlm auto|litert|off` uses local Gemma 4 E4B when configured. It samples the first, quarter, middle, three-quarter and last frames, plus up to one distinct frame after a detected change. Each receives an independent caption. For clips with at least four selected frames spanning three seconds, the worker also captions 600 × 600 central crops from the original at the sample nearest 75% and at the last sample. Each caption pair goes to the writer as one timestamped V record with `wide` and `detail` fields. The crop and full frame describe the same instant. The extraction cache keeps its original `wide_text` and `text` layout. Both descriptions appear together in HTML and Markdown. A crop can hide important details at the edges. If a detail pass fails, the wide view remains available. The host assigns the ID and time. Images and generated instructions cannot launch tools. This is a sparse view of the clip. Check actions, device roles and short events yourself.
- `--ai auto|llama|apple|off` prefers the configured local writer, otherwise Apple Foundation Models. The writer uses `SMM_LLAMA_SERVER` and `SMM_AUDIENCE_MODEL` or existing trusted runtime settings, with a temporary authenticated loopback server. Use trusted local binaries and weights. The model receives one bounded timeline for the whole clip. Product metrics stay separate in the report. The response schema for llama-server limits references to the IDs selected for the request. A fabricated ID invalidates the response.
- For a run with subtitles and Tesseract alone, use `--asr off --ocr tesseract --vlm off --ai off`. Status values such as `needs_language`, `needs_model`, `no_audio`, `unavailable` and `invalid_response` flag gaps. Rules can still suggest an opening and test. They cannot verify an on-screen demonstration.

## Optional local models

From the agent checkout, for a studio workspace set up the private `.local/renderers/<slug>/media.json`. Supply absolute paths on this computer. Only the agent configuration and environment are trusted for executable paths. Settings never come from a product profile.

```json
{
  "parakeet": "/absolute/path/to/parakeet-cli",
  "parakeet_models": "/absolute/path/to/parakeet-ultra",
  "vision": "/absolute/path/to/gemma-4-E4B-it.litertlm",
  "python": "/absolute/path/to/vision-env/bin/python"
}
```

The corresponding overrides for any workspace are `SMM_PARAKEET_CLI`, `SMM_PARAKEET_MODELS`, `SMM_VLM_MODEL` and `SMM_VLM_PYTHON`. The default interpreter for the worker is `.local/vision-env/bin/python` inside the agent checkout. Tested with Python 3.12, `litert-lm==0.21.0` and the local multimodal Gemma 4 E4B IT LiteRT model. The first invocation builds a reusable CPU cache in `.local/vision-cache/`. Allow several GB for this and additional memory for inference. The worker loads the local file directly, with no download or cloud fallback. It exits before the script loads the text model. If the recording preflight is configured it runs before media decoding, uncached frame inference and the final AI stage.

Parakeet Ultra requires the offline CLI with the `--models-dir <dir> <audio.wav> --language <iso>` interface and word-level JSON segments. Cue boundaries use punctuation, pauses and a five-second target. Adjacent words can overlap by up to two 80 ms encoder ticks. The parser keeps both raw timings in a single cue, records `max_overlap_ms`, flags overlaps over 80 ms as `overlap_kept` and rejects larger than 160 ms or reversed spans. Full speech and word timings remain available in `segments.json`. When at least three cues exist and the loudest is 8 dB or more above the median, the model receives cues less than 6 dB below the loudest. This is a volume heuristic. It can exclude a quiet lead voice or keep loud background speech. It cannot identify speakers or split overlapping sources.

```sh
node smm.mjs analyze-media --studio demo-product --file clip.mp4 --language en \
  --asr parakeet --ocr apple --vlm litert --ai llama
```

Select `--vlm off` to skip frame descriptions. `--ai off` independently disables the final synthesis. Unavailable engines leave explicit status fields. All generated observations remain separate from manual reviews.

## Motion, screen text and calls to action

With visual captions available on macOS, Vision looks for upper bodies and rectangular panels four times per second. `tracks.json` stores normalized top-left [x,y,width,height] boxes and times in seconds. The tracker matches shapes by overlap, stops at detected scene changes and gaps longer than a second, and drops sparse tracks or those with fewer than three observations. Raw boxes are cached independently. A nearby caption can qualify a rectangle as a possible phone or computer display. A red region on a light panel has many possible explanations. The writer gets up to four supported tracks. A detected person may be on a screen. Tracks do not establish identity, gaze, device ownership or a recording in progress. Small wearables and nonrectangular objects may only appear in captions. Disable with `--vlm off`.

Apple Vision supplies line positions. The rules combine size, position, simultaneous speech, display overlap and text density to label likely overlays, subtitles, interface, background and uncertain text. The fallback uses coarse regions when boxes are absent. Interface and background rows stay in the local report and are excluded from the writer and CTA search. English and Russian patterns identify offers, profile links, purchase, install and follow requests. Adjacent fragments at the same instant can share one action. Inspect the S and O references before treating a match as a viewer request.

Product names come from the profile and the linked archive record. Only speech and screen matches count. Optional product-local `production/brand-aliases.json` contains records such as `{"Example":{"aliases":["Ex ample"],"archive_aliases":["Xample"],"ambiguous":false}}`. An alias is a candidate. Archive aliases additionally require the same brand in the source and a speech match. Set `ambiguous` to suppress bare-name matches for common words. The original evidence is preserved.

## Optical flow and screen details

The optional OpenCV backend runs on the CPU. It works with the normal Python installation or an isolated package directory in the checkout. For an offline install from a matching local wheel with NumPy already installed, use the same Python interpreter that runs `analyze-media`:

```sh
python3 -m pip install --no-index --no-deps --target .local/opencv /path/to/opencv_python_headless.whl
```

Use the actual wheel filename. The tested OpenCV version is 4.11.0.86. No runtime download is attempted. Missing OpenCV leaves the original rectangle tracker available and is reported under `tracking.flow.status`. Apple Vision detections require macOS.

- Lucas–Kanade follows textured points forward and back. A robust affine fit rejects outliers. Gap estimates need agreement from both directions. At track ends, extrapolation is limited to three samples (0.75 s). Tracking stops at scene changes. Each track lists estimated timestamps separately in `estimated`. Additional high-contrast contours near phone captions have `origin: contour`. Verify against the video, especially for dark devices, reflections or occlusion.
- The extra pass keeps the original frames and considers up to two more. It samples after an early change and at the strongest remaining motion peak, at least half a second away from selected frames. Every frame has its own V ID. A rapid event can still fall between samples.
- The screen pass uses a separate prompt and up to two directly observed rectangles at distinct times. The crop comes from a padded 1080 × 1920 decode aligned to the original scan. Without a suitable rectangle, it may inspect a full frame labelled `scene`. D rows carry the timestamp, bounds and optional track ID. They do not displace the ending frame IDs. No crops are stored in the final report. `focus.json` records captions, sampling reasons and incomplete passes. `--vlm off` disables all three steps.
- Checks compare local visual descriptions, text, speech and geometry. Examples include conflicting percentages in simultaneous speech and overlays, an uncorroborated app category, and a phone and a distant person in different parts of the image. Ambiguous claims are flagged or rejected. Raw evidence remains visible. Two captions by the same model cannot independently confirm one another. A red button or waveform cannot establish an active recording.
- The story section separates conflict, action, demonstration and payoff. Entries are labelled with their source and may be missing. With a full clip and a usable product topic, a draft adapts the opening device to a problem, action, proof and result from the local profile. The topic with the highest keyword overlap wins, with profile order as fallback. This is a test idea. It makes no claim of causation, product equivalence or publishing approval.

## First three seconds

The opening window spans zero inclusive to the smaller of three seconds and the clip length, exclusive. The full transcript stays intact. A speech segment crossing the boundary contributes only words ending by the cutoff, or nothing when no word times exist. A title seen inside the window can remain visible later. Quiet speech, background and interface text are excluded. The opening-only request also omits uncertain OCR and groups near-duplicate titles. When a visible title is available, the request skips an unfinished speech fragment of up to three words cut by the boundary. The opening panel still displays it.

With visual analysis enabled, the first 12 samples at 4 fps have a separate cache. H observations describe peaks in frame differences and coarse hand locations from Apple Vision on macOS. The system uses the median of at least six confident joints and retains no skeletal data. Locations do not establish hand identity, gestures, intent or contact. A peak can be camera motion. Without the hand detector, only changes in the image are available. H IDs never replace V IDs or shift the final pair.

For full clips with an opening frame, the local llama adapter requests one separate hook review after the main analysis. The model explicitly selects the first frame and up to three additional sources from this window, or abstains. Only an accepted result replaces the main hook. An invalid or unavailable response leaves the other findings intact. The inputs and result status are listed under `ai.opening_review` (source IDs, status and technique when accepted). The raw, complete rows are in the timeline. Technique labels are interpretations, not measurements of audience retention. Only techniques with matching script templates transfer directly to script planning. The existing word rules may still propose a template independently.

### Second view and hook experiments

For complete openings with local visual captions, SMM-Agent looks for a bounded vocabulary of ambiguous device labels and coloured objects. For each candidate instant (up to six), the local LiteRT worker describes a 600 × 600 centre crop of that exact frame in a fresh conversation without the previous caption. The local cache uses the original video, model, worker, extraction code and selected times. Look in `opening_details.scenes` for the raw responses. A crop can omit the object. Matching labels from one model can repeat a mistake. Missing or divergent labels are generalised for the hook only, watch and colour guesses remain generic. This vocabulary is English and does not catch all objects.

For the local llama writer, `ai.opening_review.tracks` keeps separate timestamped speech, OCR and visual observations with heuristic role labels. The writer sees the visual evidence and one verbal channel. An explicit prohibition in a title takes precedence over ordinary speech, otherwise the request prefers speech, then titles. The excluded channel remains available for comparison. A motion record lists sampled hand zones in order, possible interaction verbs from visual descriptions, and relative changes between samples. A change of zone does not identify a hand, establish contact or prove continuous motion.

An accepted hook has a retention hypothesis linked to the hook references and optionally a model-generated viewer question. The hypothesis is a test idea only. A second local writing request uses the mechanism, opening roles and a product topic with its proof and restrictions. It does not send the video text, fictional dialogue or a competitor script to the copy writer. The three alternatives under `experiment.variants` are drafts. The agent filters duplicate, overlong and risky lines and can use profile text as a labelled fallback. Missing evidence yields `needs_topic` or `incomplete`. Check every line against the source and test the same continuation before drawing conclusions about retention. These drafts do not enter active plans or trigger publishing.

To check a stored analysis without starting another model, run
`python3 -B -m trends.hook_replay <product-folder> <analysis-id>` from the agent repository.
This prints a JSON interpretation marked `engine=rules` or `null` for insufficient evidence.
The report ID must match its content. This read-only path reuses saved captions and any saved
second views. It uses role patterns and profile lines, which can repeat across similar clips.
It never updates report pointers or runs the main writer.

## Local review

The local JSON schema requests an opening technique, hook, literal claim, conflict, structure, ending hypothesis and experiment separately. Empty sections allow abstention. The writer sees required frame IDs when available and must provide its own citations. The timeline preserves all selected views, preferring short captions over losing a view. It reserves space for the start and end of the speech and screen text, removes near-duplicate OCR from the prompt and adds more speech and selected overlays as space permits. Full captions, words, OCR and motion markers remain in the report. The input budget is an estimate. A model context failure leaves the local evidence available.

- `ai.included`, `shortened`, `omitted_count`, `omitted_quieter` and `last_frames` describe the selection. A clip and a partial excerpt have distinct scopes. When no frames are available the report flags the missing visual analysis.
- A `claim` must reproduce one S or O row exactly after whitespace normalization. This confirms agreement with the transcription or OCR only. A V caption is an observation from a fallible model. All free-form readings of the opening, sequence or ending carry the `hypothesis` level. A test is an experiment, never a finding about performance.
- For a complete clip with two distinct final V samples, the writer gets the ordered pair for both the sequence and the ending hypothesis. Both answers must cite those two V IDs. S, O or D can add context, never replace either view. The schema excludes older V IDs for these fields. The checker never supplies missing citations. A partial excerpt, a single frame or an inspection of a screen alone does not form a pair.
- When descriptions disagree about screen content or posture, or the person and phone boxes are separate, the paired prompt uses limited visual cues in place of free-form captions. The original captions stay in the report. Those IDs are listed in `ai.shortened`. A phone size comparison uses one directly detected candidate per timestamp, excludes embedded previews and estimates, and reports a size change only above a ratio of 1.3. It cannot establish identity, camera movement or ownership.
- The checker rejects common assumptions about changes of location, reading a transcript, ambiguous devices and unfinished speech fragments. It checks inline quotes and numbers against cited rows, screens for common unsupported objects and feature terms and keeps at most one finding of each kind. Rejected findings leave reasons and IDs in `ai.excluded`. If none survive, the status is `insufficient_evidence`. The checks are heuristic, especially outside English. They cannot verify identity, placement, causality, the truth of a claim or all possible contradictions. Verify the original before reusing a claim.
- If both ending fields are missing after a rejection and both views have cues, the local llama adapter allows one additional comparison using only the two cue lists. It does not retry voluntary abstention, an excerpt or an already accepted ending. The second call cannot change other findings or add unrelated sources. It uses the same checks and model. The report preserves exclusions and records `ai.ending_retry` separately. A failed retry leaves the rest of the review intact.
- A final spoken call to action ending within the last four seconds and last fifth of a full clip takes precedence in the story payoff. It is displayed as a quote, separate from the model's interpretation. A missing label in one caption cannot establish disappearance. Frame references such as V7 are excluded from numeric checks only when cited.
- One accepted experiment takes precedence over the existing template suggestion. A stored opening technique from AI requires an accepted hook. Without it, the existing local text rules can still suggest a technique.

## Review and storage

Open the returned `report`. The private directory `trends/analysis/<analysis>/` contains HTML, `analysis.json`, `analysis.md`, `segments.json`, `screen-text.json`, `scenes.json`, `tracks.json`, `focus.json`, `transcript.srt` and `transcript.txt`. Review S (speech or subtitles), O (screen text), D (separate inspection of a screen or a scene), V (model description of a sampled frame) and M (image change) against the source, especially names, numbers and long opening cues. Full text is stored locally in these files and the cache. Source links open social platforms only when clicked.

Speech, OCR and VLM caches in `production/media-cache/` are separate. Their keys include the video SHA-256, language, processing code and tool revisions. Changed captions invalidate speech only. Use `--refresh` after language pack changes. Metrics and model analysis run again. `--partial` identifies an excerpt whose start cannot be taken as the original opening. Manual reviews in `hook-audit.json` stay separate.

One media job runs at a time per checkout. Ctrl+C cancels the foreground command. To gate processing on local recording or disk checks, point `SMM_MEDIA_PREFLIGHT` at a trusted absolute Bash script path or set `{"script":"/absolute/path/to/check.sh"}` in the agent's private `.local/media-preflight.json`. A nonzero exit stops the job before decoding.

After review, use the returned 20-character `analysis` ID with [content](../trends/CONTENT.md) to test a classified opening in a separate draft package. No automatic publishing, scheduling or campaign updates occur.


## Compare similar stories

```sh
node smm.mjs compare-media --studio demo-product
node smm.mjs compare-media --studio demo-product --post tiktok:1234567891234 --post tiktok:1234567891235
```

The command reads the latest full, linked reports with frame captions in this product. Omit post filters for the entire product. It writes `trends/story-pairs/index.html` and `pairs.json`. No model or network request is involved. Refresh the analysis first if you need newer archive counts.

Pairs require distinct videos on one platform. English caption patterns identify first appearances of motifs. At least three must occur in compatible order across multiple timestamps in each clip, cover half the combined distinct motifs and include more than generic desk, phone and app cues. Sparse sampling and caption errors can hide or invent similarities. The report shows the source times for review.

Organic posts by one creator with matched 72-hour scores are compared at that checkpoint. Otherwise only the latest archived counters are shown, with a warning. These counts may reflect different audience sizes, placement and time since publication. Never use this ratio as a causal estimate of a creative change.
