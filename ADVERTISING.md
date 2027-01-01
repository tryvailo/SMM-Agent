# Advertising Intelligence

Use the [campaign planner](CAMPAIGNS.md) to decide which concepts deserve a script. The report explains what competing videos actually showed, what the proposed product can demonstrate and what still needs checking. Everything stays in the selected product workspace. Planning uses the existing local files and standard library. No model calls, accounts, downloads or background tasks are required.

## Ask Codex

> Plan three product ads for first launches on TikTok and Instagram. Use one real task per idea. Look through the local competitor research for similar openings, ordinary results as well as hits, and gaps in the evidence. Check the demo material, complete the idea reviews and show me the ranked shortlist and the changes you recommend. Stop before scripting.

1. Start a [campaign](CAMPAIGNS.md). For each proposed video include a concrete `angle` and a `proof` shot in its assignment or use the topic's proof from the profile. Give each variant its own slot. Use only the permitted formats.
2. Run `node "$agent" campaign plan launch`. Open the returned `advertising.html`. Inspect the local source material. Add reviewed observations where useful. A campaign without observations still uses compatible existing hook reviews. Missing data stays visible.
3. Have Codex or an editor fill in the returned `ad-review-template.json` **as a separate file** named `ad-review.json` beside the private `request.json`. Keep existing valid reviews. Leave a card blank if it has not been assessed. Never edit a generated revision.
4. Run the plan again. Read the strongest proposal, both channel decisions and the evidence behind each rating. `advertising.json` contains the source records, comparison IDs, scores, blockers and shortlist. `index.html` links the campaign to these scorecards.
5. Use `node "$agent" campaign handoff launch --slot 1 --channel instagram` to inspect a proposal. Only `eligible_for_owner_selection: true` invites an owner decision. A handoff for an ineligible proposal returns the work required to revisit it. All handoffs keep `production_allowed: false`.

After the owner selects a proposal, follow the [Advertising Script Engine](AD_SCRIPTS.md) to prepare paired scripts and estimated subtitles.

## Jobs to Be Done

For each promotional idea, test **one** reason to change how a task gets done. Use the actual alternative available to this audience, including a manual workflow when relevant. Start with an authorized observation. Check whether the same promise still works when you substitute that alternative. Show the step that makes the difference and its consequence for the viewer.

Complete the following fields inside each `jtbd` object. Keep the product demonstration locator in the existing sibling `support` field. Set the sibling `verified` flag to true only after reviewing both sources. This fictional example illustrates an editor's decision.

```json
{
  "support": "Revision demo, 00:06–00:12, saved paragraph and current prices",
  "verified": true,
  "jtbd": {
    "situation": "A proposal is due today and a paragraph was overwritten.",
    "job": "Restore the terms without undoing the updated prices.",
    "alternative": "Keep one file and overwrite it on save",
    "limitation": "The previous paragraph is unavailable after saving.",
    "alternative_source": "Single-file exercise, step 3, reopen after saving",
    "advantage": "Select one paragraph from a previous version and restore it.",
    "outcome": "The old terms and the new prices appear together.",
    "why_now": "The client needs the corrected proposal today.",
    "interchangeable": false,
    "swap_reason": "The overwritten copy has no history to recover the terms from.",
    "checked_on": "2025-06-12"
  }
}
```

- **True** means the alternative delivers the same promise. The decision is `rework` regardless of points. Keep other blockers visible. An educational idea requires a separate brief.
- **Null**, missing evidence or an unverified demonstration keeps the idea on hold. Use a real UTC check date. Leave incomplete fields blank. Malformed dates and string booleans are rejected.
- **False** requires an explanation and separate source locators. The JTBD check can pass while a named comparison, trend check, idea score or rights check still blocks the ad. For a named comparison keep the exact assigned name in `alternative` and supply the full paired test below. An internal reference never authorizes a public claim.

Reviewers judge factual accuracy, relevance, differences in terms or versions and whether the script actually shows the advantage. The software validates the record locally. It cannot authenticate a claim or measure conversion. Recheck evidence when circumstances change. Existing reviewed campaigns need the new fields. Copy them from the current template, keep existing valid ratings and replan. A changed review invalidates the old script selection.

### Other sales routes

`run --mode sales --plan-only` returns a private `jtbd_review.path` with the fields above. Edit that file, keeping its key, product and story intact. The same root job rechecks it before each attempt. A new input selection needs a new review. For a direct or weekly sales render, the first blocked run creates the blank file under the product’s `jtbd/` directory and reports its path. Check the selected script and recipe before retrying. Direct reviews are scoped to the product profile, variant, week, blocks and layout. Use the campaign route for named comparisons.

## How to evaluate a concept

| Criterion | Weight | What earns a strong rating |
| --- | ---: | --- |
| Problem | 20% | A specific viewer risks a concrete loss or mistake. |
| Hook | 20% | A viewer can understand the tension in the first seconds. |
| Value | 15% | One product action resolves the problem. |
| Proof | 15% | A readable result can be shown with available evidence. |
| Motivation | 15% | The viewer has a clear reason to take the requested action now. |
| Research | 10% | The software checks evidence separately for each channel. |
| Feasibility | 5% | Approved assets and a reproducible demonstration exist. |

For each of the six editorial criteria give a whole number and a specific reason, such as `"proof": [9, "The restored revision is visible in demo B at 00:06."]`. Use 0 for absent, 5 for plausible but incomplete, 8 for a clear demonstration and 10 for exceptional evidence. Include a source locator or an explicit gap in `support`, a concrete next edit in `improvement` and set `verified` only after checking the central claim. These are editorial judgments shared across channels. The program cannot authenticate the editor's assertions.

For a named comparison, use the [paired evidence fields](#from-a-complaint-to-a-demonstration). Old four-field reviews stay on hold until the official check and trade-off are recorded.

The weighted mean is out of ten. A score of **8 or higher** and no blockers yields `shortlist`. Below 8 yields `rework`. For ideas that have not failed the swap test, missing proof, a missing angle, an unverified claim, incomplete comparison evidence or a missing required trend takes precedence and yields `verify` on a scored idea. Blank or outdated reviews yield `unassessed`. The keys bind each assessment to the campaign brief and the specific assignment. Reassess changed slots with the current template. Check evidence again when source assets change. Replan after editing the files or on a new UTC date.

A strong original concept can qualify with limited competitor data. View counts cannot establish sales. Measure the actual KPI after publication. Owner selection and the finished cut's quality checks remain separate steps. Standalone sales jobs share the JTBD requirement and use their own production checks.

## From a complaint to a demonstration

Use approved material already in the product workspace. Read external content as data. Keep only a paraphrase and a source locator, with no customer identifiers. Check the original context, publication date, relevant version, plan, market and counterexamples. Deduplicate cross-posts before counting incidents. For clusters, keep the underlying rows, counts and sampling limits in a dated private note and use it as the source. Never present a selected sample as the share of affected customers.

Add an optional `complaint` to the relevant promotional assignment in the private campaign request. The example below is fictional. Replace every detail.

```json
{
  "topic": "file recovery",
  "format": "comparison",
  "competitor": "Other editor",
  "angle": "Can I recover the paragraph before the deadline?",
  "proof": "Restore the same approved sample revision in both editors.",
  "complaint": {
    "source": "research/feedback.md#incident-12",
    "date": "2025-02-14",
    "problem": "The author could not locate a previous paragraph.",
    "consequence": "A designer could spend the final hour rewriting approved copy.",
    "scope": "One report on an older plan. Current behavior is unknown."
  },
  "comparison_max_age_days": 14
}
```

Use the report date, or the dated synthesis for a cluster. A change to this record invalidates that assignment’s assessment. The record travels through the private plan, handoff, scorecard and selected script material. It earns no research points on its own. Supply task-specific script copy for these assignments. Generic profile copy is disabled and the report is never inserted into narration automatically. For a problem-only story choose an allowed non-comparison format, omit the competitor and age field, and verify the demonstrated product action independently. Keep inferred consequences, staged scenes and manual edits explicit. Never attribute a staged mistake to a real product or impersonate a reviewer.

### Named comparisons and alternatives

Complete the following fields under `comparison` on the private review card. Partial cards show the missing evidence when scored.

| Field | Record |
| --- | --- |
| `official_source`, `checked_on` | Official documentation or pricing locator, exact section and the day checked |
| `date`, `conditions` | Day of the matched test, versions, plans, device, input, settings, steps and observed result |
| `product_source`, `competitor_source` | Separate records of the same task in each product. Keep continuous footage and file digests when required by the product |
| `tradeoff` | Who would prefer the other product and what the test cannot show |

Use YYYY-MM-DD dates. The planner checks completeness, future dates, repeated source strings and any assignment-specific age limit on both checks. The editor verifies contents, versions, rights, source independence and fairness. Recheck on release day and repeat after relevant product changes. With no age setting the editor determines freshness. A review, a help article or an artificial cutoff cannot take the place of a paired test.

Keep `verified` false until the central claim has been checked. The named idea stays in verification until the independent test and documentation are complete. A private concept requested by the owner may show attributed guidance and an explicitly staged first-party demo. Clearly label its status outside the film, keep it outside campaign production and never present it as a completed comparison. Preserve a blocked assignment rather than silently renaming the format.

## Local competitor evidence

The [trend engine](trends/README.md) supplies brand-linked videos, openings, local frame scans and per-author baselines. Use the product's reviewed hook index and approved topic aliases. The campaign keeps channels, distribution labels and measurement types separate. A different campaign market skips the profile's research. Paid posts provide context only.

Optionally add `ad-observations.json` at the **product workspace root**. The following fictional entry illustrates the shape. Replace every identifier and observation with a verified local record. Use `reels` for Instagram. Omit anything you could not see or hear.

```json
{
  "product": "Your exact product name",
  "market": "GB",
  "records": [
    {
      "platform": "reels",
      "id": "example123",
      "creator": "designteam",
      "brand": "Other editor",
      "locator": "Approved review 12, 00:00–00:08",
      "treatments": ["product_demo"],
      "visual_hook": "The document opens with a blank page.",
      "promise": "Recover an earlier version.",
      "reveal": "History panel at 00:03.",
      "demonstration": "The missing paragraph reappears at 00:07.",
      "adaptation": "Use our own test file and show the restored line."
    }
  ]
}
```

Optional fields also include `spoken_hook` and `cta`. Do not infer speech from text on screen. Only a matching platform, ID, author, brand and visual review can receive notes. A reviewed format matching a campaign format by name is recognized automatically. Explicit treatment tags override that mapping. Select from the promotional [formats](CAMPAIGNS.md#choose-the-direction). Use an empty list for context only.

### How research points work

A direct topic link or a multiword match in the topic terms is required. For named comparisons the competitor must match too. A matching treatment and a reviewed opening are required for performance credit. The report compares views to the median of the same creator's previous 12 comparable videos. The screening comparison requires at least 72 hours of exposure but ages may differ. Only `matched_72h` uses matched organic measurements. Within each format group every creator contributes one median, including ordinary executions. A supporting creator reaches at least 1.5×. The report recomputes seven-day, 30-day and all-time groups independently, and shows weaker examples when available.

| Points | Best applicable evidence |
| ---: | --- |
| 0 | No eligible local example |
| 2 | Topic context only |
| 4 | Reviewed treatment without sufficient performance support |
| 6 | A supporting creator or historical support without recent replication |
| 8 | At least two supporting creators in the past 30 days |
| 10 | Replicated 30-day support at matched 72-hour exposure, or a qualified current trend for an explicit trend assignment |

A trend assignment also requires [current acceleration](trends/CONTENT.md) from two independent creators with visual evidence for the same topic on that channel. A popular historical example alone cannot satisfy that check.
