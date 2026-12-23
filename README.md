# SMM Agent

**Make a sales video or tell a story from your archive.** Select the goal independently of Instagram Reels or TikTok. Both modes create a local video for owner review.

[Editorial guide](EDITORIAL.md) · [Sales workflow](#run-a-video-from-a-description) · [Connect a product](#connect-a-product) · [Download the PDF](diagrams/workflow.pdf)

![Two production modes with independent inputs and a shared review gate](diagrams/modes.svg)

## Start with the campaign brief

Tell Codex the goal, direction, permitted and excluded formats, channels, audience, volume and success metric. The [Campaign Brief and Content Router](CAMPAIGNS.md) keeps these choices private to the current assignment. One product can have several independent campaigns.

```sh
node ../SMM-Agent/smm.mjs campaign init launch
# Fill the returned request.json or have Codex complete it from your instructions.
node ../SMM-Agent/smm.mjs campaign plan launch
```

Open the returned HTML to review the proposed work and evidence gaps. Planning runs offline and stops before scripting. Selecting slots for scripts is a separate step. The commands below remain available for individual jobs.

### Which ads deserve a script?

[Advertising Intelligence](ADVERTISING.md) compares locally reviewed competitor videos with each creator’s usual reach. Codex or an editor checks the idea and its proof. The planner calculates channel support and ranks ideas for owner selection. Open `advertising.html` for the source examples, scores and recommended edits.

```mermaid
flowchart LR
    A[Campaign brief] --> B[Local competitor evidence]
    B --> C[Idea and proof review]
    C --> D{Evidence complete?}
    D -->|Missing| E[Verify sources]
    E --> C
    D -->|Yes| F{At least 8/10?}
    F -->|No| G[Revise idea]
    G --> C
    F -->|Yes| H[Owner selection]
    H --> I[Script A/B and timed shots]
    I --> J[Script review]
    J -->|Classic| K[Local production]
    B --> P[Visual Pattern Intelligence]
    P --> Q[Visual Storytelling Engine]
    J -->|Optional storyboard| Q
    Q --> R[Local Remotion frames]
    R --> K
    K -->|Optional fixed script test| S[Control, Paper and Spotlight]
    S --> T{Eligible unique winner?}
    T -->|Yes| M
    T -->|Tie or held| N
    K --> L{Cut passes quality checks?}
    L -->|Pass| M[Owner review]
    L -->|CTA mode, weak click score| O[Revise closing card and voice]
    O -->|Up to three new cuts| K
    O -->|Limit reached| N
    L -->|No| N[Private revision]
    classDef green fill:#e5f4e6,stroke:#13654c,color:#143b31
    classDef dark fill:#103e32,stroke:#103e32,color:#dafa81
    class A,B,C,D,E,F,G,I,J,K,L,N,O,P,Q,R,S,T green
    class H,M dark
```

### Turn selected ideas into advertising scripts

After the owner chooses ideas, the offline [Advertising Script Engine](AD_SCRIPTS.md) builds a pair of openings per channel, a shared demonstration, evidence and CTA. Review the shot list in your browser or open the ZIP for the narrator text and estimated subtitles. For a custom story, Codex fills the returned private copy template and reruns the command.

```sh
node ../SMM-Agent/smm.mjs campaign scripts launch --slot 2 --slot 1
```

### Plan the visual story

[Visual Pattern Intelligence and Visual Storytelling Engine](VISUALS.md) measure changes, visible text and optional presenter placement by channel. Preview a shot-by-shot plan with its sources, then select the optional local Remotion compositor for camera movement, evidence close-ups and timed captions. Small samples use explicit defaults.

```sh
node ../SMM-Agent/smm.mjs visual-patterns
node ../SMM-Agent/smm.mjs campaign storyboard launch --package "$PACKAGE" --slot 2 --channel tiktok --take A
```

### Produce selected campaign cuts

[Campaign production](AD_SCRIPTS.md#render-a-selected-script-locally) connects a saved script package to the Production Engine. Use local Kokoro narration, an optional prepared video avatar, approved product footage and synchronized captions. The finished MP4 goes through a local quality audit. Passing cuts remain private for owner review.

[Automatic CTA improvement](AD_SCRIPTS.md#improve-the-cta-on-a-finished-cut) uses the original audit to revise a weak closing invitation. Add `--improve-cta` after preparing the private action, benefit and destination. The agent tests up to three new cuts and requires at least 8/10 for both click motivation and overall quality, with no blockers. The click score is a local viewer simulation.

### Compare three edits of one script

[Run a visual concept test](VISUALS.md#4-compare-three-visual-treatments-of-one-finished-ad) on a finished campaign cut. The local runner preserves the original audio and subtitles, renders Paper and Spotlight, measures the output at 8 fps and ranks eligible cuts. Compare them in one private browser view. Simulated click scores are estimates.

```sh
node ../SMM-Agent/smm.mjs campaign concepts launch --source "$CUT"
```

### Decide which ad change is worth testing

The [Creative Experiment Engine](VISUALS.md#5-creative-experiment-engine) compares one verified control with three isolated changes. Swap the hook, the visual treatment or the closing action. The plan screens 8–12 combinations and reuses relevant cuts. No publishing or paid model calls. Keep the control when the evidence is inconclusive.

```sh
node ../SMM-Agent/smm.mjs campaign experiment launch --source "$CUT" --input experiment.json
# Add --voice-provider local to render and compare after inspecting the plan.
```

## Choose narration

Run `node ../SMM-Agent/smm.mjs voice-status` from the product folder to check key presence without making a request. Interactive runs ask before synthesis. With a key, the first choice is paid OpenAI Cedar. Without one, the first choice is local Kokoro. A noninteractive CLI with a key requires an explicit choice. Previews never synthesize. Keep the same flags to resume a job.

```sh
node ../SMM-Agent/smm.mjs run --mode editorial --topic "harbour clock" --voice-provider local --voice bm_george --plan-only
node ../SMM-Agent/smm.mjs run --mode editorial --topic "harbour clock" --voice-provider openai --voice cedar --plan-only
```

These are free previews. For a vetted production entry remove `--plan-only`. See [voice setup, consent and costs](production/engine/README.md#choosing-narration) before using paid narration.

## Choose your goal

From an existing product workspace, use one of these commands. The preview stops before narration and rendering.

```sh
agent=../SMM-Agent/smm.mjs

# An Instagram Reel that demonstrates your product
node "$agent" run --mode sales --channel reels --plan-only

# An Instagram Reel about a topic in your private archive
node "$agent" run --mode editorial --channel reels --topic "harbour clock" --plan-only
```

Swap the example topic for your own. Remove `--plan-only` to produce a cut. A sales workspace can use both modes after you add an archive. Existing `run` commands keep the sales workflow and TikTok default. Editorial defaults to Reels.

**On a new computer**, follow [the archive setup and Codex prompt](EDITORIAL.md). To test the editorial path with fictional material, run `python3 -B examples/editorial/preview.py` from this checkout. The runner uses a prepared local JSON or SQLite index. It does not scan arbitrary files or connect to your production database.

For a custom archive cut, [evaluate the idea](EDITORIAL.md#evaluate-ideas-before-drafting), check [participation and reveals](INTERACTIVE.md) and use the [Reels companion](REELS.md). It can preview a fictional brief, time a quiz against recorded speech and export a local review cut. The regular runner and its approval gates remain separate.

## Sales workflow

![Eight connected steps from product setup to sales. The green column shows built-in tools, the right column lists inputs, and the amber section identifies missing automation. Sales feed back into the next brief.](diagrams/workflow.svg)

**Explore each step.** After cloning, open [diagrams/capabilities.html](diagrams/capabilities.html) in a browser, or expand the list below. The guide follows one fictional product through the workflow.

<details>
<summary><strong>See the commands and outputs for all eight steps</strong></summary>

Run these commands in your product folder using the [setup instructions](#connect-a-product). Each row shows an example for that stage. Codex prepares the editorial inputs between commands.

| Step | What happens | What to inspect |
| --- | --- | --- |
| 01 · [Product](#connect-a-product) | Codex turns your README into an audience, goal and demo ideas. `status` checks the profile. | `product.json` and `sources.md` |
| 02 · [Competitors](ci/README.md) | `ci` builds a report from local data. Enable public discovery and monitoring separately. | `report.html` and `intel.json` |
| 02a · [Continuous Trend Watcher](ops/WATCHER.md) | Optional direct polling of public TikTok and Instagram profiles with a local macOS timer. Follow new posts, view growth and 6/24/48/72-hour checkpoints. | Private dashboard and SQLite history |
| 02b · [Trend Intelligence](trends/README.md) | `trends` compares each post with 12 earlier posts by the same creator. Inspect repeated openings across creators entirely offline. | `trends/index.html` and `trends/hooks.json` |
| 02c · [Trend-to-Content Engine](trends/CONTENT.md) | `content` checks view acceleration, analyzes openings and prepares three product-specific scripts with A/B hooks. | Private review page, storyboards and subtitle ZIP |
| 03 · [Hooks and keywords](production/README.md) | `research --media` scans clips. Codex reviews openings and compares them with supplied keyword data. | `production/shortlist.json` and `visuals.json` |
| 04 · [Creative brief](#make-a-video) | `plan` drafts two hooks. Codex writes scenes and a weekly plan. `research` compiles timed briefs. | `direction.json` and `production/briefs.json` |
| 05 · [Video](production/engine/README.md) | `render intro-A` assembles approved media, narration, graphics and subtitles. | `video.mp4`, `voice.wav`, `subtitles.srt` and `cover.jpg` |
| 06 · [Review](#review-and-publish) | The evaluator scores ten criteria. `run` can rewrite and retry. `revisions` retrieves owner comments. | `audience.json` and the revision queue |
| 07 · [Publishing](calendar/README.md#schedule-through-buffer) | `calendar` saves local plans. You confirm each Buffer submission. | A local slot or a submitted Buffer job |
| 08 · [Feedback](ops/README.md#how-the-plan-changes) | `metrics run` matches sales and may swap eligible stories. Rebuilding requires an enabled recipe. | `metrics/feedback.json` and the production log |

</details>

## Run a video from a description

From a **new product folder** beside SMM Agent, give the runner a short English description or a complete [product profile](templates/product.json). It creates the workspace, reads local research, picks a topic, compiles two hooks, narrates one cut, renders the MP4 and submits a passing version for **local owner review**. It never approves, schedules or publishes.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" run --slug my-product --brief ./description.md
```

Use a 10–5,000 character document with the exact name, audience, market, goal, action, observable outcome, call to action and constraints. The [local evaluator](production/engine/README.md#check-the-finished-cut) also drafts the initial profile from prose. Verify the generated claims before approving a cut. JSON profiles skip extraction. A changed source cannot silently replace the workspace. Edit the active profile shown by `status` instead.

For an **existing product**, run `node "$agent" run`. Add `--channel reels` or `--take B` to choose a different platform or opening. Defaults are TikTok and A. In the legacy agent checkout, use `node smm.mjs run --studio <slug>` for a specific existing studio product.

- **Preview first.** Add `--plan-only` to stop after the brief. With a structured profile this skips local inference. Read `evidence.json` and `production/briefs.json` under the printed job path. Run again without the flag to continue.
- **Prepare once.** Install the [render dependencies](production/engine/README.md), calendar dependencies and local Kokoro voice. Set the local evaluator paths. Automated narration currently supports English. Without approved media, the output is an animated text video. Add an optional [asset manifest](production/README.md#automatic-video-inputs) for real product proof.
- **Use local research.** The runner reads existing competitor sources, measurements, keyword exports and feedback. To refresh external data, run [competitor discovery](ci/README.md) separately. With no comparable evidence it uses a product hypothesis.
- **Resume safely.** Repeat the same command after an interruption. Each product has its own `jobs/<id>/status.json`. Matching inputs reuse the completed brief, narration, encoded video and audit. A failed evaluator resumes from the private MP4. Changes to the profile, assets, channel, take or research produce a different job.
- **Read the result.** `review` means the audit passed and the cut is available in [the calendar](#review-and-publish). Refresh an open calendar. `held` (exit 2) retains the video and reasons in the job folder. Check the stop reason and the attempt history. Technical errors return a nonzero exit. A passing audit never grants approval.

The single-video runner keeps its own brief and recipe. Existing weekly schedules, other renders and approved profiles stay intact.

### Automatic edits after a low score

```sh
node "$agent" run --max-attempts 3
```

The default budget covers **one original and up to two revisions**. Use 1 to turn off retries or set a total of up to 5. This applies to `run`. Direct renders, weekly production and owner comments keep their existing workflows.

1. The evaluator checks the actual MP4. A score of at least **8/10 with zero blockers** ends the loop and opens local review.
2. For a held cut, the local editor sees the weakest criteria, notes and previous scripts. It can rewrite the opening, action, payoff and call to action. The product profile, media, recorded quote and destination stay fixed. If a proposal contains no usable change, the runner looks for an unused line in the same product’s topic or call to action. A configured demo can only reuse its button and the product CTA in this fallback. Only a changed script can trigger another render. The runner rebuilds the brief, voice, timing, subtitles and video, then audits the new export.
3. If a rewrite scores worse, the next edit uses the strongest available cut, preferring unblocked cuts. The runner stops early for technical blockers it cannot fix through speech or if no valid new line remains. A held series stays private. Check factual claims, avatar timing and the final call to action yourself.

Read `jobs/<root>/attempts.json` for the scores, changes, best job and stop reason. The CLI prints the best video and its audit. Each job retains its own brief and MP4. Repeating the command reuses prior work. Raising the limit adds only the remaining attempts. A runtime failure stops the command so you can fix the dependency and resume.

To revisit an older series, pass `--from-job` with its 24-character root ID and the same channel and take. This uses the original manifest without overwriting the current one. The profile, research and referenced media must still match. Start a new series after changing those inputs.

## What still needs automation

| Missing capability | How it works today |
| --- | --- |
| **Future idea · trend-triggered scripts and calendar review** | Deferred. Run a one-time search, inspect the evidence and decide whether to draft. No background trigger creates scripts or calendar entries. |
| **Automatic edits from owner comments** | The calendar records a comment. Codex or an editor updates the scene or recipe, then renders a new version for review. |
| **Choosing a winning hook by sales** | The agent can prioritize a story using attributed sales. Comparing its two openings still requires a separate analysis of retention and conversions. |

**Verify for each product.** Check coverage for the accounts you track, confirm a live Buffer post on each channel and verify that checkout preserves the post code. Public view counts reveal reach. Only your own order data can establish attributed sales.

**Owner approval stays in the workflow.** A current score of at least 8/10 with no blockers unlocks review. You decide whether to publish.

## Try the example

With **Node.js 24+** and Git, run this from the folder where you keep your projects. After cloning, the example runs locally without accounts, API keys or a model download.

```sh
git clone https://github.com/tryvailo/SMM-Agent.git
cd SMM-Agent
node plan.js examples/quickstart/product.json - tiktok screen
```

The [fictional product](examples/quickstart/product.json) helps designers find the approved version of a mockup. The command prints a new folder under `examples/quickstart/runs/`. Open `campaign.json` or compare the two `.txt` voiceover drafts. The folder also contains a storyboard, estimated `.srt` subtitles and a results CSV.

| Time | What the viewer sees or hears |
| --- | --- |
| 0–3 s · A | “Which mockup did they approve?” |
| 0–3 s · B | “Version three has the sign-off.” |
| 3–9 s | Open the version history and look for the green check. |
| 9–12 s | Zoom in on the approval beside version three. |
| 12–15 s | “Share your first proof.” |

Only the opening changes. The `-` skips competitor measurements, so this is an original test idea. The [example shooting brief](examples/quickstart/direction.json) shows how an editor could compress it into a 13-second cut. Rendering comes later.

### Why the biggest post can lose

Run the example again from the agent checkout with [three synthetic posts](examples/quickstart/observations.csv).

```sh
node plan.js examples/quickstart/product.json examples/quickstart/observations.csv tiktok screen
```

The point-of-view post has 60,000 views, three times its creator's baseline. Two demos have 20,000 and 9,000 views, reaching 2× and 1.8× their respective baselines. **The planner selects the demo** because two creators cleared the 1.5× threshold. Look for `format: "demo"`, `support: 2` and `lift: 1.9` in the first idea in `campaign.json`. Sales remain unknown.

## Connect a product

### 1. Open your product folder in Codex

Keep the clone next to an existing project, or create a folder containing only a [product brief](templates/product.md). The examples below assume this layout. An absolute path to SMM Agent works too.

```text
Projects/
├── SMM-Agent/           Shared tools
└── my-product/          Open this folder in Codex
    ├── README.md        Or your own product brief
    └── .smm-agent/      Created on first use
```

### 2. Give Codex a starting point

Paste this into the product session. Replace `README.md` with the document you want Codex to use.

```text
Read ../SMM-Agent/AGENTS.md and follow it for this product.
Use README.md as the source. Check workspace status, then initialize
my-product only if no workspace exists. Keep all work in this project.

Draft an English profile for the US market. Identify the audience,
one conversion goal and three moments we can demonstrate on screen.
Record sources, assumptions and missing facts. Give me two hooks per
moment for TikTok and Reels. Use local files only. Stop before rendering.
```

Codex reads the source, writes the profile and can run the commands below. If you prefer to run them yourself, start a shell **in the product folder**. Set `agent` again in each new shell.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" init my-product
node "$agent" status
```

Run `init` once. With a completed [JSON profile](templates/product.json), use `node "$agent" init my-product ./profile.json` instead. Demo profiles are reserved for examples. For an existing workspace, start with `status` and edit the reported `profile` in place.

### 3. Check the profile and generate drafts

Fill in the product name, description, audience, market, language (`en` or `ru`), goal and call to action. Add a `competitors` array (it can be empty) and at least one topic with a unique `keyword`, a `pain`, an `action`, a `result` and visible `proof`. A website and hashtags are optional.

When `status` reports `"ready": true`, the profile is valid. Check media and model availability separately. All product file paths below are relative to the `directory` printed by `status`.

```sh
node "$agent" plan tiktok screen
node "$agent" plan reels avatar
```

Each run creates a fresh draft package in `runs/`. The `avatar` option plans shots with a presenter. You supply or generate the presenter during production. The profile controls the language of your copy. Some CLI messages, generated report headings and calendar controls are in Russian.

## Find an opening worth testing

Use [keyword discovery](trends/README.md#discover-videos-by-keyword) to find potential competitors and videos on TikTok and Instagram. Run `node "$agent" discover` for local matching or `node "$agent" discover --public --query "version history"` for a one-time public search. Open `trends/discovery/index.html` to compare direct topics, adjacent ideas and coverage. Check each author's identity and example before accepting a reference.

With Python 3.9+ installed, rebuild the local [competitor report](ci/README.md) and [video shortlist](production/README.md) from your product files.

```sh
node "$agent" ci
node "$agent" trends
node "$agent" research
```

Run `node "$agent" content --channel tiktok` or `node "$agent" content --channel reels` to [draft three scripts from local trends](trends/CONTENT.md). The output separates growing formats, early leads, historical references and original hypotheses. Your active plan stays intact.

For a one-time check of selected public accounts, run `node "$agent" watcher run --public` with the owner's permission, then `node "$agent" trends`. Review the 7-day and 30-day windows before selecting a reference. Start a recurring timer only on an explicit request with `node "$agent" watcher schedule --public`. Use `node "$agent" watcher status` to open the [continuous watch report](ops/WATCHER.md) and `node "$agent" watcher stop` to disable it. The timer is independent of daily sales and production. Coverage depends on the public counts each platform exposes.

Open the [offline trend report](trends/README.md) printed by `trends`. Optionally pass `--library /absolute/path/to/openoutlier.db` to read a local OpenOutlier library. The command uses no external API. It separates provisional lifetime lift from matched organic results at 72 hours. Only the latter can promote references in the local research shortlist.

Start with reviewed accounts in `discovery.json` or post URLs in `links.json`. With permission to query public sources, use `ci --discover --watch --refresh`. For authorized local clips, use `research --media /absolute/path/to/clips`. Serpstat exports and OpenOutlier are optional. Neither service is required for planning.

| Question | Evidence to use |
| --- | --- |
| Which posts attracted attention? | Compare measured views within each platform in `production/ranking.json`. |
| How did the opening work? | Review the first frames, spoken promise and time to product proof. Record visible evidence in `visuals.json`. |
| Which words do customers search for? | Record the query, market, date and source. Search volume measures search demand. |
| Did a format outperform the creator's usual posts? | Supply comparable 72-hour observations using the [CSV rules](ci/README.md#compare-formats). |
| Did our video sell? | Match confirmed posts to first-party orders and refunds using [campaign codes](ops/README.md#attribute-sales). |

```text
Review the available clips for this product. For each proposed hook,
show the source ID, first visible frame, promise and time to proof.
Separate full reviews from partial clips and metadata. Use the supplied
keyword export where relevant. Propose seven stories with two openings
each. Flag ideas that still need evidence. Do not publish.
```

## Make a video

1. **Choose a story.** Have Codex prepare `direction.json` using the [template](templates/direction.json). Include two hooks, shot instructions, spoken lines and end times. Set `refs` to reviewed post IDs, or `[]` for an original idea. Run `node "$agent" research` again to build `production/briefs.json` and `production/kit.zip`.
2. **Choose a cut.** Use an ID from the compiled brief, such as `intro-A`. For a campaign, have Codex write the [seven-day plan](calendar/README.md#weekly-plans) in `production/weeks/YYYY-MM-DD.json` and run `node "$agent" metrics status`. Check `issues` before continuing.
3. **Prepare the edit.** Put approved footage and recordings in `media/` and adapt the [recipe](templates/recipe.json) in `recipes/intro.json`. Match the scene count and durations. Configure the [rendering tools and local evaluator](production/engine/README.md) before running the next command.

```sh
node "$agent" render intro-A
```

For a weekly cut, append `--week YYYY-MM-DD` using the actual week start. Each completed render has its own folder under `renders/` with `video.mp4`, `cover.jpg`, `voice.wav`, `subtitles.srt` and `timeline.json`. Check `audience.json` for the score and reasons.

| Stage | What you need |
| --- | --- |
| Drafts and calendar | Node.js 24+. Install the calendar packages once using the command below. |
| Local research and metrics | Python 3.9+. Public collection also uses curl and yt-dlp. |
| Editing and review | macOS with SFNS, FFmpeg, ffprobe, Pillow, NumPy, Tesseract with the relevant language data, llama-server and a compatible local model. |
| Optional production tools | Kokoro for local speech, or a prepared voice track. Portrait animation needs Playwright, Chrome with WebGPU and an initial download. |

## Review and publish

![A failed audit sends the cut back for fixes. A passing audit sends it to the owner, who can request changes or approve. Each channel requires a separate confirmation.](diagrams/review.svg)

```sh
npm ci --prefix ../SMM-Agent/calendar --ignore-scripts --no-audit --no-fund
node "$agent" calendar
```

Open the printed URL. Set `SMM_PORT` if the port is busy. A current score of **8/10 or higher with no blockers** unlocks review. The score estimates clarity and readability. Watch the video with sound to check facial motion, claims and the reason to click.

- **Request changes** with a comment. Run `node "$agent" revisions` in a second shell with `agent` set. A new render needs a new review.
- **Approve a cut** and save a local time and caption for each platform. Local plans stay on your machine.
- **Schedule through Buffer** by connecting the intended account, checking the final package and confirming each channel. See the [calendar guide](calendar/README.md) for reminders and uncertain delivery.

## Let results guide the next week

Run `node "$agent" metrics run` to read local measurements and generate per-channel codes for eligible cuts. Carry each code through checkout, register the published post, and import trusted sales and refunds. A shared profile link alone cannot identify which video drove a purchase.

The [feedback rules](ops/README.md#how-the-plan-changes) can reorder eligible future stories. Review `metrics/feedback.json` for the evidence. Daily monitoring on macOS and [automatic production](ops/README.md#automatic-production) are separate opt-ins. Both leave publishing with the owner.

```text
Read the latest feedback for this product. Show which stories moved
and why. Separate paid orders, competitor growth and untested ideas.
For the next eligible story, prepare one revised cut using approved
assets. Stop at owner review and report any quality blockers.
```

## Reuse the agent

To add another product, open its folder and repeat the [setup](#connect-a-product) with a different slug. The agent uses the current directory to select the workspace. It never selects a brand from your last session.

- `.smm-agent/products/<slug>/` holds the profile, research, drafts, media, renders and metrics.
- `.smm-agent/.local/calendar/` holds that project's decisions and publishing plans.
- Git ignores the workspace by default. Back it up separately, including the [scheduled metrics directory](ops/README.md#scheduled-storage).
- The [standalone studio](studio.html) supports manual imports. Legacy agent-local `products/` and `.local/` data stay separate.

### Run the tests

From the agent checkout, after installing the calendar packages, run the following suites.

```sh
node --test tests/*.test.js
node --test calendar/*.test.mjs
python3 -m unittest discover -s production
python3 -m unittest discover -s tests -p 'test_*.py'
```
