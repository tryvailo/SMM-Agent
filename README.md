# SMM Agent

[Search X and LinkedIn in a browser](#search-x-and-linkedin-in-a-browser) · [Write image posts](POSTS.md) · [Analyze a local clip](production/MEDIA.md) · [Review growth](trends/README.md)

**Create short videos or write X and LinkedIn posts with images.** Codex works from your product brief and approved local files. The same checkout can serve several products. Each product keeps its own sources, media, decisions and results.

[Methodology 1.3](METHODOLOGY.md) · [Find proven video formats](#find-proven-video-formats) · [Jobs to Be Done](#jobs-to-be-done-for-promotional-video) · [Audit and limits](AUDIT.md) · [Connect a product](#connect-a-product) · [Try the example](#try-the-example)

```mermaid
flowchart TD
    A["Product context + owner brief"] --> B["Audience · goal · format · KPI"]
    B -->|Text and image| V["X or LinkedIn · select an author for each post"]
    V --> K{"Required keyword and trend search per post"}
    V -.->|On request| BR["Search native Latest results in Chrome"]
    BR --> VR["Screen dated links · verify original and market"]
    VR --> K
    K -->|Insufficient sources| J["Hold · collect dated native posts"]
    J -.-> K
    K -->|Repeated phrase| G["Check product proof and image rights"]
    G --> Z["Original copy + PNG + alt text · private review"]
    B -->|Video| C["Check the idea, proof and rights"]
    R["Optional video research"] -.-> IQ{"Views and likes beat creator baseline?"}
    IQ -->|Yes| IM["Verify footage, audience and task"]
    IM --> C
    IQ -->|No or unknown| IR["Hold for research"]
    U["Reported problem · source and limits"] -.-> W["Consequence and visible product action"]
    W -.-> C
    N["Named comparison · guidance, trade-off and paired test"] -.-> C
    C -->|Evidence missing| H["Hold or narrow the claim"]
    C -->|Promotional video| JT{"Job, alternative and verified advantage?"}
    JT -->|Missing proof| H
    JT -->|Same promise after a product swap| RW["Rework the idea"]
    JT -->|Distinct and supported| D{"Owner selects an idea"}
    C -->|Supported editorial brief| D
    D --> E["Ads · selected script and local cut"]
    D --> F["Archive · story and local cut"]
    D --> I["Interactive · private companion"]
    D --> M["Education or storytelling · editor brief"]
    E --> T{"Overall and click ≥ 8 · no blockers"}
    T -->|Held| X
    T -->|Owner selects one cut| P["Calendar review · one placement code"]
    P --> O
    F --> Q{"Quality and phone checks"}
    I -->|Manual check| Q
    Q -->|Held| X["Private revision or stop"]
    Q -->|Pass| O["Owner reviews the exact cut"]
    O -.->|Confirmed publication| S["Match first-party events to the placement"]
    S --> L["Compare the KPI and decide what to repeat"]
    classDef green fill:#e5f4e6,stroke:#13654c,color:#143b31
    classDef dark fill:#103e32,stroke:#103e32,color:#dafa81
    classDef neutral fill:#f6f9f6,stroke:#779987,color:#24473c
    class A,B,C,E,F,I,Q,T,P,S,V,K,G,BR,VR green
    class D,O,Z,JT dark
    class R,H,M,X,L,U,W,N,J,RW neutral
```

## Choose your goal

| What you want | Start here | Where it stops |
| --- | --- | --- |
| Fresh posts and repeated phrases | [Native Chrome search](#search-x-and-linkedin-in-a-browser) | Dated candidates, original links, comparison windows and coverage gaps |
| A text post with an image on X or LinkedIn | [Choose the author and research each post](#write-posts-for-x-and-linkedin) | Private HTML, original copy, platform-sized PNG, alt text and source links |
| An idea from user complaints | [Reported problem and comparison checks](ADVERTISING.md#from-a-complaint-to-a-demonstration) | A scoped problem, proof shot and an explicit hold for unsupported comparisons |
| A defensible content plan | [Campaign brief](CAMPAIGNS.md) and [idea assessment](ADVERTISING.md) | Local HTML with requirements, evidence gaps and channel decisions |
| An ad, comparison, trend adaptation or launch | [Campaign scripts and production](AD_SCRIPTS.md) | Paired openings, a private cut and optional [calendar review with attribution](AD_SCRIPTS.md#send-one-cut-to-calendar-review) |
| A sourced archive story | [Editorial guide](EDITORIAL.md) | Local topic preview and, on request, an audited cut |
| A quiz or interactive story | [Round design](INTERACTIVE.md) and [companion](REELS.md) | Private phone preview and manually checked bundle |
| A tutorial, case study or customer story | [Direction choices](CAMPAIGNS.md#choose-the-direction) | Editor brief with sources and a proposed structure |
| A single video from an approved profile | [Standalone runner](#run-a-video-from-a-description) | Candidate for the local calendar or a private hold |

**Local by default.** Planning uses Node.js 24+ and Python 3.9+. No service account or API key is needed. Install the [local production dependencies](production/engine/README.md) before rendering. Setup can require downloads. Automatic narration currently supports English on the built-in production routes.

## Connect a product

Clone the agent beside your product. Keep the project and its private `.smm-agent/` directory out of the shared checkout.

```sh
git clone https://github.com/tryvailo/SMM-Agent.git
cd my-product
agent=../SMM-Agent/smm.mjs
```

Open the **product folder** in Codex. Use this example assignment and replace the decisions with your own.

```text
Read ../SMM-Agent/AGENTS.md and follow methodology 1.3.
Use the current README and approved local media. Check workspace status
and initialize my-product only if needed. Keep all inputs private.

Plan two English product-demo ads for new designers in the UK on
Instagram Reels. The goal is installs. Measure first launches per
1,000 impressions over seven days. Exclude quizzes and comparisons.
For each idea show the hypothesis, proof shot, evidence gaps and
reason to select or hold it. Use local files only. Stop at the plan.
```

For manual setup, use `node "$agent" status` first. For a new workspace, run `node "$agent" init my-product` and fill the returned [product profile](templates/product.json), or supply a complete file with `node "$agent" init my-product ./profile.json`. Record claims and limits in `sources.md`. [Archive-only workspaces](EDITORIAL.md) can use a smaller profile. A ready profile still needs a media and dependency check.

## Find proven video formats

SMM Agent measures unusual performance for each TikTok or Reels creator. The agent checks the story and its relevance before recommending an idea. No owner rating is needed.

```mermaid
flowchart LR
    A[Profile feeds] --> B[Compare with 12 earlier posts]
    B --> C{Both thresholds met?}
    C -->|Yes| D[Inspect the original opening and payoff]
    D --> E{Fits a viewer task?}
    E -->|Yes| F[Source + evidence + original proposal]
    C -->|No or unknown| G[Hold]
    E -->|No| G
```

> Find up to ten breakout videos from competitors in the last 90 days for this audience. Use public TikTok and Instagram profiles directly. Check each source and explain the numbers, audience fit and what we could demonstrate. Leave missing places empty. Stop before scripting.

Run locally against saved profile feeds. Add `--public` only for an authorized one-time search.

```sh
node "$agent" discover --scope launch --days 90
# Optional one-time refresh from native platforms
node "$agent" discover --scope launch --days 90 --public --limit 8
```

Choose `--days 90` for a wider search or keep the 30-day default. The window applies to candidates. Older posts can supply the 12-post baseline. The app reports actual coverage, which depends on public access. One pass never guarantees 90 days of history for every account.

Open **Measured breakouts** in the report or read the `shortlist` array in `shortlist.json`. The default screen requires at least 5,000 views and 100 likes, plus 3× the creator’s median views and 2× median likes. These configurable cutoffs identify unusual public totals. Clicks and purchases require separate evidence. A rounded counter must still clear the thresholds at its conservative lower bound.

For each idea, report the original link, publication date, both lifts, audience fit and the action to show in the product. Distinguish observed footage from an inference based on a caption. Flag coauthors and incentives. If only three relevant videos pass, return three.

[Sampling and configuration](trends/README.md#screen-breakout-videos) · [Optional editorial memory and query history](trends/README.md#review-references-and-improve-the-next-search)

## Write posts for X and LinkedIn

Choose `founder`, `cofounder`, `co-builder`, `team` or `expert` separately for each post. The example uses two different perspectives. Both are editable in the private brief. Use one flag for a single platform. English and Russian drafts are supported. PNG rendering needs Pillow 10+ and Arial or DejaVu Sans.

```sh
node "$agent" posts init launch --author x=cofounder --author linkedin=co-builder
# Complete the returned request.json and verify the product example.
node "$agent" posts research launch
# Follow the returned search plan for missing sources, then repeat research.
# Once researched, optionally refine the copy in the returned copy_edits file.
node "$agent" posts build launch
```

**Every draft needs a fresh keyword and trend check.** The offline research step searches a private sample of dated posts, compares two seven-day windows and ranks phrases separately for each topic and channel. A missing sample returns `needs_research`. Browser search can find candidates before drafting. A repeated phrase is a lead, with no promise of traffic or sales.

Review the text, image, alt text, product evidence and source links together in the returned HTML. X exports at 1600 × 900, LinkedIn at 1200 × 1500. The route stops before calendar entry or publication.

## Search X and LinkedIn in a browser

Start with a connected product and the post brief above. Review its keywords first. The agent groups phrases by platform, opens **Latest** results, checks dates and native links, removes duplicates and ranks repeated phrases per post. No search provider, paid API, data broker or browser extension specific to this project is required.

**In Codex**, use the [connected browser workflow](BROWSER.md#in-codex). For example, ask Codex to “Search X and LinkedIn in my connected Chrome session for the public keywords in the launch batch. Use Copy link to post if needed. Show fresh sources and compare the two weeks. Stop at the private report.”

**From a terminal**, use installed Chrome and the local Python Playwright library. This opens a temporary window. Sign in yourself if prompted. The optional `--copy-links` action can replace the system clipboard with a LinkedIn share link.

```sh
node "$agent" posts browser launch --plan
node "$agent" posts browser launch --public --login --copy-links
# After verifying individual sources in the returned review file
node "$agent" posts browser launch --review
```

Open the returned browser preview to inspect unverified leads. Only explicitly verified sources enter the writing workflow. An empty previous week means growth is unknown. Login walls, rate limits and unreadable cards are reported separately. [Commands, privacy, evidence and limitations](BROWSER.md)

## Jobs to Be Done for promotional video

**Why would this viewer switch today?** Before spending time on narration or rendering, describe the task, the available alternative, its limitation, the visible advantage and the decision the viewer can make. Then replace the product with the alternative in the story. Would the promise still hold?

| Example from a design tool | Decision |
| --- | --- |
| “Finish your proposal faster.” Any editor could make this promise. | **Rework** the angle, even with a perfect idea score |
| “Recover a paragraph without losing today’s prices.” Only the product demo is available. | **Verify** how the current workflow handles that task |
| The old file was overwritten. The demo restores one paragraph from history and keeps the new prices. Both observations have separate sources. | **Pass JTBD** and continue to the remaining checks |

The alternative can be a manual process. No competitor account or online lookup is required. Codex or an editor reviews the evidence and records the swap decision. The agent validates the [review fields](ADVERTISING.md#jobs-to-be-done), blocks incomplete or interchangeable ideas and checks the review again when rebuilding a campaign package. A pass alone gives no permission to render or publish.

## Start with the campaign brief

```sh
node "$agent" campaign init launch
# Complete the returned request.json once, then replan after changes.
node "$agent" campaign plan launch
node "$agent" campaign handoff launch --slot 1 --channel instagram
```

Read the returned `index.html`. The same [versioned route](METHODOLOGY.md#2-follow-the-shortest-valid-route) drives the CLI, JSON and HTML. The handoff describes one channel and slot. For ads, review `advertising.html`, complete the [private JTBD and rating cards](ADVERTISING.md#jobs-to-be-done) in `ad-review.json` and replan. Older cards need the new `jtbd` answers. Only offer shortlisted ideas to the owner for scripting.

For an owner-selected ad, run `node "$agent" campaign scripts launch --slot 1 --channel instagram`. Review the two openings and shared proof before [rendering the chosen take](AD_SCRIPTS.md#render-a-selected-script-locally). Campaign cuts stay in `campaigns/<id>/cuts/`. They need both overall quality and click motivation ≥ 8/10 with zero blockers. Rendering stops there.

To [send one selected ad for review](AD_SCRIPTS.md#send-one-cut-to-calendar-review), set `cut` to its exact directory name and run the following command.

```sh
node "$agent" campaign review launch --source "$cut"
```

The calendar shows the existing file, campaign, KPI and placement code. The code belongs to one take on one platform. Repeating the command preserves the code and review decision. No upload or publication occurs.

**Upgrading an existing campaign.** Rerun `campaign plan` with its slug and review the new revision before continuing. Old reports remain snapshots. Rebuild the selected script package and update any layout that references the old package.

## Decide whether to do more

| Question | Optional tools |
| --- | --- |
| What wording or openings should we test? | [Local discovery and trend review](trends/README.md), [creator baselines](ci/README.md#compare-formats), [draft alternatives](trends/CONTENT.md) |
| Can the viewer see the proof? | [Frame analysis, storyboards and local Remotion](VISUALS.md) |
| Is a weak closing line the problem? | [Bounded CTA revisions](AD_SCRIPTS.md#improve-the-cta-on-a-finished-cut) |
| Which change deserves a real test? | [Isolated creative experiments](VISUALS.md#5-creative-experiment-engine) |
| Do we need a weekly queue? | [Shooting briefs](production/README.md), [weekly plans](calendar/README.md#weekly-plans) and [feedback](ops/README.md#how-the-plan-changes) |

## Run a video from a description

Use this shortcut for one standalone video. It creates its own brief. To keep the exact script from a campaign, stay with `campaign render`.

```sh
# In a new product folder, from a short English description or JSON profile
node "$agent" run --mode sales --slug my-product --brief ./description.md --plan-only
# In an existing workspace, choose one of these previews
node "$agent" run --mode sales --channel tiktok --plan-only
node "$agent" run --mode editorial --topic "harbour clock" --channel reels --plan-only
```

Include the name, audience, market, goal, action, outcome, CTA and restrictions in a 10–5,000 character [description](templates/product.md). Prose extraction needs the [local model](production/engine/README.md#check-the-finished-cut). A complete JSON profile skips extraction. Inspect `evidence.json` and `production/briefs.json` in the printed job. An editorial run needs a [prepared archive](EDITORIAL.md#select-a-topic-and-preview).

For sales, open `jtbd_review.path` from the preview. Fill in the [same evidence and swap check](ADVERTISING.md#jobs-to-be-done). Preview again to see the blockers. Direct and weekly sales renders also require a current local review. Editorial stories, quizzes and text posts keep their own checks.

### Choose narration

After the owner requests production, repeat the preview command without `--plan-only`. Use `--voice-provider local` for local speech. A configured key never selects paid speech. See [voice installation](production/engine/README.md#optional-voice-and-portrait-models) and [optional approved media](production/README.md#automatic-video-inputs).

### Automatic edits after a low score

The runner allows three total attempts by default. Set `--max-attempts 1` to disable retries or choose up to five. Read `jobs/<root>/attempts.json` for scores, edits, the best version and stop reason. An editorial revision uses only unused approved lines. A held cut stays private and returns exit code 2.

Repeat the command to resume matching work. To revisit an older series, use `--from-job` with its 24-character root ID and the same mode, topic where applicable, channel and take. Changing the sources or media can require a new series.

## Review and publish

After installing the local calendar packages, open the printed loopback URL.

```sh
npm ci --prefix ../SMM-Agent/calendar --ignore-scripts --no-audit --no-fund
node "$agent" calendar
```

The [calendar](calendar/README.md) supports standalone cuts, weekly cuts and explicitly selected campaign ads. Check the exact version on a phone, approve it or request changes. Run `node "$agent" revisions` to read comments. Approval and local scheduling are separate from delivery. External publishing is outside methodology 1.3.

After a confirmed publication, [local metrics](ops/README.md#attribute-sales) can match eligible placement codes to first-party payments and refunds. A creator's view count and the local quality score cannot establish sales. See the [outcome rules](METHODOLOGY.md#5-interpret-quality-and-outcomes).

## Try the example

From the agent checkout, run either preview without accounts or API keys. The archive preview also needs Pillow and the local Python dependencies.

```sh
node plan.js examples/quickstart/product.json - tiktok screen
python3 -B examples/editorial/preview.py
```

The first command demonstrates the standalone text planner. The second compiles an archive story in a temporary workspace. Both use fictional inputs.

### Why the biggest post can lose

Run the example again from the agent checkout with [three synthetic posts](examples/quickstart/observations.csv).

```sh
node plan.js examples/quickstart/product.json examples/quickstart/observations.csv tiktok screen
```

The point-of-view post has 60,000 views, three times its creator's baseline. Two demos have 20,000 and 9,000 views, reaching 2× and 1.8× their respective baselines. **The planner selects the demo** because two creators cleared the 1.5× threshold. Look for `format: "demo"`, `support: 2` and `lift: 1.9` in the first idea in `campaign.json`. Sales remain unknown.

## Reuse the agent

To add another product, open its folder and repeat the [setup](#connect-a-product) with a different slug. The agent uses the current directory to select the workspace. It never selects a brand from your last session.

- `.smm-agent/products/<slug>/` holds the profile, research, drafts, media, renders and metrics.
- `.smm-agent/.local/calendar/` holds that project's decisions and publishing plans.
- Product-specific scenes stay in the project. The owner [approves the renderer](production/engine/README.md#use-a-renderer-from-your-project) for that workspace.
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
