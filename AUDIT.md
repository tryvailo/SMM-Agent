# SMM Agent workflow audit · 1.0

[Methodology](METHODOLOGY.md) · [Getting started](README.md) · [Reviewed baseline](https://github.com/tryvailo/SMM-Agent/tree/8e6019dd3097d48c00bb61e355223ed6a30a70a8)

**Finding.** The repo already had enough ways to produce a first cut. The biggest risks were selecting the wrong workflow, accepting an ad with a weak closing action, and treating local scores as market evidence. Version 1.0 consolidates decisions and keeps the existing production paths.

## What changed

| Finding at the baseline | Change in 1.0 | Where to verify |
| --- | --- | --- |
| Setup, campaign planning, production and experiments read like one long checklist. | One [methodology](METHODOLOGY.md) defines the decisions. The [README](README.md) is the starting point and [agent instructions](AGENTS.md) route the work. | [Campaign fields](CAMPAIGNS.md) |
| One campaign-wide list repeated the same steps in each slot. An ordinary demo could inherit a comparison or a trend check in the overview. | The router stores common steps once, additional checks by slot, optional tools and post-publication work separately. Plan, handoff and HTML share the route. | [Router](campaign/router.py), [preview](campaign/report.py), [route tests](tests/test_campaign.py) |
| Editor briefs and interactive work appeared to follow the standard production and review path. | Routes now identify the actual review destination. Editor briefs and unsupported narration languages end at planning. Interactive work uses manual checks. | [CLI](campaign/__main__.py), [direction tests](tests/test_campaign.py) |
| A campaign ad could pass on its average while the same ad failed a later CTA or visual check. | First cuts, CTA revisions and comparison ranking use one ad eligibility rule. A passing average with click motivation 7/10 remains held. | [Render](campaign/render.py), [eligibility](campaign/cta.py), [regression](tests/test_ad_scripts.py) |
| Four paths repeated integrity checks on cached scores and media. | One verifier checks the five files, rubric, report version, mode, score and timeline digest. Comparisons also check current product data, model and the factors that must remain fixed. | [CTA](campaign/cta.py), [concepts](campaign/concepts.py), [experiments](campaign/experiment.py), [evidence tests](tests/test_campaign_cta.py) |
| A configured speech key could make paid narration the first interactive option or interrupt a background run. A portrait recipe could initiate downloads. | Local speech is the default. External speech needs an explicit provider. Ordinary renders reuse a matching cached portrait or stop before download. | [Narration](production/engine/narration.py), [portrait cache](production/engine/performance.py), [cache tests](production/test_performance.py) |

The [original process map](diagrams/index.html), [standalone reference](diagrams/capabilities.html) and earlier static exports remain available as historical material. The versioned route is the current campaign checklist.

## What is actually connected

| Area | Implemented locally | Remaining boundary |
| --- | --- | --- |
| Product context | [Workspace](smm.mjs) and [brief validation](campaign/brief.py) separate product defaults from campaign choices. | The owner supplies direction and access to approved inputs. A valid profile cannot prove a claim. |
| Research | [Keyword and hook matching](trends/README.md), [visual measurements](VISUALS.md), [creator comparisons](campaign/advertising.py) and [momentum](trends/momentum.py) use available files. | An offline snapshot cannot discover a new post on the internet. Check dates, matching conditions and missing observations. Competitor conversions remain unknown. |
| Ideas and scripts | [Scoring](campaign/idea_score.py) combines six editorial ratings with local evidence. [Script packages](campaign/scripts.py) bind selected ideas, copy and assets. | An editor checks claims, rights and relevance. The owner selects ideas. Unassessed work has no score. |
| Production | [Campaign render](campaign/render.py) uses a selected package. The [standalone runner](production/pipeline.py) builds its own job. The [companion](REELS.md) has separate timing and approval checks. | Running the standalone command after a campaign handoff can generate a different story. No automatic cross-import. |
| Review | [Local evaluator](production/audience.py) checks the finished export. The [calendar](calendar/calendar.mjs) revalidates standalone, weekly and [explicitly selected campaign cuts](AD_SCRIPTS.md#send-one-cut-to-calendar-review). | Unselected takes, experiments and companion exports stay private. An owner still checks the actual cut. |
| Measurement | [Local operations](ops/README.md) can issue codes for calendar-eligible cuts, reconcile confirmed placements and trusted orders, and adjust eligible future weekly slots. | The [placement registry](ops/orders.py) keeps campaign codes separate from weekly stories. Product-side tracking, attribution completeness and actual lift require real data. |

## Keep these distinctions

- **Local research and collecting fresh posts** have different access requirements. A missing snapshot means unknown coverage. Optional online adapters and scheduled jobs are outside the default route.
- **An idea score, an export audit and observed customer behavior** answer different questions. A good draft can fail execution. A technically strong video can fail to convert.
- **A mandatory decision and an automated check** have different owners. The CLI enforces input, selection and file consistency where supported. A person still verifies source truth, rights, on-phone readability and distribution permission.
- **An eligible cut and an approved post** are separate states. No plan, score or local scheduling action authorizes a network submission.

## Initial validation at methodology 1.0

All four [repository test suites](README.md#run-the-tests) ran with external outbound IP connections blocked and loopback allowed. The test environment used macOS, Node.js 26.4.0 and Python 3.9.6.

| Suite | Passed | Includes |
| --- | ---: | --- |
| Python workflow tests | 179 | All 8 directions, 23 distinct formats and all 29 allowed direction/format pairs, research, revisions, invalid sources and held cuts |
| Python production tests | 23 | Media checks, scoring, timing and portrait cache behavior |
| Node workspace tests | 15 | Product isolation, campaign commands, local defaults and unsupported flags |
| Node calendar tests | 21 | Admission, stale files, revisions and mocked delivery behavior |

Two temporary product directories used the same product slug and campaign ID. A three-slot advertising plan required comparison evidence and a rising trend only for the respective slots. An archive-only profile with a fictional index yielded an editorial plan and two script previews. Replanning returned the same revisions for unchanged inputs. The HTML pages fit 375 px and 1,200 px viewports in offline Chromium. Neither scenario rendered a new video, posted content or created measurements.

Tests use fixtures and doubles for parts of media generation, model inference and delivery. They do not establish real audience response, the quality of a new production render or live account behavior. No customer data, external analytics or live credentials were needed.

## Campaign review and attribution follow-up

Use [campaign review](campaign/review.py) to register one qualifying cut for one platform. The [calendar](calendar/campaigns.mjs) reads the same primary placement as local attribution. [Regression tests](tests/test_ad_scripts.py) exercise selection, preserved approval, wrong-channel rejection, stale files, publication confirmation and refunds using synthetic data.

All 243 tests passed with external connections blocked and loopback available. This included 184 workflow, 23 production, 15 workspace and 21 calendar tests. A separate offline check used two local video copies with synthetic passing scores and simulated first-party events. It exercised the two platform cards at 375, 390 and 1,280 pixels, placement links, revision comments, duplicate imports, the 30-day boundary and partial and full refunds. No live placement or customer outcome was measured.

Follow an approved placement through an actual measurement window before changing creative priorities. Record the exact cut, channel, denominator and first-party outcome. Leave unavailable outcomes unknown.
