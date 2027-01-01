"""One local switching decision shared by sales campaigns and standalone cuts."""
from datetime import date, datetime, timezone
from hashlib import sha256
import json

from .brief import clean

FIELDS = ('situation', 'job', 'alternative', 'limitation', 'alternative_source',
          'advantage', 'outcome', 'why_now', 'swap_reason', 'checked_on')


def template():
    return dict(dict.fromkeys(FIELDS, ''), interchangeable=None)


def check(value, support, verified, as_of=None, competitor=None):
    """Explicit editorial judgment. Never infer competitive truth from a score."""
    if value is None:
        value = {}
    if not isinstance(value, dict) or value.keys() - template().keys():
        raise ValueError('Use the JTBD review template')
    record = template()
    for key in FIELDS:
        if value.get(key) not in (None, ''):
            record[key] = clean(value[key], 'jtbd.' + key)
    swap = value.get('interchangeable')
    if swap is not None and type(swap) is not bool:
        raise ValueError('JTBD interchangeable must be true, false or null')
    record['interchangeable'] = swap
    day = record['checked_on']
    if day:
        when = date.fromisoformat(day)
        today = date.fromisoformat(as_of) if as_of else datetime.now(timezone.utc).date()
        if when.isoformat() != day or when > today:
            raise ValueError('JTBD evidence requires YYYY-MM-DD and cannot be in the future')
    missing = [k for k in FIELDS if not record[k]]
    if swap is None:
        missing.append('interchangeable')
    gaps = ['JTBD · complete ' + ', '.join(missing) + '.'] if missing else []
    if verified is not True or not isinstance(support, str) or not support.strip():
        gaps.append('JTBD · verify the product demonstration and cite the decisive moment.')
    elif clean(support, 'support').casefold() == record['alternative_source'].casefold():
        gaps.append('JTBD · cite distinct evidence for the alternative and the product.')
    if record['advantage'] and record['advantage'].casefold() == record['limitation'].casefold():
        gaps.append('JTBD · explain what changes for the viewer.')
    if competitor and record['alternative'].casefold() != competitor.casefold():
        gaps.append('JTBD · assess the same alternative as the named comparison.')
    if swap:
        gaps.append('JTBD · interchangeable promise. Demonstrate a difference or propose education separately.')
    status = 'rework' if swap else 'verify' if gaps else 'pass'
    return dict(status=status, answers=record, blockers=gaps)


def production_review(product, scope, *, preview=False, reviews=None):
    """Standalone and weekly jobs have no campaign card. Bind a private one to the inputs."""
    key = sha256(json.dumps(scope, sort_keys=True, allow_nan=False).encode()).hexdigest()
    if not isinstance(reviews, (dict, type(None))):
        raise ValueError('Expected JTBD reviews keyed by the input digest')
    if reviews and key in reviews:
        data = reviews[key]
        path = 'recipe.jtbd_reviews.' + key
    else:
        folder = product/'jtbd'
        path = folder/(key+'.json')
        if folder.is_symlink() or path.is_symlink():
            raise ValueError('Expected a local JTBD review')
        folder.mkdir(mode=0o700, exist_ok=True)
        if not path.exists():
            with path.open('x', encoding='utf8') as out:
                json.dump(dict(key=key, product=scope['product'], story=scope['story'],
                               support='', verified=False, jtbd=template()), out, indent=2, ensure_ascii=False)
        data = json.loads(path.read_text(encoding='utf8'))
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in
            [('key', key), ('product', scope['product']), ('story', scope['story'])]):
        raise ValueError('JTBD review does not match this product and story')
    result = check(data.get('jtbd'), data.get('support'), data.get('verified'))
    if not preview and result['blockers']:
        raise ValueError(f'Complete {path} before production. ' + ' '.join(result['blockers']))
    return dict(path=str(path), status=result['status'], blockers=result['blockers'])
