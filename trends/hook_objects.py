"""Narrow the vocabulary of speculative captions for the opening only."""
import re

# Specific device labels and attributes that a single thumbnail cannot establish.
OBJECTS = {
    'remote': (r'remote(?: control)?', 'object'),
    'watch': (r'smart ?watch|fitness tracker|wristwatch', 'wrist device'),
    'recorder': (r'(?:(?:voice|audio|digital) )?recorder', 'device'),
    'phone': (r'(?:smart|mobile |cell )?phone', 'object'),
    'microphone': (r'microphone|mic', 'object'),
    'earbuds': (r'earbuds?|earphones?|airpods?', 'accessory'),
    'colored_object': (r'(?:red|green|blue|pink|purple|yellow|orange|black|white) object', 'object'),
}
PATTERNS = {name: re.compile(r'\b(?:' + expr + r')\b', re.I)
            for name, (expr, _) in OBJECTS.items()}


def mentions(text):
    return [key for key, pattern in PATTERNS.items() if pattern.search(text)]


def check(frames, details):
    """Only compare descriptions of the same instant. Absence is uncertainty."""
    crops = {r['start']: r['text'] for r in details.get('scenes', [])}
    decisions = []
    for row in frames:
        text = row.get('wide_text') or row['text']
        crop = crops.get(row['start'], '')
        for key in mentions(text):
            # Repeated device guesses by one model are not independent proof.
            status = 'unavailable' if not crop else 'uncertain'
            if key in mentions(crop):
                status = 'agreement'
            decisions.append(dict(ref=row['id'], object=key, status=status))
    return decisions


def filter_text(text, ref, decisions):
    for decision in decisions:
        key = decision['object']
        if decision['ref'] == ref and (decision['status'] != 'agreement' or key in ('watch','colored_object')):
            text = PATTERNS[key].sub(OBJECTS[key][1], text)
    return re.sub(r'\b(device|object) \1\b',r'\1',text,flags=re.I)
