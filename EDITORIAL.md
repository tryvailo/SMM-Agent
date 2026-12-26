# Editorial Reels from a private archive

Choose the **goal** before choosing the channel. An editorial Reel answers a question. A sales Reel demonstrates a product and asks the viewer to act. Both can run in the same product workspace.

![Sales and editorial workflows converge at owner review](diagrams/modes.svg)

## Give this instruction to Codex on the computer with your archive

> Use the SMM Agent repository beside this project. Make an editorial Instagram Reel about “[topic]” for “[audience]”. Inspect only the archive folders and read-only tables I identify. Confirm which dates, statements, captions and image permissions can be supported. Build a private archive index using the editorial guide. Score each idea from the audience’s perspective before drafting. Show me the decision and rationale, then the continuous script, both openings, the turning point, the resolution, sources, credits and open questions before rendering. Keep the source documents, account data and media out of the shared agent repository. Never schedule or publish.

The adapter between a particular database and the archive index belongs **in the private project**. Codex can prepare the first export there and automate subsequent exports once it knows the schema. The shared runner consumes the local index and photos. It has no database password, generic crawler, automatic image rights checker or built-in connection to a specific product.

## Try the methodology without a real archive

From the agent checkout with Node.js 24+, Python 3.9+, Pillow and NumPy installed, run

```sh
python3 -B examples/editorial/preview.py
```

The example writes to a new temporary workspace. It uses [a fictional clock story](examples/editorial/archive.json) and three geometric illustrations, prints the workspace and paths to the brief and evidence, then stops. A sample entry cannot be rendered through the runner. No account, inference server or voice download is needed for the plan.

## Set up on the archive computer

1. Clone or update SMM Agent beside the product directory. Open the **product directory** in Codex. Keep each product's archive, approved assets and local configuration on this machine.
2. Run `node ../SMM-Agent/smm.mjs status`. If the workspace already exists, reuse the printed directory. A full [product profile](templates/product.json) can use both goals. For a new blog-only project, fill a local copy of [editorial-profile.json](templates/editorial-profile.json). This profile requires no sales offer, competitor list or CTA.
3. Only for a new workspace, run the following commands with your own slug and profile file.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" init my-publication ./profile.json
node "$agent" status
```

4. Inside the printed `directory`, put **one** of `archive.json` or `archive.sqlite` beside `product.json`. Put authorized image files under `media/`. Use relative paths, including subfolders. The files stay in the product's ignored workspace. Never commit source materials to the agent.
5. For both goals, keep a full sales profile and the archive in that directory. To expand a blog-only workspace later, replace its active profile with a completed full profile with the same exact name. Recheck older audits after changing any profile.

## Choose the editorial format

For a documentary, follow a single question through to its resolution. For quizzes, visual challenges, decade guesses or auction results, first read [Interactive editorial Reels](INTERACTIVE.md). Use its round brief and playback checks alongside the idea and story reviews below.

## Evaluate ideas before drafting

For each editorial post, article or video, including a single requested topic, assess the angle before writing hooks, scripts or shot lists. Save a short card in the private product brief. Reassess when the question, audience or evidence changes. For an existing script, label the assessment retrospective.

Start with a specific viewer and what they already know. State the question they would stay to answer, their likely guess, the evidence that changes it and what they can do or retell afterwards. Identify the moment they might leave and one concrete fix. Compare competing angles on the same terms.

| Criterion | Weight | Test from the viewer’s perspective |
| --- | ---: | --- |
| Audience interest | 25% | What decision, mistake or curiosity matters to this viewer? |
| Opening intrigue | 20% | Can a stranger name the subject and unresolved question without a caption? |
| Payoff | 20% | What specific discovery changes the likely guess and answers the question? |
| Visual strength | 15% | Which authentic detail could a viewer see at phone size? For text, use a concrete scene or object. |
| Retellability | 10% | What would someone tell a friend in one sentence? |
| Verifiability | 10% | Can an editor trace the decisive claim to a precise passage or object? |

Rate each test from 0 to 10 with a short reason. Use 0 for absent, 5 for plausible but generic, 8 for specific and convincing, 10 for exceptional. Multiply each rating by its percentage and sum. These are editorial judgments, never measured retention.

**Check evidence first.** Record the source, page or item, what it proves and its limits. If the central claim is unsupported or disputed beyond what the angle admits, mark **Verify** regardless of score. Research or narrow the claim, then reassess. Media permissions still need a separate check.

**Decide before writing.** Default to **Draft** at 8/10 or above with a clear question, a supported answer and a reason to stay. Aim for 9. Otherwise **Rework** the weakest point and rescore, or **Replace** if no defensible angle remains. Rank eligible ideas by score and explain any different publication order. Continue to the story workflow only for owner-selected ideas when the request includes drafting. This is a writer’s check, separate from render evaluation.

### Private idea card

- Topic, viewer and stakes —
- Question, likely guess and supported answer —
- Source locator, limits and visible detail —
- Six ratings in table order with reasons and weighted total —
- Likely exit point, improvement and retellable takeaway —
- Decision and reason —

Example for a fictional museum story — a collector expects a clock to be broken. A dated repair entry shows why its hands were deliberately stopped. Show the entry before the technical explanation loses the viewer. Ratings of 9, 9, 8, 8, 9 and 10 give 8.75/10. Without the entry or equivalent evidence the decision is Verify.

## Write the story first

For every editorial post, article or video, read the sources and write one continuous draft in the audience's language. Resolve the story before splitting the draft into captions or choosing a voice. The video runner assembles approved wording. The writer supplies the narrative.

1. **Opening.** Name the subject and problem in the first line or frame. Give the reader a specific reason to continue. Test each opening on someone who has seen neither the title nor the account.
2. **Setup.** In one or two sentences establish who is involved, where and when it matters, and what is at stake. Anchor the story in one person, object or decision.
3. **Complication.** Show why the next action followed. Cut facts that only decorate the timeline. If scenes can change places without affecting the story, check the causal link.
4. **Turning point.** Identify the exact discovery, decision or observation that changes the audience's understanding. Point to the line or detail in the source. Never invent drama. In an explainer this may simply be the detail that explains a puzzle.
5. **Resolution.** Answer the opening question and show the consequence. Where the evidence stops, distinguish what is known from what remains uncertain. An invitation to comment can follow an answer.

Read the whole draft aloud. Write down the opening question, the decisive detail with its locator and the final answer. Compare them. For a Reel, check the first three seconds muted and again with audio alone. For a post, check just the headline and lead. Revise if a first-time viewer needs the caption to understand the subject or if the ending changes the question.

Map the draft to the archive only after this check. Both hooks must lead to the same story. Several beats can share one fact. A final fact can supply the answer before a closing question. Recheck the complete narrative after every edit, including automated line substitutions.

## Cold Viewer Test

Run this comprehension check on **each** editorial story. Save a [private test record](templates/cold-viewer.md) per revision. The idea score predicts potential. This check asks whether a person can actually follow the story.

1. **Before recording**, give someone unfamiliar with the topic the continuous script without its working title, post copy, prior episodes, notes or sources. Ask for the subject and question after the opening, then a one-sentence retelling after one read. Keep the expected answer private until the retelling is recorded. If working alone, simulate the check and label the result as self-review.
2. **After export**, use the actual file on a phone-sized screen. Test the first three seconds muted, then play once at normal speed with sound, without pausing or explaining. Collect the retelling before any replay. Check the full muted version separately. Use a fresh reviewer for an independent second pass when available. For text, use the published layout and lead.
3. **Compare** the viewer's account with the source and script. Can they identify the actor or object, the problem and its stakes, the decisive clue, the outcome and why it follows? Could they distinguish a claim from a finding? For a quiz check each round's question, choices, correct answer and explanation. Preserve time to think before revealing the answer.
4. **Repair the first break.** Log the line or timecode and the mistaken inference. Explain a necessary term in plain language, connect a number to its unit or baseline, identify the speaker, or supply a missing cause. Cut a distraction before adding more copy. If the only explanation is tiny print, move it into the spoken story and captions. Resolve the opening question before any invitation to respond or follow.
5. **Retest the revised story** from the beginning. Record the exact export, coverage and remaining uncertainty. Missing context, a misleading inference, or an answer to a different question blocks editorial acceptance regardless of the average score. Target at least 9/10 for comprehension or the higher project floor. A clear retelling with only minor friction can earn nine. A missing causal link requires a rewrite. Automated checks and self-review cannot establish real audience understanding or retention. Keep technical readiness and publication permission separate.

### Compare the promise with the evidence

Write down the opening question and the narrowest answer the source supports. Time the first action that changes the situation and the moment the viewer can answer. If the action works before the background, try that order. Keep a witness’s account, a measurement, a decision and any uncertainty distinct. Explain why the outcome follows before the final question. A strong opening that implies a more conclusive ending than the record supports needs revision.

Listen once without looking at the picture. Note any missing name, event, unit, comparison or consequence. A visual search may require the picture, but the task and the spoken answer should make sense by ear. Repeat with sound muted and no surrounding copy. If the result depends on following a finger-sized document and a dense caption at the same time, separate the two, enlarge the evidence and hold it. Flag captions over 16 characters per second for inspection when competing with evidence. Count displayed characters including spaces over cue duration. This diagnostic does not change the product ceiling or predict viewer performance.

Record the first failure and the smallest effective correction. Recheck both sides of every splice for syllables, pauses, highlights and captions. Keep narration at recorded speed. Recheck the full opening and resolution after changing their order. A missing cause, a prematurely exposed answer or a conflicting date blocks acceptance even when the export meets every technical limit.

## Prepare a story from primary material

| Step | How to decide | What gets saved |
| --- | --- | --- |
| Select a topic | Narrow an event, place, object or person to one question. Find the original record first. | A stable ID, title, section and searchable tags. |
| Check the facts | Compare dates, names and places. Distinguish a contemporary record from a later account. Leave disputed claims out or qualify them. | Two to five short factual sentences in narrative order. Each carries a locator and short supporting excerpt. |
| Match the pictures | Check what is actually depicted. A recent photo of a place does not establish a past event. Label illustrations. Retain the creator, license and permitted scope. | One cleared image per fact with a visible credit. Reuse a photo only when it fits both statements. |
| Write the opening | Ask a specific question or start with a documented surprise. Avoid a claim the story cannot establish. | Two alternative hooks and optional additional openings. |
| Resolve the question | Context → event → consequence. Keep chronology and uncertainty intact. | The ordered statements and optional verified alternative wording. |
| Close the story | Deliver the consequence. Invite discussion only once the answer is clear. | One or more endings. A sales URL is never injected. |

A human or authorized editor verifies the index. A flag records that decision. The agent checks structure and consistency, not legal rights or historical truth. Keep restricted records out of the export. If a credit must appear in a specific form or place, check the actual video and caption.

### Archive contract

Start with [the blank template](templates/archive.json) and compare it with [the example](examples/editorial/archive.json). The JSON file contains `version: 1` and an `entries` array. Each entry is one coherent story, not an entire database dump.

- `product` must equal the profile name. Mark `approved` true only for vetted entries. Use unique IDs. Include topic aliases in any language, including Russian, in `tags`. Spoken lines currently use English.
- `title` and `section` appear on screen. Provide at least two distinct `hooks` and at least one `closing` line for production. Older entries without these arrays can still be previewed with placeholders. Replace them before rendering. Keep each spoken line within two lines of 32 characters and 60 characters total.
- Each fact requires `heading`, `text`, `source` (document and page, record ID or URL), `excerpt` and a visual. Optional `alternatives` must have the same factual content. Excerpts are for internal review, not the voice track.
- Supply `photo` relative to `media/`, `kind` as `photo`, `document` or `illustration`, `credit` of up to 45 characters, `rights` and `cleared: true`. Use JPEG, PNG or WebP up to 32 MB and 40 megapixels. The runner reads only the selected local photos and does not fetch remote files.
- For SQLite, export a standalone database containing `CREATE TABLE smm_archive (record_json TEXT NOT NULL)`. Each row holds one JSON **entry** with the same fields. The agent opens it read-only with a fixed query and stores only the selected story and media in the job. For PostgreSQL or Supabase, export authorized rows on the source computer first. No migration to your live database is needed.

## Select a topic and preview

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" run --mode editorial --topic "harbour clock" --channel reels --plan-only
```

Replace the example topic with your own tags or ID. Matching ignores case and punctuation. Every query word must occur in the title, ID or tags. Exact ID, title and tag matches take priority. An unresolved tie, missing source or uncleared image stops the run. Broaden the local tags if a synonym is missing. There is no silent switch to an advertisement.

Read both complete drafts under `scripts` in the preview output, including for resumed jobs. Open `production/index.html` for the readable brief. Existing jobs keep their original HTML and any saved evaluation. A preview does not rescore a previous render. Check `evidence.json` and `production/briefs.json` in the printed job. Verify the question, factual order, photo captions and rights. Changes to selected facts, images, the channel or the topic produce a new job. Refresh the index before reusing a story. Withdrawing an approval from the index does not recall earlier calendar items.

## Render and review

Install the [engine and local evaluator](production/engine/README.md) and [calendar dependencies](README.md#review-and-publish) on the rendering computer. The current compositor uses macOS fonts and automated speech is English. A different operating system can prepare a plan. Render with the same topic and channel.

```sh
node "$agent" run --mode editorial --topic "harbour clock" --channel reels --max-attempts 3 --voice-provider local
node "$agent" calendar
```

Each cut has an opening, two to five credited plates and a closing. The evaluator checks the opening, stakes, causal progression, turning point and resolution alongside evidence, trust, readable captions and pacing. It samples speech, OCR and excerpts. It cannot authenticate a photograph or verify its license.

Revisions can only select unused approved lines for the weak part of the story. If none remain, the series stops privately. The original counts toward the limit. A score of at least 8/10 and zero blockers unlocks review. Check the actual images, quoted passage, pronunciation, claims, rights and credit requirements before approving. No automatic posting occurs.

For editorial performance compare completion, saves, shares and substantive comments over the same time window. These metrics are a measurement plan, not live data or automatic optimization. For sales use the [conversion workflow](README.md#run-a-video-from-a-description).

## Archive Reel timing

Copy [the example profile](templates/archive-reel.json) to the private project. Set its language, viewer, delivery, type sizes, reading rate, evidence holds, thinking time, colors and closing card. Use the recorded performance as the clock. Add space at natural breaks, keep each thought connected and never change speech speed to fit. Extend a hold when a record needs inspection. If the result exceeds the project limit, cut words or split the story. Resolve the question before a separate end card. Use silence unless the profile supplies an [approved closing recording](REELS.md#optional-end-card-recording). Check platform overlays and required disclosures before release.

For a custom cut use the [companion](REELS.md). First inspect the story, original records, rights and fairness. Then review the encoded file silently and at normal volume through its last syllable. Log timecodes, issue, remedy, revision and result. Repeat the affected checks after editing. Record technical status, editorial judgment and permission to publish separately.
