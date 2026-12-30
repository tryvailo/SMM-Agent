"""Compose from product-owned sentences. Never paste an observation into a draft."""
import re
import unicodedata

from trends.discovery import matches
from .research import field


# Each voice has a short and a long lead. All first-person facts come from the brief.
LEADS = {
    'en': {
        'founder': ('I founded {name}. Here’s my test for {term}.', 'As founder of {name}, here’s what I look for in {term}.'),
        'cofounder': ('We co-founded {name}. Here’s our test for {term}.', 'As co-founders of {name}, we judge {term} by one everyday test.'),
        'co-builder': ('I help build {name}. Here’s how we check {term}.', 'I help build {name}. Here’s a practical way to check {term}.'),
        'team': ('Our {name} team has a tip for {term}.', 'Here’s how our team at {name} approaches {term}.'),
        'expert': ('My test for {term} in {name} is simple.', 'Here’s the test I use to evaluate {term} with {name}.'),
    },
    'ru': {
        'founder': ('Я основатель {name}. Мой пример по теме «{term}».', 'Я основатель {name}. Вот что для меня важно в теме «{term}».'),
        'cofounder': ('Мы сооснователи {name}. Наш пример по теме «{term}».', 'Мы сооснователи {name}. У нас есть простой критерий для темы «{term}».'),
        'co-builder': ('Я помогаю создавать {name}. Вот как мы проверяем «{term}».', 'Мы участвуем в разработке {name}. Вот как мы проверяем сценарий «{term}».'),
        'team': ('Совет команды {name} по теме «{term}».', 'Команда {name} делится приёмом по теме «{term}».'),
        'expert': ('Моя проверка в {name} по теме «{term}».', 'По теме «{term}» я предлагаю вот такую проверку в {name}.'),
    },
}


def check_voice(author, text):
    folded = unicodedata.normalize('NFKC', text).casefold()
    if author == 'co-builder' and re.search(
            r'\b(?:co[\s‐‑–—-]*)?founder(?:s)?\b|\b(?:со)?основател\w*|\b(?:we|i)\s+(?:co[- ]?)?founded\b|'
            r'\b(?:мы|я)\s+(?:со)?основа[лн]\w*', folded):
        raise ValueError('Co-builder copy cannot claim a founder role')


def compose(product, slot, keyword, edit=None):
    language = product['language']
    name = field(product['name'], 'name', 80)
    role = slot['author']
    if slot.get('verified') is not True:
        raise ValueError(slot['id'] + ' needs a verified product example and source')
    proof = field(slot['proof'], 'proof')
    headline = field(slot['headline'], 'headline', 100)
    hook, action, result, closing = (field(slot[k], k) for k in ('hook', 'action', 'result', 'closing'))
    short, long = LEADS[language][role]
    if edit:
        if not isinstance(edit, str) or any(ord(c) < 32 and c != '\n' for c in edit):
            raise ValueError('Use plain text in copy edits')
        text = edit.strip()
    elif slot['channel'] == 'x':
        text = f'{hook}\n\n{short.format(name=name, term=keyword)}\n{action} {result}\n\n{closing}'
    else:
        text = '\n\n'.join([hook, long.format(name=name, term=keyword), action, result, closing])
    check_voice(role, '\n'.join([text, name, keyword, headline]))
    if not matches(text, [keyword]):
        raise ValueError('Include the researched phrase in the revised text')
    # Conservative editorial budget. Count wide characters twice and budget short URLs.
    if slot['channel'] == 'x':
        weighted = sum(1 if ord(c) <= 0x10ff or 0x2000 <= ord(c) <= 0x200d or
                       0x2010 <= ord(c) <= 0x201f or 0x2032 <= ord(c) <= 0x2037 else 2 for c in text)
        weighted += sum(max(0, 23-len(url)) for url in re.findall(r'https?://\S+', text))
        if weighted > 280:
            raise ValueError(slot['id'] + ' exceeds the X draft budget. Shorten the copy edit.')
    elif len(text) > 3000:
        raise ValueError('Shorten the LinkedIn draft')
    return dict(text=text, headline=headline, proof=proof)
