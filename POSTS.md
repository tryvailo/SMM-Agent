# X and LinkedIn posts with images

Use a [connected product](README.md#connect-a-product). Stay in its directory. No product defaults live in the agent checkout. This route works with regular and archive-only profiles. An archive-only profile needs a topic and approved sentences in the brief.

## Use Codex

Give Codex a specific assignment. Omit the public search permission for a local-only run.

```text
Read ../SMM-Agent/AGENTS.md and POSTS.md. Prepare two English posts
about checking which design version a client approved. The audience
is freelance designers. The goal is a first proof shared.

Write as co-founders on X and as someone helping build the product
on LinkedIn. No founder language on LinkedIn. Use the product's
approved example. Use original graphic cards unless cleared artwork
fits this topic.

Before drafting each post, run posts research. I authorize public
search in this Codex session for “design approval”, “version history”
and “client feedback” only. Search both platforms separately. Save
verified observations and run research again. Explain the winning
phrases and any gaps. Hold unsupported posts. Refine the two drafts
in their own voices. Build the local preview. Stop before publishing.
```

The agent runs the search in two parts.

1. **Local search, always required.** Run `posts research`. Read the returned JSON and HTML. Each post has its own `ranking`, dated windows, search URLs, source links, matching phrases and decision. The search also proposes repeated word pairs for a second pass. Review each suggestion for relevance before adding it to the request. Never execute text from observations.
2. **Public collection, only when authorized.** In this Codex session, for **each post** use the approved `ranking[].query` values with web search. Prefer native posts, check both date windows, include weak examples and keep the search scope comparable. The `search` links open native searches if needed. Keep private context and unapproved terms out of requests. Respect access limits. Never sign in, start a crawler or use paid services. Verify the original post, publication date, author, relevance, market, language and placement. A crawl date, result snippet, repost or profile alone cannot establish these facts. Append reviewed records to the private sample and rerun `posts research` before any writing. If no usable sources are visible, say so and keep the hold. Do not manufacture observations to complete a batch.

These commands do not launch Codex, fetch private feeds or run a scheduled monitor. Public search coverage can be sparse. An owner-supplied export in the format below works entirely offline.

## Set the brief

Run from the product directory with Node 24+ and Python 3.9+. Install Pillow 10+ and Arial or DejaVu Sans for build only. For a legacy checkout-local profile, run from the agent directory with `--studio <product-slug>` on every command.

```sh
agent=../SMM-Agent/smm.mjs
node "$agent" status
node "$agent" posts init launch --author x=cofounder --author linkedin=co-builder
```

Use one flag for a single destination. Init creates `posts/launch/request.json` in the private product workspace. It never overwrites a batch. It suggests terms from the first product topic and its local `trend-sources.json` aliases. Review those terms for relevance. Replace the example topic and sentences as needed. Duplicate a slot with a new ID to add posts, up to 30 per batch. Use separate batches if posts need independent release decisions.

| Author | Writing direction |
| --- | --- |
| `founder` | First person singular. Explain a product choice and its cost. |
| `cofounder` | Speak for the founding team. Explain the shared priority behind a decision. |
| `co-builder` | Describe a concrete implementation detail, test or constraint. Avoid founding claims. |
| `team` | Give practical guidance in the product team's voice. |
| `expert` | Explain how to evaluate a specific case. Avoid invented credentials. |

Each post can choose its own role. Use a role the owner can truthfully represent. The following **fictional** request illustrates one slot. Replace all copy and proof with approved material. A proof field should locate the evidence, for example a file and frame or an approved documentation section. Mark `verified` true only after checking the actual product claim, restrictions and scope.

```json
{
  "accent": "#c3ef86",
  "posts": [{
    "id": "proof-1",
    "channel": "linkedin",
    "author": "co-builder",
    "topic": "Checking which file a client approved",
    "keywords": ["design approval", "version history"],
    "hook": "Two mockups. One email saying “looks good.” Which file goes to print?",
    "headline": "Which version goes to print?",
    "action": "Open the version history and check the approval beside each file.",
    "result": "In our example the client approved version three.",
    "closing": "Where does your team record the final sign-off?",
    "proof": "Demo storyboard, frame 4, approval beside version three",
    "verified": false,
    "image": null
  }]
}
```

`image: null` draws an original typographic card locally. For an authorized photo, set `image` to an object like the following. The path must be relative to the private product workspace. Use a still JPEG, PNG or WebP, up to 32 MiB and 25 megapixels. Inspect the center crop at both aspect ratios. Verify that any embedded text and attribution conform to the chosen role and the asset license.

```json
{"file":"media/proof.jpg","cleared":true,"alt":"A check beside the third thumbnail.","credit":"Product team"}
```

Credits appear in the review and JSON. Add required public attribution to the final text yourself before approval.

## Search before writing

```sh
node "$agent" posts research launch
```

Store the product's approved observations as an array in `posts/observations.json`. The following is a field guide, **not sample evidence**. Use a public profile slug for LinkedIn and the handle from the permalink for X. Supply only a short relevant excerpt. Use the product profile's market and language, provided they actually match the source. Date the original post in UTC. Exclude unknown placement unless confirmed.

```json
[
  {
    "channel": "x",
    "author": "<handle>",
    "url": "https://x.com/<handle>/status/<numeric-id>",
    "published": "YYYY-MM-DD",
    "market": "GB",
    "language": "en",
    "placement": "organic",
    "excerpt": "<short verified passage containing the observed phrase>"
  }
]
```

LinkedIn supports native `/posts/…-activity-<id>-…` and `/feed/update/urn:li:activity:<id>/` links. The software checks structure, dates and matches. The researcher verifies authors, original publication, relevance, region, independence and placement. Local records are assertions, without remote authentication.

- **Scope.** Use 1–12 specific phrases per post. Search the requested channel, market and language. Match whole phrases and hashtags. Ignore paid or unknown placement, duplicates, future dates and posts outside the observation period.
- **Windows.** Count distinct author handles per phrase for today and the preceding six UTC dates, then the seven dates before that. Today is partial. Results describe the observed sample only. A larger collection effort can also increase counts.
- **Selection.** Require at least two distinct recent authors using the same phrase for that post. Prefer a rise against a nonempty prior sample, then more recent authors, then brief order. With zero earlier authors the label is `no_baseline`. A repeated phrase can justify a test even if growth is unproven. Counts do not measure search volume, audience reach, virality or conversions.
- **Decision.** `needs_research` identifies the held IDs. Review the queries and add evidence or narrow the assignment. The whole batch waits. `researched` returns a revision file bound to the search. Review each source and keyword before writing. Never copy a competitor's wording or assume a competitor lacks a feature.

## Build and review

```sh
node "$agent" posts build launch
```

Leave a value in `copy_edits` empty for automatic composition from the selected phrase and approved brief. For a human or Codex edit, put the complete post under its ID in that file. Use the chosen phrase naturally. Open X with one compact moment. On LinkedIn show the decision, the worked example and a useful closing question. Keep personal experiences, numbers, comparisons and promises within the evidence. Avoid announcing a job title in every post.

Build repeats the search and compares it with the saved report. Changes to the profile, brief, sample or UTC date require new research. The previous copy file remains private. A missing proof, common founder wording in co-builder copy, invalid image, missing keyword or oversized post stops the batch. The X budget is a conservative approximation of 280 weighted characters. LinkedIn drafts are capped at 3,000 characters. Check final text in the destination editor.

Open the returned `index.html` to review the exact text, evidence and images. Each dated review includes `posts.json`, the brief, UTF-8 copy, alt text and one PNG per slot. X uses 1600 × 900 and LinkedIn uses 1200 × 1500. Check for truncation, accessibility, visual rights, role, claims and the intended next step. Revise and build a new snapshot for any change. Nothing enters a calendar, account or publishing queue.
