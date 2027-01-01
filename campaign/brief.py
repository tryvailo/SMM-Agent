"""Normalize explicit campaign decisions separately from the reusable product profile."""
from datetime import date, datetime, timezone
from pathlib import Path

# Each direction exposes only explicitly supported treatments. No implicit fallback.
ADS = ('problem_solution', 'product_demo', 'before_after', 'ugc', 'workplace_story',
       'comparison', 'alternative', 'trend_adaptation', 'feature_demo')
DIRECTIONS = {
    'advertising': ADS,
    'comparison': ('comparison', 'alternative', 'before_after'),
    'educational': ('tutorial', 'explainer', 'mistakes'),
    'storytelling': ('workplace_story', 'case_study', 'customer_story'),
    'editorial': ('archive_story', 'historical', 'documentary'),
    'interactive': ('quiz', 'challenge', 'decade', 'price'),
    'trend_adaptation': ('trend_adaptation',),
    'product_updates': ('feature_demo', 'release', 'announcement'),
}
GOALS = ('product_sales', 'installs', 'leads', 'awareness', 'engagement', 'activation')
PROMOTIONAL = ('advertising', 'comparison', 'trend_adaptation', 'product_updates')
FORMATS = set().union(*DIRECTIONS.values())
QUESTIONS = {
    'goal': 'What business or audience outcome should the campaign achieve?',
    'content_type': 'What kind of videos should we make?',
    'formats': 'Which formats may we use, in priority order?',
    'platforms': 'Where should the videos appear?',
    'primary_kpi': 'Which single metric should decide success?',
    'videos': 'How many distinct videos do you want across all channels?',
    'topics': 'Which topics or source records should the videos cover?',
    'competitors': 'Which products should be compared?',
    'cta': 'What action should the viewer take?',
}


def template(profile):
    from trends.collect import read
    data = read(Path(__file__).resolve().parents[1]/'templates'/'campaign.json')
    data.update(product=profile['name'], audience=profile['audience'],
                language=profile['language'], market=profile['market'])
    return data


def clean(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 2000:
        raise ValueError(f'Expected a short nonempty string for {field}')
    return value.strip()


def items(values, field):
    if not isinstance(values, list):
        raise ValueError(f'Expected an array for {field}')
    result = [clean(v, field) for v in values]
    if len({v.casefold() for v in result}) != len(result):
        raise ValueError(f'Duplicate {field}')
    return result


def normalize(profile, request):
    """Return a complete brief or questions. Invalid or conflicting instructions fail closed."""
    data = template(profile)
    if not isinstance(request, dict) or request.keys() - data.keys() - {'assignments'}:
        raise ValueError('Unknown campaign fields. Check templates/campaign.json')
    data.update(request)
    if data['product'] != profile['name']:
        raise ValueError('Campaign belongs to a different product')
    for key in ('audience', 'market', 'language'):
        data[key] = clean(data[key], key)
    for key in ('goal', 'content_type', 'primary_kpi', 'cta', 'constraints'):
        if data[key] != '':
            data[key] = clean(data[key], key)
    for key in ('formats', 'excluded_formats', 'topics', 'platforms', 'competitors'):
        data[key] = items(data[key], key)
    kind = data['content_type']
    goal = data['goal']
    if goal and goal not in GOALS:
        raise ValueError('Unknown goal. Choose from ' + ', '.join(GOALS))
    if kind and kind not in DIRECTIONS:
        raise ValueError('Unknown content_type. Choose from ' + ', '.join(DIRECTIONS))
    if not set(data['formats'] + data['excluded_formats']) <= FORMATS:
        raise ValueError('Unknown format. Check the campaign guide')
    if set(data['formats']) & set(data['excluded_formats']):
        raise ValueError('A format cannot be both requested and excluded')
    if kind and not set(data['formats']) <= set(DIRECTIONS[kind]):
        raise ValueError('Incompatible format. Allowed for this direction: ' + ', '.join(DIRECTIONS[kind]))
    if data['videos'] is not None and (type(data['videos']) != int or not 1 <= data['videos'] <= 100):
        raise ValueError('Use 1 to 100 videos per campaign')
    aliases = {'tiktok': 'tiktok', 'instagram': 'reels', 'reels': 'reels'}
    if any(p not in aliases for p in data['platforms']):
        raise ValueError('Use tiktok or instagram (reels)')
    data['platforms'] = items([aliases[p] for p in data['platforms']], 'platforms')
    required = ['goal', 'content_type', 'formats', 'platforms', 'primary_kpi', 'videos']
    if kind in PROMOTIONAL:
        if profile.get('editorialOnly'):
            raise ValueError('Complete the product profile before planning promotions')
        if not data['topics'] and 'topics' not in request:
            data['topics'] = [x['keyword'] for x in profile['topics']]
        if 'cta' not in request:
            data['cta'] = profile.get('cta', '')
        required.append('cta')
    if kind or data['formats']:
        required.append('topics')
    if kind in ('editorial', 'interactive') and data['cta']:
        raise ValueError('Use the editorial closing, not a promotional CTA')
    if {'comparison', 'alternative'} & set(data['formats']):
        required.append('competitors')
    questions = {k: QUESTIONS[k] for k in required if not data[k]}
    if questions:
        return None, questions
    data['product_restrictions'] = profile.get('restrictions', '')
    data['assignments'] = assignments(data)
    return data, {}


def complaint(value):
    fields = ('source', 'date', 'problem', 'consequence', 'scope')
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError('Supply the complaint source, date, problem, consequence and scope')
    record = {key: clean(value[key], key) for key in fields}
    reported = date.fromisoformat(record['date'])
    if reported.isoformat() != record['date'] or reported > datetime.now(timezone.utc).date():
        raise ValueError('Use an existing complaint date in YYYY-MM-DD')
    return record


def assignments(data):
    """A slot is a production request, never an approved script or calendar entry."""
    slots = data.get('assignments')
    if slots is None and 'assignments' not in data:
        slots = [dict(format=data['formats'][i % len(data['formats'])],
                      topic=data['topics'][i % len(data['topics'])])
                 for i in range(data['videos'])]
    if not isinstance(slots, list) or len(slots) != data['videos']:
        raise ValueError('Provide one assignment per video')
    result = []
    comparison_index = 0
    allowed = {'topic', 'format', 'competitor', 'angle', 'proof', 'comparison_max_age_days'}
    if data['content_type'] in PROMOTIONAL:
        allowed.add('complaint')
    for row in slots:
        if not isinstance(row, dict) or row.keys() - allowed:
            raise ValueError('Invalid assignment fields')
        if row.get('format') not in data['formats'] or row.get('topic') not in data['topics']:
            raise ValueError('Assignment is outside the allowed formats or topics')
        slot = dict(row)
        if 'complaint' in row:
            slot['complaint'] = complaint(row['complaint'])
        if 'comparison_max_age_days' in row:
            days = row['comparison_max_age_days']
            if row['format'] not in ('comparison','alternative') or type(days) is not int or days <= 0:
                raise ValueError('Specify a positive age in days for named comparisons only')
        for field in ('angle', 'proof'):
            if field in row:
                slot[field] = clean(row[field], field)
        if row['format'] in ('comparison', 'alternative'):
            names = data['competitors']
            slot.setdefault('competitor', names[comparison_index % len(names)])
            if slot['competitor'] not in names:
                raise ValueError('Choose a competitor from this campaign')
            comparison_index += 1
        elif 'competitor' in row:
            raise ValueError('Competitor requires a comparison or alternative')
        result.append(slot)
    return result
