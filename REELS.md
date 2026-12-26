# A private review cut from a checked script

Use this optional companion for a custom story, visual challenge, decade or completed-price quiz. It creates a phone proof and an internal cut from short spoken cues. The main [runner](README.md#run-a-video-from-a-description) still owns standard sales and editorial jobs, evaluations and approvals. This tool has no calendar, upload, approval or audience estimator.

## Try it in a new folder

Use macOS with Arial Bold and Georgia, Python 3.9+ with Pillow 10+ and NumPy, and a checkout beside your project. For MP4 add Node 24+, FFmpeg with libx264 and ffprobe on PATH. For local voice run `sh production/engine/install-voice.sh` from the agent checkout once with npm available. See [voice setup](production/engine/README.md#choosing-narration) for paid use. From an empty **private project** directory run the following commands.

```sh
agent=../SMM-Agent
profile="$agent/templates/archive-reel.json"
brief="$agent/examples/reels/story.json"
python3 "$agent/reels.py" idea "$profile" "$brief"
python3 "$agent/reels.py" plan "$profile" "$brief" review/story-plan
python3 "$agent/reels.py" plan "$agent/examples/reels/port.json" "$agent/examples/reels/quiz.json" review/quiz-plan
node --version
ffmpeg -version
ffprobe -version
python3 "$agent/reels.py" render "$profile" "$brief" review/story-v1 --voice-provider local
python3 "$agent/reel_bundle.py" review/cuts.zip review/story-v1
```

Each destination must be new. Keep review folders, voice-cache and all real inputs private and ignored by Git. A failure can leave a partial directory. Only use completed reports. Planning needs no key, speech model or API call.

## Prepare real inputs

1. Copy the [profile](templates/archive-reel.json) and a [story](examples/reels/story.json) or [quiz](examples/reels/quiz.json). Use a separate product directory for each brand. Give the project its own colors, voice names, audience, language, localized catalog notice, format descriptions and plain end text or a 1080 × 1920 endImage. Optional image paths are relative to the profile directory. Use trusted local PNG or JPEG files.
2. Before scripting, enter only the idea and sources. Follow [idea scoring](EDITORIAL.md#evaluate-ideas-before-drafting). The idea command returns Verify, Rework or Draft. Each source needs a locator, claim, limits, credit, verified flag and permission status. Use demo for original training material, review for explicit internal permission, cleared for documented use. Omit unlicensed material. A verified flag is an editor's assertion. The program cannot check a document, copyright or factual truth.
3. Test two openings, choose one and write the whole script. Check turn, resolution, pronunciation and evidence before dividing it into scenes. Use short, complete spoken cues. The first cue must equal the chosen opening. Each scene references a source. Use proof on a documentary evidence scene and image for its artwork. Only quizzes accept proofImage. For quizzes set format to challenge, decade or price. Follow [round rules](INTERACTIVE.md). Each of three scenes has three choices, a letter answer, matching source answer text, difficulty, reveal and explanation. Use an image for the clue and proofImage for the reveal. For a comparison include all objects in one image through the entire question. Without images the proof uses plain text panels. Never present training panels as originals.
4. Check the 360 and 390 pixel panels, timeline and idea report. Timings are in frames at 30 fps. Profile holds, pauses and duration are seconds. Caption pairs are size and line step in pixels. Break long sentences before recording. The renderer keeps each cue through the later of speech end or its reading allowance. Waiting starts there. It rejects overflow and excessive total time. Estimated and recorded durations can differ.
5. For [methodology 1.0](METHODOLOGY.md), use recordings or explicitly select `--voice-provider local`. A profile supplies a voice per provider. Pass the same explicit provider and optional `--voice` override on revisions. Outside the local workflow and only after payment approval, run `node "$agent/smm.mjs" voice-status` and select `--voice-provider openai` from the private project root. The adapter reads its key there or from the environment. Only spoken text goes to synthesis with voice and model settings. Keep the local cache private. A missing key stops the run. Record actual requests and available costs separately. Current voice adapters require English.
6. Inspect the encoded picture, sound, SRT and credits at normal speed and muted. Keep timecoded notes for both passes. Recheck changes. Review the approved text of credits, post and script for sensitive content. Use only trusted completed directories for the bundle. Supply one directory per episode after the new ZIP filename. The packer checks recorded file hashes and copies only the six final files per episode plus a local START.html. It cannot certify rights, detect rewritten reports or approve distribution. Keep the result internal.

## Archive montage

The same `reels.py` commands support moving archival images, side-by-side evidence, one spoken take per scene or round phase, and a decoded-frame check. Add a `montage` object to the **profile** to opt in. Omit it for the original cue-by-cue layout. Planning uses the same images and placement as rendering. A plan never records speech.

```json
{
  "montage": {
    "light": "#253d41",
    "muted": "#c5d6cd",
    "music": 0.008,
    "storyGap": 1.2,
    "labels": { "story": "MUSEUM STORIES", "challenge": "ARCHIVE CHALLENGE" }
  }
}
```

The light color sets the center of a gradient over the background. Labels default to the project name. Keep names and quiz titles short enough for one line. Omit music for silence or choose an original motif level from 0 to 0.025. There is no music during the countdown or end plate. The story gap follows each documentary take. The last take and each explanation get at least the profile gap. The breath setting can add space inside a detected sentence pause without speeding up speech.

### Optional end-card recording

Set `montage.endVoice` in the profile to a single object with four strings. Use `file` for the name of an approved mono 48 kHz 16-bit PCM WAV beside the profile (up to 2 MB), `sha256` for its lowercase SHA-256 digest, `text` for the verbatim line and `credit` for its attribution. To compute the digest on macOS, run `shasum -a 256 close.wav` with your filename. Keep this recording out of the scene cues and the take sheet. Without the setting the card stays silent.

Planning checks the file, duplicate speech and fit. Rendering places the recording ten frames into the existing card, leaving at least a quarter second after the cue. It uses the same file with any narrator and on offline replay, with no additional synthesis. The cue appears in the timeline, script and SRT. The picture stays clear of burned-in text. Check the credit, listen to the final transition and confirm the last word is complete. The decoded audit checks the clip against the approved recording while countdowns remain silent.

### Direct an image

Keep `image` and `proofImage` for single stills. Replace either with `layers` or `proofLayers`, respectively, for a camera move, a timed cut or a comparison. Use `proofTitle` to change the heading on a quiz answer. Here is the visual portion of a quiz scene. The editor supplies the scan and a verified source named `register`.

```json
{
  "layers": [
    {
      "image": "register.png",
      "source": "register",
      "crop": [120, 45, 840, 320],
      "to": [1.04, 0.6, 0.5]
    }
  ],
  "proofTitle": "The entry in full",
  "proofLayers": [
    { "image": "register.png", "box": [0, 0, 510, 725] },
    {
      "image": "register.png",
      "box": [540, 0, 530, 725],
      "crop": [120, 320, 840, 910]
    }
  ]
}
```

- Use one to eight PNG or JPEG layers, back to front. Each inherits the scene's source. Set `source` for a different photograph and add its own record to `sources`. The same evidence and permission checks apply to every record. All credits travel with the cut.
- `crop` is left, top, right, bottom in original pixels after EXIF rotation. Use a crop to keep a printed answer outside the entire question. Prepare a smaller copy of a scan exceeding 60 megapixels. Verify the comparison at both ends of the camera move.
- `box` is x, y, width, height inside the media area. The full area is 1080 × 1110 for a story, 1080 × 575 for a question, and 1080 × 725 for an answer. Default `contain` preserves the full crop at zoom 1. Set `fit` to `cover` to fill the box. Optional `fade` gives the bottom blend height in pixels.
- `from` and `to` select zoom (1–6), horizontal and vertical position (0–1 over the available travel). Default start is [1, 0.5, 0.5]. Omit the end to keep the start. All question layers remain present throughout. Motion stops before the timer. Check readable clues and actual visibility by eye.
- Optional `span` gives start and end fractions within a story or reveal. Use [0, 0.5] and [0.5, 1] for successive views. At least one layer must cover each frame. Each proof layer gets the profile proof hold. Question layers always span the full shot.

### Check comprehension

Run the [Cold Viewer Test](EDITORIAL.md#cold-viewer-test) on the script before paying for speech and on each revised MP4 before handoff. Save the [record](templates/cold-viewer.md) outside the delivery ZIP. A successful render does not score comprehension.

### Record and revise

Use explicit provider flags on the first render. The private output includes one WAV per spoken group, `takes.json`, estimated panels and `recorded-panels` for measured timing. Review both phone sizes. Split subtitles in the speech or explain array. A whole array is spoken together. Keep groups under a minute. Numbered marks in the take sheet are estimated seconds from the raw take start, one per caption transition. Listen and adjust them before signing off. Keep a copy of the original take sheet.

```sh
python3 "$agent/reels.py" render "$profile" "$brief" review/story-v2 --takes review/story-v1/takes.json
```

This command reuses the selected recordings offline. Supply no provider or voice flags. It checks the exact spoken text, caption splits, local WAV names and file hashes. To change only caption boundaries without changing the spoken words, remove the affected marks and let the program estimate them again. New spoken text needs a new voice run. Repeated OpenAI requests can use the private cache. A successful report counts actual synthesis requests and reused groups. The report does not calculate charges.

If the adapter rejects a take, the run stops. The message identifies the group in reading order and the zero-based WAV name. A story has one group per scene. For quizzes count the question and answer separately, starting with group 1 for the first question. Compare the indicated speech or explain array in the failed cut's `brief.json` with the source. Check spoken numbers, names and abbreviations. Keep transcript verification on. After correcting the issue and confirming the original spending authorization still applies, run the same provider and voice from the same project root into a **new** output directory. Verified unchanged groups are reused from the private cache. The failed group has no verified take. Include failed attempts in your budget log and confirm actual billing with the provider.

An export checks the timeline and SRT, decodes every video frame, compares the caption region and end card, and checks the mix for clipping, encoding drift and quiet intervals. An incomplete render has no successful report. Compare the words to the audio and sources yourself. Check rights, visual spoilers, overlaps and platform overlays before distribution. Never share private takes or source scans in a review ZIP.

## Review a series as a set

Keep a private ledger of stable episode ID, revision, duration, file hash, opening question, decisive object or source ID, answer and reveal time. Compare across formats and earlier batches. Match feedback to a version before interpreting it. Mark ambiguous references as unresolved.

- Replace a repeated object and answer when it would give away a later round. If a different question genuinely adds evidence, separate the appearances and put a challenge ahead of the explanation. Record that order in the handoff without scheduling anything.
- Use the [viewer record](templates/cold-viewer.md) for each revised cut. Decide whether to keep it, change presentation or order, replace a round, or rebuild the narrative. Record the first confusing timecode and evidence for the decision. Retest the fix and its neighbours.
- Decode every selected video and audio stream. Compare the actual timing, subtitle text, spoken figures, proof in the picture and final question. Verify the configured closing line appears once when enabled. Check the post, cover, description, source credits and all preview offsets against this revision.
- Extract the final bundle offline. Verify one selected revision per ID, file counts and hashes against the private ledger. Check every local link, player and format filter. Keep work files, keys, raw takes and review notes outside the bundle. State what was sampled, what was watched in full, any missing device or viewer evidence and whether publication rights remain open.
