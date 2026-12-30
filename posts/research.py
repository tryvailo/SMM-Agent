"""Search dated native posts. A repeated phrase is a lead, never a reach estimate."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import re
from urllib.parse import urlencode, urlsplit

from trends.discovery import matches, normalize


CHANNELS = ('x', 'linkedin')


def field(value, name, limit=500):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit or
            re.search(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', value)):
        raise ValueError(f'Check {name} (one line, 1–{limit} characters)')
    return value.strip()


def identity(row):
    """Keep one permalink per post, even after a handle rename or a tracking link."""
    link = urlsplit(field(row['url'], 'url', 1000))
    if link.scheme != 'https':
        raise ValueError('Expected HTTPS post permalink')
    host = link.netloc.lower()
    author = field(row['author'], 'author', 100).casefold().lstrip('@')
    if not re.fullmatch(r'[\w.-]+', author):
        raise ValueError('Use an author handle or profile slug')
    channel = row['channel']
    if channel == 'x' and host in ('x.com', 'www.x.com', 'twitter.com', 'www.twitter.com'):
        match = re.fullmatch(r'/([a-zA-Z0-9_]{1,15})/status/([0-9]{1,22})/?', link.path)
        if match and match[1].lower() == author:
            return author, 'https://x.com/' + author + '/status/' + match[2], match[2]
    if channel == 'linkedin' and re.fullmatch(r'(?:(?:www|[a-z]{2})\.)?linkedin\.com', host):
        match = re.fullmatch(r'/(?:feed/update/urn:li:activity:|posts/[\w%.-]+[-_]activity-)(\d{1,22})(?:-[\w-]+)?/?', link.path)
        if match:
            return author, 'https://www.linkedin.com/feed/update/urn:li:activity:' + match[1] + '/', match[1]
        # A share/UGC permalink can have a different ID from its feed activity.
        match = re.fullmatch(r'/posts/[\w%.-]+[-_](share|ugcPost)-(\d{1,22})(?:-[\w-]+)?/?', link.path)
        if match:
            return author, 'https://www.linkedin.com' + link.path.rstrip('/') + '/', match[1]+':'+match[2]
    raise ValueError('Check channel, author and native post permalink')


def add_post(pool, seen, texts, row, age):
    author, url, code = identity(row)
    channel = row['channel']
    text = field(row['excerpt'], 'excerpt', 500)
    # Collapse syndicated copies, ignoring trailing links and punctuation.
    signature = normalize(re.sub(r'https?://\S+', '', text))
    if not signature or (channel, code) in seen or (channel, signature) in texts:
        return False
    seen.add((channel, code))
    texts.add((channel, signature))
    pool[channel].append(dict(author=author, url=url, excerpt=text, published=row['published'],
                              window='recent' if age < 7 else 'previous'))
    return True


def collect(rows, product, today):
    if not isinstance(rows, list) or len(rows) > 10000:
        raise ValueError('Expected a list of up to 10,000 observations')
    skipped, seen, texts = Counter(), set(), set()
    pool = defaultdict(list)
    for n, row in enumerate(rows, 1):
        try:
            if row['market'] != product['market'] or row['language'] != product['language']:
                skipped['other_market_or_language'] += 1
                continue
            if row.get('placement') != 'organic':
                skipped['paid_or_unconfirmed'] += 1
                continue
            age = (today - date.fromisoformat(row['published'])).days
            if not 0 <= age < 14:
                skipped['future_or_old'] += 1
                continue
            if not add_post(pool, seen, texts, row, age):
                skipped['duplicate_or_empty'] += 1
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise ValueError(f'Invalid observations.json row {n}: {exc}') from exc
    return pool, dict(skipped)


def keywords(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 12:
        raise ValueError('Each post needs 1–12 topic-specific keywords')
    result = {}
    for value in values:
        word = field(value, 'keyword', 70)
        if not normalize(word) or re.search(r'["<>\\]', word):
            raise ValueError('Use plain keyword phrases')
        result.setdefault(normalize(word), word)
    return list(result.values())


def search_link(channel, term, start, until):
    if channel == 'x':
        return 'https://x.com/search?' + urlencode({
            'q': f'"{term}" since:{start} until:{until} -filter:retweets', 'f': 'live'})
    return 'https://www.linkedin.com/search/results/content/?' + urlencode({
        'keywords': f'"{term}"', 'sortBy': '"date_posted"'})


def related_phrases(sources, terms):
    """Mine leads for a second search. Untrusted text never goes straight into copy."""
    known = {normalize(term) for term in terms}
    ignore = set('the and that with about you for from this have are your our how это как или для что при'.split())
    authors = defaultdict(set)
    for row in sources:
        if row['window'] != 'recent':
            continue
        words = normalize(re.sub(r'https?://\S+', '', row['excerpt'])).split()
        for pair in zip(words, words[1:]):
            if all(len(w) > 2 and w.isalpha() and w not in ignore for w in pair):
                phrase = ' '.join(pair)
                if phrase not in known:
                    authors[phrase].add(row['author'])
    return [dict(phrase=p, authors=len(authors[p])) for p in
            sorted(authors, key=lambda p: (-len(authors[p]), p))[:5] if len(authors[p]) >= 2]


def search(slot, pool, today):
    channel = slot['channel']
    terms = keywords(slot['keywords'])
    start, split, until = (today + timedelta(days=d) for d in (-13, -6, 1))
    sources, authors = [], defaultdict(set)
    for row in pool[channel]:
        found = matches(row['excerpt'], terms)
        if not found:
            continue
        sources.append(dict(row, terms=found))
        for term in found:
            authors[term, row['window']].add(row['author'])
    ranking = []
    for term in terms:
        current = len(authors[term, 'recent'])
        previous = len(authors[term, 'previous'])
        signal = ('insufficient' if current < 2 else 'no_baseline' if not previous else
                  'more_authors' if current > previous else 'level' if current == previous else 'fewer_authors')
        domain = 'site:x.com inurl:status' if channel == 'x' else 'site:linkedin.com/posts/'
        query = f'{domain} "{term}" after:{start-timedelta(days=1)} before:{until}'
        ranking.append(dict(keyword=term, recent=current, previous=previous, signal=signal,
                            query=query, search=search_link(channel, term, start, until)))
    # Prefer a measured increase, then breadth. Input order breaks exact ties.
    ranking.sort(key=lambda k: (k['signal'] == 'more_authors', k['recent']), reverse=True)
    winner = ranking[0] if ranking[0]['recent'] >= 2 else None
    return dict(id=slot['id'], channel=channel, author=slot['author'], topic=slot['topic'],
                previous_from=start.isoformat(), recent_from=split.isoformat(), through=today.isoformat(),
                status='ready' if winner else 'needs_research',
                keyword=winner['keyword'] if winner else None, ranking=ranking, sources=sources,
                suggestions=related_phrases(sources, terms),
                reason=('More distinct authors than in the previous sample.' if winner and winner['signal'] == 'more_authors'
                        else 'Repeated by distinct authors. Growth unproven.' if winner
                        else 'Find two recent organic authors using the same phrase on this platform.'))
