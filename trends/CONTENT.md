# Trend-to-Content Engine

Generate **three sales scripts**, each with two alternate openings and a shared body. One command reads the latest local measurements, analyzes opening formats and builds a private review package. The editor can keep working on the active plan while reviewing the proposals.

```mermaid
flowchart LR
    A[Local profile and topics] --> D[Match a topic to an opening]
    B[Watcher and local snapshots] --> C[Compare two growth intervals]
    V[Hook reviews and frame scans] --> C
    C --> D
    D --> E[Three draft scripts]
    E --> F[Compare openings A and B]
    F --> G[Review storyboard, VO and subtitles]
```

## Run

From a configured sales workspace, set `agent` to the shared `smm.mjs` file.

```sh
node "$agent" content --channel tiktok
node "$agent" content --channel reels --topic "version history"
```

Use a keyword from the product profile for `--topic`. Without it, the engine rotates through topics, preferring previous topic links on the selected references. With one topic it varies the opening device across three scripts. TikTok is the default. The studio checkout supports `--studio <slug>`. For an archive story use the [editorial workflow](../EDITORIAL.md).

The default writer uses local product copy and language-specific templates. It needs no model, network or provider account. To read a local OpenOutlier file, add `--library /absolute/path/to/openoutlier.db`. No separate refresh command is necessary. The [watcher](../ops/WATCHER.md) collects on its own schedule. **Draft generation runs on demand**, separate from collection. It never schedules, approves, synthesizes or publishes.

Add `--local-model` for optional opening proposals using the existing local audience model and its Python dependencies. Configure `SMM_LLAMA_SERVER` and `SMM_AUDIENCE_MODEL` on that machine. The server uses loopback. The model receives the product brief and selected narrative device. Check the writer field per script. After two rejected copy attempts the script uses product copy. An unavailable explicitly requested model stops the run. Review all statements and shot feasibility before production.

## Interpret the evidence

- **Rising** requires two or more independent creators in one format. The post must be linked to a brand, published within seven days, measured within 24 hours and have three precise readings from one provider. Each interval spans 1–24 hours. The latter views per hour must reach 1.5 times a positive prior rate with at least five additional views. A majority of each supporting creator's comparable posts must pass. A counter decrease, a zero denominator or a missing observation cannot establish growth.
- **Lead** means only one creator passes. **Archive** means an example reached 1.5 times its own account median without replicated current acceleration. The archive threshold applies to a reference, not the entire format. **Original** uses the product brief alone. No status establishes conversion.
- Paid posts, other platforms and carousels stay out. Unknown promotion stays separate from organic placement. The engine reads reviewed opening notes and classifies the device. Where only a local frame scan is available, it can identify text density, rapid visual changes or a steady low-text opening in the first three seconds. These structural signals form separate groups. They do not establish speech, intent or scene meaning. The review queue retains missing and partial evidence. Use cleared clips and the [visual review workflow](../production/README.md) to add coverage.
- When rising formats exist, the engine prioritizes them. Reusing one reference for several treatments does not create additional votes. The opening device guides the product's own shot and copy. Reference clips never enter the package.

## Optional product cues

Store `content-cues.json` beside `product.json`. Each key is a profile keyword. All fields are optional. Use the spoken language of the product and verify the demonstration against approved assets. The `task` is a verb phrase, `object` a noun phrase. The optional `demo_audio` reserves three seconds of natural sound without narration.

```json
{
  "version history": {
    "task": "send this design to the client",
    "object": "the file name",
    "shot": "Hold on two files with similar names.",
    "tension": "Only one of these was approved.",
    "overlay": "Ready to send?",
    "demonstration": "Open the approval history in the demo project.",
    "reveal": "Hold on the approved version.",
    "anchors": ["file", "design", "approved"]
  }
}
```

## Output

The CLI prints the paths to an HTML review and a ZIP. The private `trends/content/<id>/` directory contains the analysis, sources, timings, shot directions, six voiceover texts and six draft SRT files. The two variants of each story differ only at the opening. The subtitles use estimated durations. Check them against recorded audio later. The latest path is saved in `trends/content/<channel>.json`. The original direction file, calendar, production jobs, sales observations and approvals stay unchanged.

## Draft from a reviewed clip

Use the `analysis` ID from [analyze-media](../production/MEDIA.md) after checking the opening. Run this from the agent checkout with your own ID.

```sh
node smm.mjs content --studio demo-product --channel tiktok --from-analysis 0123456789abcdef0123
```

The first draft uses the selected opening device. Two other concepts use distinct devices. All three get two openings and a shared continuation per concept. The generator takes only the device name from the clip. Copy, proof, CTA and optional cues come from the product. The review links back to the source analysis. A changed report, a mismatched product or platform, a partial clip or an unclassified opening cannot be imported. No campaign files are replaced.
