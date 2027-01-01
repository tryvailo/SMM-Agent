# Production engine

Use macOS with the system SFNS font, Node.js 24+, Python 3.9+, Pillow, NumPy, FFmpeg and ffprobe. Configure the [evaluator](#check-the-finished-cut) before rendering. From the product folder, run `node ../SMM-Agent/smm.mjs render intro-A`. Add `--week YYYY-MM-DD` for a weekly brief. For direct commands from the agent checkout, set `PRODUCT` to the `directory` printed by `status`.

The [editorial runner](../../EDITORIAL.md) also uses the macOS Georgia font. Its archive plates preserve photo edges and include the image type and credit. Editorial scoring replaces sales-specific questions with questions about the story, sources and reasons to save or discuss. A supplied excerpt is context for the evaluator, not an independent source check.

For sales, the [Jobs to Be Done review](../../ADVERTISING.md#jobs-to-be-done) is required before voice or video production. A missing review stops the command and prints the product-local JSON path. Complete it and repeat the command. Weekly automation can carry a reviewed card in the [approved recipe](../../ops/README.md#automatic-production).

## Assemble the edit

- Run `research` with a completed direction file to build `production/briefs.json`. Save a matching [recipe](../../templates/recipe.json) in `recipes/<slug>.json`. Each scene needs a `bg` file in the configured media folder long enough for the shot. For the example ending at 3, 9 and 13 seconds, provide at least 3, 6 and 4 seconds respectively.
- `footage` shows the clip, `card` adds a heading, and `cta` adds the closing action and optional URL. Set `headline` or use the overlay. The second line uses `message` or, for the final shot, `url` or the profile's `site`. A `logo` is optional.
- For `VO` use `recording` or `recordingByVariant` to provide distinct A/B lines. For synthesis, remove recording fields and set `voice` and `speed`. `CLIP` requires `clip`, `transcript` and `row`. `NAT` has no spoken line.
- Omit `avatar` and `performance` for a screen-only edit. For a prepared `avatar`, set each scene's `perform` times in seconds for start, speech end and pause end. For portrait animation, configure `performance` with `portrait`, `seed`, `emotion` and `headMotion`. Use only approved materials.

## Use a renderer from your project

The built-in `footage`, `card`, `cta`, `story` and `archive` scenes need no extension. For product-specific scenes, keep the renderer source in the project's Git repository, for example `tools/reels/renderer/`. It is Python that runs with your user permissions, so the engine never loads it from the project. The owner reviews one version and installs a copy for one workspace.

From the product folder, list the files and their digest, read the code, then approve exactly that version.

```sh
node "$agent" renderer status --source tools/reels/renderer
node "$agent" renderer install --source tools/reels/renderer --digest "$DIGEST"
```

- Use a flat directory with `__init__.py` and up to 32 Python files of at most 256 KB each. Define `render` and `CLOSE` in `__init__.py`. Rendering imports every file, so leave out one-off scripts. Keep images, fonts, notes and other assets elsewhere.
- Status and installation never run the code. Rendering stops if the installed copy changes or the project source is changed, moved or deleted. Review the new version and install it again.
- Approval applies to one workspace path. Another project with the same slug needs its own. Moving the project folder also needs a new approval.
- Run `node "$agent" renderer remove` to revoke the copy. The project source stays in place. A scheduled worker loses the copy at once, or at the next `metrics` command if it is rendering. It receives a new approval at the next `metrics` command from the product folder. A blocked renderer is withdrawn from the worker with a message. Metrics, the schedule and stories with built-in scenes continue.
- Products stored under the agent checkout still use `.local/renderers/<slug>`. Set the evaluator for separate workspaces in `.local/runtime.json`, as described in [Check the finished cut](#check-the-finished-cut).

## Choosing narration

Both `run` (sales and editorial) and `render` default to local narration without reading credentials or asking for a provider. They accept `--voice-provider local --voice bm_george` or `--voice-provider openai --voice cedar`. Local runs retain the existing recipe default without a voice override. The OpenAI options are `cedar` (default), `marin` and `ash`. Existing recordings, clips and natural sound keep their own audio. Direct renders have fixed scene durations. Use `run` for automatic timing.

For OpenAI, run `pnpm --dir production/engine/openai install --ignore-workspace --frozen-lockfile --ignore-scripts` from the agent checkout once. Set `OPENAI_API_KEY` in the environment or the product root's ignored `.env` (for studio mode use the individual product directory). The environment takes priority. The presence check does not validate credit or permissions. Keep the file private. Local synthesis requires no OpenAI install.

Each new spoken cue goes separately to OpenAI Realtime using `gpt-realtime-2.1-mini`. The API bills generation, including changed lines on revisions and possibly failed generations. Use `--max-attempts 1` with `run` for one cut. Verified cues are reused in the private product's `voice-cache/`. Transcript mismatch, failure and missing credentials stop the run. Check pronunciations and timing, especially for numerals, and clearly disclose synthetic narration to viewers.

## Optional voice and portrait models

For local speech, run `sh production/engine/install-voice.sh` once from the agent checkout. Allow network access and about 500 MB of storage. The installer uses locked npm packages with install scripts disabled and verifies the model's SHA-256. Files live in `.local/voice`. Model downloads are disabled during synthesis.

The voice stack uses [Kokoro](https://github.com/hexgrad/kokoro), kokoro-js 1.2.1, `af_heart`, the [Q8 model](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/tree/1939ad2a8e416c0acfeecc08a694d14ef25f2231), [Transformers.js](https://github.com/huggingface/transformers.js) and ONNX Runtime on CPU. [FFmpeg](https://github.com/FFmpeg/FFmpeg) handles decoding, normalization, encoding and track checks. [Pillow](https://github.com/python-pillow/Pillow) and [NumPy](https://github.com/numpy/numpy) handle composition, timing and audio mixing.

Standard renders reuse a verified cached performance or stop before a network request. Use a prepared local avatar clip or screen-only edit if no take is cached. Outside [methodology 1.3](../../METHODOLOGY.md), an explicitly authorized direct `python3 -m production.engine` invocation may use `--allow-portrait-download`. A new portrait performance requires Python Playwright, Chrome with WebGPU on Mac and network access to load code and models. The adapter checks `engine.js` by SHA-256 and takes the tab offline before selecting the portrait or WAV. Review upstream changes before updating that hash. The input-specific cache in `media/performances` contains the take, presenter voice and `sync.json`. Reuse checks the take's hash and duration. Corrupt cache entries stop the build.

## Check the finished cut

Configure Tesseract with the profile language. Set `SMM_LLAMA_SERVER` and `SMM_AUDIENCE_MODEL` to your local llama-server executable and compatible model file, or set `server` and `model` in the agent's `.local/runtime.json`. The executable can also be on `PATH`. The evaluator uses a temporary loopback port and a single-use key.

Each `renders/<variant>-<id>/` contains `video.mp4`, `voice.wav` (speech and clip audio without music), `subtitles.srt`, `cover.jpg` and `timeline.json`. Burned-in captions and SRT share timing. Within-line timing uses text length unless the recipe supplies it. Check resolution, frame count, codecs and track durations. A `local_draft` still needs a review of claims, rights, final lines and disclosures.

After track validation, `production.audience` writes `audience.json` with hashes, OCR evidence, voice-to-mix checks, scores, comments and blockers. Eight criteria cover the opening, problem, curiosity, product clarity, demonstration, trust, benefit and reason to click. Two measure subtitle readability and pace. Each contributes up to ten points. Review requires at least 80/100 and zero blockers. If evaluation fails, the command reports an error and preserves the video outside the approval queue.

## Replace a cut and check the presenter

Set `WEEK` to the week start and `RUN` to the previous render directory name. For a replacement, the new timeline records the previous version. For facial checks, use the name of the run you want to inspect.

```sh
python3 -m production.engine "$PRODUCT" intro-A --week "$WEEK" --supersedes "$RUN"
python3 -m production.engine.check_lips .local/face-check "$PRODUCT/renders/$RUN"
```

A passing replacement needs fresh owner approval. The calendar retains history and removes the superseded local draft for that brand, week and variant from active review. Approved cards and slots already sent to Buffer remain visible.

The optional network-assisted check is outside methodology 1.3. It loads [MediaPipe](https://github.com/google-ai-edge/mediapipe) before taking the page offline. It measures landmarks in every final frame, expecting close-ups at the start and end and a circular portrait in between. Results include the video hash, missed detections, lip gap relative to mouth width, eye opening, correlation with speech volume and peak offset within six frames. Angle and face shape affect the measurements. Watch close-ups with sound to judge expression and phoneme timing.
