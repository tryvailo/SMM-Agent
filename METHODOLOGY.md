# SMM Agent methodology 1.3

**One brief, one decision at a time.** Each assignment starts with a viewer, a question or problem, an observable outcome and a way to judge it. Finish at the owner's requested milestone. A request for research ends with evidence and a recommendation. A request for a plan ends with a plan.

[Setup](README.md#connect-a-product) · [Brief fields](CAMPAIGNS.md) · [Audit and limitations](AUDIT.md)

## 1. Set the scope

Work from the current product directory. Read the approved material, run `node "$agent" status` and use the returned private directory. Initialize it only once. Keep stable context in `product.json`, citations and uncertainties in `sources.md` and the assignment in `campaigns/<id>/request.json` for video or `posts/<id>/request.json` for written posts. A new goal can use the same product with a new campaign. Never share product URLs, customer data, claims, accounts or results across workspaces.

| Decision | What to record before selecting an idea |
| --- | --- |
| Who and why | Audience, situation, problem or question, intended change |
| What to deliver | Goal, direction, allowed and excluded formats, topics, channels, volume, market, language, restrictions |
| What to test | One angle per assignment, the decisive proof or source and the expected viewer response |
| How to judge | One primary KPI, the comparison baseline, denominator where relevant, observation window and a decision rule |
| Where to stop | Evidence, plan, scripts, private render or review. Keep publication separate |

For video, use the [campaign fields](templates/campaign.json) for the brief. Write the angle and proof in `assignments` when known. Use `constraints` or the private source notes for the measurement rule. The software validates the brief structure. The editor checks whether the proposed test can answer the question.

## 2. Follow the shortest valid route

For [text and image posts](POSTS.md), use the shorter route below. It replaces the video script and production checks. The keyword and trend search is **required for each post**. No video score establishes readiness for a written post.

1. Set the audience, goal, topic, channel and author role. Pick the role for each channel independently.
2. Search that channel's dated observations for the topic. When the owner requests a fresh search, [collect visible browser results](BROWSER.md) before drafting. Compare distinct authors using each phrase in two consecutive seven-day windows. Record links, terms, uncertainty and the reason for the choice. Keep provisional browser counts separate from reviewed evidence. Hold the batch if a post lacks two verified recent authors for one phrase.
3. Verify the product example, restrictions, asset rights and credits separately. Use the selected phrase to write original copy from the chosen perspective. Check readability, image and alt text together.
4. Return a dated private preview with sources for owner review. Refresh the search after an input change or UTC day rollover. Nothing is sent to a platform.

For video, use these stages.

| Required decision | Work and output | Stop condition |
| --- | --- | --- |
| 01 · Brief | Resolve the owner's choices and define the KPI. Produce the normalized brief and route. | `needs_input` or conflicting instructions |
| 02 · Evidence | Identify the one thing the viewer must see or understand. Check the claim, scope, source, rights and restrictions. Mark each inference as a hypothesis. | Missing proof, disputed facts, unclear permissions or a failed format check |
| 03 · Idea | State why this angle might work for this audience. Apply the direction's idea check. Present the strongest eligible idea and its uncertainty per channel. | Verify or revise weak ideas. Wait for owner selection |
| 04 · Script | On a supported route, test two openings in text with the same payoff. Choose one. Write one continuous script, then the shots, original material, captions and ending. | Unclear payoff, invented benefit or unsupported promise. Wait for a production request |
| 05 · Production | Assemble one requested take locally with approved files. Inspect sound, frame timing, proof, credits and captions on a phone with sound and muted. Apply the appropriate quality check below. | Failed, missing or stale audit stays private. Record the reason and a bounded next edit |
| 06 · Owner review | Return the exact version, evidence, quality result, limitations and a recommendation. Owner chooses approve, revise or stop. | A changed cut needs a fresh review. Approval never sends a post |
| 07 · Outcome, only if live | Bind a confirmed placement to dated first-party measurements. Compare equal windows and decide repeat, change one factor, stop or wait. | Unavailable or incomparable results remain unknown |

For a campaign, `campaign plan` produces the route. `campaign handoff` reads one slot and channel. The plan and handoff carry `methodology_version`, common `stages`, `optional_stages`, `after_publication` and the intended review destination in `review_scope`. Each slot's `stages` adds only its format-specific checks before selection. These lists describe the work. They do not run jobs. Read the slot's method, channel blockers and decision together.

## 3. Apply the chosen direction

| Direction | Required evidence and review | Supported output |
| --- | --- | --- |
| Text and image for X or LinkedIn | Per-post search, verified example, selected voice and cleared artwork | [Private posts, PNGs, alt text and evidence](POSTS.md) |
| Advertising, comparison, trend adaptation, product updates | Product action and visible result, credible next step, [ad idea review](ADVERTISING.md). A verified idea needs a score ≥ 8/10 and no blockers per channel. | [Selected ad scripts and local cuts](AD_SCRIPTS.md). Review privately or [send one selected cut to the calendar](AD_SCRIPTS.md#send-one-cut-to-calendar-review) |
| Editorial | One approved local archive index, excerpts, cleared media and credits. [Score the question and supported answer](EDITORIAL.md#evaluate-ideas-before-drafting) before drafting. | [Archive runner](EDITORIAL.md#select-a-topic-and-preview) using a separately selected topic. Eligible cuts enter local calendar review |
| Interactive | Verified answers, three fair rounds, reveal timing, readable clues and rights. Apply the editorial idea check and [round rules](INTERACTIVE.md). | [Companion](REELS.md) with phone proof and manual review. Private bundle |
| Educational or storytelling | Document an audience question, a sourced example or authorized account and a clear resolution. | Editor brief. Choose a compatible recipe separately before production |

For editorial stories and interactive rounds, run the [Cold Viewer Test](EDITORIAL.md#cold-viewer-test) before narration and on the exact export. Resolve any missing causal link before recommending the cut for approval. Record self-review and independent feedback separately.

For a series, [compare the exact cuts together](REELS.md#review-a-series-as-a-set). Check that the opening question is answered by the evidence, listen without the picture and run the [interactive task test](INTERACTIVE.md#test-the-task-before-setting-the-timer) where applicable. Include the version and observed coverage with every recommendation.

### Jobs to Be Done

Every promotional video needs a [switching decision](ADVERTISING.md#jobs-to-be-done). Describe when the task arises, what the audience does today, where that fails, what changes on screen and why acting now matters. Document the current alternative and product result independently. If the same story works after swapping in the alternative, revise the angle or ask the owner to commission educational content separately. Never change direction automatically.

Campaigns enforce this before the shortlist. Standalone sales runs check before narration and direct or weekly sales cuts before encoding. A verified difference only clears this step. The existing rights, comparison, scoring and owner decisions still apply.

### Complaint and comparison evidence

Use this branch for promotional work grounded in user feedback. Leave it out of unrelated campaigns.

1. Start with an approved local report. Group similar problems by task, remove duplicate accounts of the same incident, and check examples that contradict the proposed angle. Record the sample limits. A missing feature request may describe an old version, setting or plan.
2. Separate the observed problem from the possible cost to the viewer. Write one question, the action a viewer can repeat and the resulting decision. Preserve a [dated, anonymized source](ADVERTISING.md#from-a-complaint-to-a-demonstration) in the assignment. Keep the viewer's story distinct from the reviewer's experience.
3. For a product demonstration, show the action in the current product. For a named comparison, verify official documentation and perform one matched task in each product. Document when each option fits. Missing support keeps the comparison on hold. A separately commissioned private concept can illustrate the planned edit with clearly attributed documentation. It cannot advance the campaign or enter calendar review.
4. Test a search question and a consequence-led opening when either could change a decision. Keep the task, ending, channel and observation window fixed. Direct the viewer to a relevant demonstration. Track comparable, attributed outcomes. A review, a search query and a high-view post answer different questions.

**Format-specific checks.** A named comparison or alternative needs separate dated evidence for each product under the same conditions. A before/after shot needs the same input and framing. A trend adaptation needs rising visual evidence for the same topic, channel, placement and format from at least two independent creators. A staged demonstration must be identified. Check release dates, versions and availability for updates. Never substitute a different format when evidence is missing.

**Production boundaries.** Built-in narration currently requires English. The campaign router ends other languages at planning. `run`, weekly rendering and the companion have their own inputs. They do not import selected campaign scripts. For a one-off assignment with an already approved brief, reuse that brief directly and apply the same editorial checks once.

## 4. Spend extra effort only when it changes a decision

### Select video references by observed performance

When the brief asks for successful examples, run the [breakout screen](trends/README.md#screen-breakout-videos) first. Use the creator's 12 preceding comparable posts for each channel. Choose 30 days by default or `--days 90` for a wider search. Keep the same evidence thresholds in both windows and allow earlier history for the baseline. Require both absolute reach and engagement and a lift in each. Report the sampling window, accounts, candidates, passes and missing data. Never fill a quota with unverified leads. A single exceptional post supports a format hypothesis. Require independent creators for a recurring trend and attributed results for a conversion claim.

The agent checks each original for the actual hook, payoff, audience fit, risks and a task the product can demonstrate. Present only suitable examples with evidence and an original proposal. Keep a separate count of editorial exclusions. No owner vote is required for research. [Explicit preferences](trends/README.md#review-references-and-improve-the-next-search) can narrow the topic or guide keyword searches. They cannot promote a failed reference. Approval of the finished work is a separate decision.

The optional keyword and trend steps below apply to video. The written post route always requires its own channel-specific research.

| Optional work | Use it when | Skip it when |
| --- | --- | --- |
| [Keyword and competitor discovery](trends/README.md#discover-videos-by-keyword) | Audience language or references could change the angle. Use local terms and approved exports. | The question is clear and there is no relevant local sample |
| [Trend and hook review](trends/README.md#run-a-one-time-review) | A choice depends on a repeatable pattern. Show independent creators, a weaker example, dates, sample coverage and the first visible or spoken beat. | The idea is original. Label it as a test. A requested trend still has to meet its evidence rule |
| [Visual analysis, storyboard or Remotion](VISUALS.md) | A specific proof shot, reveal or layout is hard to read. Inspect the storyboard before paying the cost of a render. | A simple demonstration already communicates the outcome |
| [CTA revision](AD_SCRIPTS.md#improve-the-cta-on-a-finished-cut) | A campaign ad has a weak closing action and the offer is verified. | The real issue is trust, proof or audio |
| [Visual comparison or experiment](VISUALS.md#5-creative-experiment-engine) | One unresolved choice could change a decision. Keep the control and vary only the hook, visual or closing. | There is no usable control or no action would follow. Avoid running both comparisons for the same question |
| Calendar, weekly feedback, attribution | The workflow supports calendar review or the owner has confirmed a live placement and supplied measurements. | Reviewing private campaign concepts, drafts or an unpublished test |

Existing local ad research is read automatically when the market matches. New collection is optional. Without reviewed examples the research component earns zero of its ten percentage points. Never fill it with sample metrics. Compare like placements within each creator's baseline, distinguish age-matched counts from screening data, and keep search demand, reach and sales separate. [Scoring details](ADVERTISING.md#how-research-points-work)

## 5. Interpret quality and outcomes

- **General production check** · The finished cut needs a current audit, at least 80/100 across ten criteria and no blockers. Verify the exported file, captions, audio and context. Editorial evaluation asks about the insight and discussion potential. It requires no sales CTA.
- **Campaign ad check** · Also require click motivation ≥ 8/10, including on the first render. Use the returned ad status. The raw `audience.json` pass covers general quality. A tie or conflicting model ratings call for human inspection. Scores estimate readiness and cannot establish conversion.
- **Revision budget** · The standalone `run` command allows 1–5 total attempts, default 3 including the original. An explicit campaign CTA revision allows 1–3 additional attempts. Stop on a pass, a blocker, no useful change or exhaustion. Never repeat an unchanged cut to chase a score.
- **Companion check** · Use the phone preview, source, fairness, timing and encoded-media checklist. Record manual sign-off. Do not assign a simulated standard audit to this route.

### From a finished ad to a measured placement

1. The campaign route defaults to `private_campaign`. Choose the exact finished ad with the owner. Run [campaign review](AD_SCRIPTS.md#send-one-cut-to-calendar-review) once for that directory. It validates the current recipe, script package and audit, then registers one code on the script’s platform.
2. Review the existing file in the calendar. Approve it or return a comment. A changed cut needs a new review. A planned date or an approval leaves the placement unconfirmed.
3. Carry the code through the product’s own checkout or event export. Record the real post ID and publication time and import [first-party events](ops/README.md#attribute-sales). Follow the code back to the campaign revision, slot, take and channel. Leave unobserved outcomes unknown. Keep weekly story rankings separate.

### Decision record

Keep one short note per selected placement in the private workspace. Reuse the brief, source links and previous review instead of making another deck.

```text
Campaign / revision / slot / channel / take
Audience and situation → angle → visible proof or source
Expected behavior → primary KPI / denominator / comparison window / baseline
What was observed → what is inferred → what remains unknown
Current decision → reason → one next change or stop
```

**Example · promotion.** A designer needs to recover an earlier edit. Show a missing line and its restoration. Test whether a loss-focused opening increases first launches per 1,000 impressions versus the result-first opening. Fix the channel, audience, proof and CTA. Without linked first launches, report the quality check and leave the business result open.

**Example · editorial.** A viewer wonders why a town clock stopped. Reveal a dated repair entry and its limits, then show the consequence. Compare seven-day saves per 1,000 reached accounts with similar stories on that account. If reach is unavailable, report raw saves separately and defer the rate comparison.

Use [local attribution](ops/README.md#attribute-sales) for confirmed payments and refunds. Other business events need first-party records supplied by the product. Organic comparisons are directional. If counts are too small, windows differ or multiple factors changed, keep the result inconclusive.

## Operating boundary

Version 1.3 runs from local files after dependencies and models are installed. No hosted collection, speech, analytics or scheduling service is required. Use local voice or recordings, cached presenter assets and the local evaluator. Keep optional remote adapters, public refresh flags, model downloads, schedules, uploads and posting outside this procedure. No product-private workspace belongs in the shared Git history.
