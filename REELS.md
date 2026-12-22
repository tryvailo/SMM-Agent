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
5. Ask for the voice before synthesis unless already selected. A profile supplies a voice per provider. Pass the same explicit provider and optional `--voice` override on revisions. Only after payment approval, run `node "$agent/smm.mjs" voice-status` and select `--voice-provider openai` from the private project root. The adapter reads its key there or from the environment. Only spoken text goes to synthesis with voice and model settings. Keep the local cache private. A missing key stops the run. Record actual requests and available costs separately. Current voice adapters require English.
6. Inspect the encoded picture, sound, SRT and credits at normal speed and muted. Keep timecoded notes for both passes. Recheck changes. Review the approved text of credits, post and script for sensitive content. Use only trusted completed directories for the bundle. Supply one directory per episode after the new ZIP filename. The packer checks recorded file hashes and copies only the six final files per episode plus a local START.html. It cannot certify rights, detect rewritten reports or approve distribution. Keep the result internal.
