"""Select work and evidence per assignment. Never invoke a writer or renderer."""
from datetime import datetime, timezone

from trends.momentum import analyze
from .brief import PROMOTIONAL

METHOD_VERSION = '1.3'

MEASUREMENT = {
    'product_sales': 'Carry a placement code through checkout. Match confirmed payments and refunds.',
    'installs': 'Match the campaign link to a completed installation or first launch.',
    'leads': 'Track qualified enquiries by placement and deduplicate repeat contacts.',
    'awareness': 'Compare reach and completed views over equal exposure windows.',
    'engagement': 'Compare saves, shares and meaningful comments over equal windows.',
    'activation': 'Measure the requested product action after the video.',
}

COMPARISON_CHECK = 'Check dated official guidance and the trade-off. Test both products on the same task and keep separate evidence.'
METHODS = {
    'problem_solution': 'Show the mistake, one action and the corrected outcome.',
    'product_demo': 'Record one real task and its visible result.',
    'before_after': 'Keep the input, framing and measurement conditions identical.',
    'ugc': 'Verify permission and first-hand experience. Label any staged demo.',
    'workplace_story': 'Show a work conflict, the decisive detail and its consequence.',
    'feature_demo': 'Verify availability and show how to use the feature.',
    'comparison': 'Test both products on the same task, versions and conditions.',
    'alternative': 'Verify the specific trade-off and who benefits from switching.',
    'trend_adaptation': 'Verify recurring openings. Adapt the device using original product footage.',
    'tutorial': 'Test each step and show the final state.',
    'explainer': 'Answer one audience question with a sourced example.',
    'mistakes': 'Demonstrate a common mistake and its correction.',
    'case_study': 'Check consent, starting point, timeline and documented outcome.',
    'customer_story': 'Check consent and the exact quote before attributing an outcome.',
    'release': 'Verify the release date, supported versions and availability.',
    'announcement': 'Verify the announcement and eligibility against the release notes.',
    'archive_story': 'Verify the narrative against approved records and credited images.',
    'historical': 'Check chronology, source provenance and reproduction rights.',
    'documentary': 'Identify a decisive source and show a readable excerpt.',
    'quiz': 'Check three rounds with one unambiguous answer each.',
    'challenge': 'Check that every clue is visible before the timer and hides the answer.',
    'decade': 'Verify the dated event in each round.',
    'price': 'Use completed sales with matching units, currency and price basis.',
}


def research(folder, channel, now):
    result = analyze(folder, channel, now, include_creatives=True)
    # Report only channel-level context. Require direct, visual support for a topic.
    signals = []
    for group in result['formats']:
        if group['status'] != 'rising' or group['evidence'] != 'visual':
            continue
        for ref in group['references']:
            if ref['creator'] in group['supporters'] and (ref['growth'] or {}).get('accelerating'):
                signals.append(dict(creator=ref['creator'], url=ref['url'], format=group['format'],
                                    placement=group['placement'], topics=ref['topics']))
    return dict(creatives=result['creatives'], posts=result['posts'], recent_linked=result['recent_linked'],
                needs_review=len(result['needs_review']), signals=signals)


def references(signals, topic):
    by_format = {}
    for ref in signals:
        if topic in ref['topics']:
            key = ref['format'], ref['placement']
            by_format.setdefault(key, {})[ref['creator']] = ref['url']
    return [dict(format=key[0], placement=key[1], sources=list(authors.values()))
            for key, authors in by_format.items() if len(authors) >= 2]


def route(folder, profile, brief, now=None):
    now = now or datetime.now(timezone.utc)
    kind = brief['content_type']
    channels = brief['platforms']
    promotional = kind in PROMOTIONAL
    archive = kind == 'editorial'
    quiz = kind == 'interactive'
    media = {t['keyword']: t['proof'] for t in profile.get('topics', [])} if promotional else {}
    context = {}
    optional = []
    if promotional:
        engine = 'sales'
        stages = ['product_proof', 'sources_and_rights', 'hook_review', 'jobs_to_be_done', 'advertising_idea_review']
        optional = ['competitor_discovery', 'keyword_research', 'trend_review', 'visual_patterns']
        checks = ['Check the opening, visible benefit, product claims and reason to act.']
        if brief['market'] != profile['market']:
            checks.append('Market differs from the profile. Product-library signals are excluded.')
        else:
            context = {c: research(folder, c, now) for c in channels}
    elif archive:
        engine = 'editorial'
        stages = ['archive_selection', 'sources_and_rights', 'idea_review']
        checks = ['Verify record approval, source excerpts, credits and the resolution.']
    elif quiz:
        engine = 'reels.py'
        stages = ['sources_and_rights', 'idea_review']
        checks = ['Check fairness, timer, spoilers and proof. Private review outside the calendar.']
    else:
        engine = 'editor_brief'
        stages = ['audience_question', 'sources_and_rights', 'story_structure']
        checks = ['Verify examples and permissions.']
    if brief['language'] != 'en':
        checks.append('Plan only. The built-in narration adapters currently require English.')
    archive_missing = False
    if archive:
        files = [folder/name for name in ('archive.json', 'archive.sqlite')]
        if any(p.is_symlink() for p in files) or sum(p.is_file() for p in files) != 1:
            archive_missing = True

    # One common route plus evidence checks scoped to the selected format.
    stages = ['campaign_brief', 'hypothesis'] + stages + ['owner_plan_review']
    if engine != 'editor_brief' and brief['language'] == 'en':
        if archive:
            stages.append('story_structure')
            optional.append('bounded_revisions')
        if quiz:
            stages += ['round_design', 'answer_check']
        stages += ['two_openings', 'script_review', 'owner_production_request']
        if not quiz:
            checks.append('Standard cuts need 8/10 overall and zero blockers before owner review.')
        if promotional:
            optional += ['storyboard', 'cta_revision', 'visual_comparison', 'creative_experiment']
            checks.append('Campaign ads also need 8/10 for click motivation, including the first cut.')
        if quiz:
            stages += ['phone_preview', 'local_production', 'manual_quality_review']
        else:
            stages += ['local_production', 'quality_review', 'phone_preview']
        stages.append('owner_cut_review')
        review_scope = {'sales':'private_campaign', 'editorial':'local_calendar', 'reels.py':'private_companion'}[engine]
    else:
        review_scope = 'brief_only'
        checks.append('Stop after plan review. Select a compatible production workflow separately.')
    # The goal selects the measurement, independently of the production tool.
    conversion = brief['goal'] in ('product_sales', 'installs', 'leads', 'activation')
    after = ['attribution' if conversion else 'audience_metrics', 'next_decision']
    slots = []
    for i, row in enumerate(brief['assignments'], 1):
        fmt, topic = row['format'], row['topic']
        requirements = []
        steps = []
        if 'complaint' in row:
            steps.append('complaint_review')
        if 'competitor' in row:
            steps.append('comparison_evidence')
            requirements.append(COMPARISON_CHECK)
        if archive_missing:
            requirements.append('Supply exactly one local archive index before story selection.')
        if promotional and topic not in media and not row.get('proof'):
            requirements.append('Prepare a product demonstration for this topic.')
        if fmt == 'trend_adaptation':
            steps.append('validate_trend')
        targets = []
        for channel in channels:
            missing = requirements.copy()
            refs = []
            if fmt == 'trend_adaptation':
                refs = references(context.get(channel, {}).get('signals', []), topic)
                if not refs:
                    missing.append('Missing a rising visual format linked to this topic from two creators.')
            targets.append(dict(channel=channel, state='needs_evidence' if missing else 'review',
                                missing=missing, references=refs))
        slot = dict(row, slot=i, method=METHODS[fmt], stages=steps, targets=targets)
        if topic in media:
            slot.setdefault('proof', media[topic])
        if quiz:
            slot['reel_format'] = 'challenge' if fmt == 'quiz' else fmt
        slots.append(slot)
    plan = dict(as_of=now.date().isoformat(), engine=engine, methodology_version=METHOD_VERSION,
                stages=stages, optional_stages=optional, after_publication=after, review_scope=review_scope,
                status='awaiting_plan_review', offline=True, production_allowed=False,
                checks=checks, slots=slots, measurement=MEASUREMENT[brief['goal']],
                research={c:{k:v for k,v in value.items() if k not in ('signals', 'creatives')} for c,value in context.items()})
    if promotional:
        from .advertising import analyze_ads
        plan['advertising'] = analyze_ads(folder, brief, plan, context, now)
    return plan
