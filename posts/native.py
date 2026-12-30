"""Visible, temporary Chrome window for an explicitly requested one-off search."""
from datetime import datetime
import re
import sys
from urllib.parse import parse_qs, urlsplit

from trends.storage import UTC
from .research import identity, matches

# Stay on search results. Read only a post's own UI, never the sidebar, inbox or response payloads.
X = 'main article'
LI = 'main h2'
TIME = re.compile(r'(?<!\w)(\d{1,3}[mhdw])\s*•')
PERMALINK = re.compile(r'^https://(?:www\.)?linkedin\.com/(?:posts/|feed/update/urn:li:)')
MAX_LINKS = 6


def excerpt(body, terms):
    clean = ' '.join(re.sub(r'https?://\S+', ' ', body).split())
    if not matches(clean, terms):
        return None
    for term in terms:
        i = clean.casefold().find(term.casefold())
        if i >= 0:
            return clean[max(0, i-50):i+len(term)+80].strip()
    return clean[:160]


def gate(url, text):
    route = urlsplit(url).path.lower()
    if re.search(r'challenge|checkpoint|captcha', route) or re.search(
            r'verify you are human|security verification|unusual activity|captcha', text, re.I):
        return 'blocked'
    if re.search(r'/login|/authwall|/signup|/uas/login', route) or re.search(
            r'sign in to (?:linkedin|x)|log in to x|join linkedin to', text, re.I):
        return 'login_required'
    if re.search(r'rate limit|search limit|too many requests', text, re.I):
        return 'limited'
    if re.search(r'no results (?:for|found)|no matching results|try searching for something else', text, re.I):
        return 'no_results'
    return 'unrecognized'


def safe_view(href):
    if PERMALINK.match(href):
        return True
    parts = urlsplit(href)
    if (parts.scheme, parts.netloc, parts.path) != ('https', 'www.linkedin.com', '/safety/go/'):
        return False
    target = parse_qs(parts.query).get('url', [])
    return len(target) == 1 and bool(re.fullmatch(r'https://lnkd\.in/p/[\w-]+/?', target[0]))


def menu_link(page, card, profile, phrase):
    """Follow only the native View post confirmation. Never inspect the clipboard."""
    previous = page.get_by_role('alert').get_by_role('link', name='View post', exact=True)
    old = {link.get_attribute('href') for link in previous.all()}
    card.get_by_role('button', name=re.compile('^Open control menu for post by ')).click()
    page.get_by_role('menuitem', name='Copy link to post', exact=True).click()
    for _ in range(10):
        for link in previous.all():
            href = link.get_attribute('href')
            if not href or href in old or not safe_view(href):
                continue
            tab = page.context.new_page()
            try:
                tab.goto(href, wait_until='domcontentloaded', timeout=12000)
                tab.wait_for_url(PERMALINK, timeout=6000, wait_until='domcontentloaded')
                # A stale notification or a redirect must not attach another author's link.
                tab.locator('main a[href*="'+profile+'/"]:visible').first.wait_for(timeout=4000)
                tab.locator('main').get_by_text(phrase, exact=False).first.wait_for(state='visible', timeout=4000)
                return tab.url
            finally:
                tab.close()
        page.wait_for_timeout(200)
    return None


def extract(page, card, query, allow_menu):
    is_x = query['channel'] == 'x'
    text = card.inner_text()
    if re.search(r'(?im)^\s*(?:promoted|sponsored|ad|reposted|.+ reposted)\s*$', text):
        return None
    stamp = card.locator('time[datetime]').first
    when = stamp.get_attribute('datetime') if stamp.count() else None
    if is_x:
        if not when:
            return None
        url = stamp.locator('xpath=ancestor::a[1]').get_attribute('href') or ''
        if url.startswith('/'):
            url = 'https://x.com' + url
        author = urlsplit(url).path.split('/')[1]
        body = text.partition(stamp.inner_text())[2]
    else:
        age = TIME.search(text[:500])
        if not age:
            # Inline links can run into the timestamp in rendered text.
            age = re.search(r'(\d{1,3}[mhdw])\s*•', text[:500])
        if not when and not age:
            return None
        when = when or age[1]
        body = text[age.end():] if age else text
        href = card.locator('a[href*="/in/"],a[href*="/company/"]').first.get_attribute('href') or ''
        owner = re.fullmatch(r'/(in|company)/([\w.-]+)/?', urlsplit(href).path)
        if not owner:
            return None
        author = owner[2]
        # Only the post header may supply a direct permalink. Body links can point elsewhere.
        header = card.locator('a[href*="/posts/"]:has(time),a[href*="/feed/update/"]:has(time)').first
        url = header.get_attribute('href') if header.count() else None
        if url and url.startswith('/'):
            url = 'https://www.linkedin.com' + url
    snippet = excerpt(body, query['terms'])
    if not snippet:
        return None
    if not is_x and not url and allow_menu:
        phrase = next((term for term in query['terms'] if term.casefold() in snippet.casefold()), None)
        if not phrase:
            raise ValueError('Cannot verify a shortened hashtag against the original')
        url = menu_link(page, card, owner[0].rstrip('/'), phrase)
    if not url:
        raise ValueError('Missing native link')
    author, url, _ = identity(dict(channel=query['channel'], author=author, url=url))
    return dict(author=author, url=url, when=when, excerpt=snippet, marked=False)


def visit(page, query, login, copy_links, browser_error):
    is_x = query['channel'] == 'x'
    cards, seen = [], set()
    partial, attempts = False, 0
    selectors = page.locator(X) if is_x else page.locator(LI).filter(has_text=re.compile(r'^\s*Feed post\s*$'))
    try:
        page.goto(query['url'], wait_until='domcontentloaded', timeout=22000)
        try:
            selectors.first.wait_for(state='attached', timeout=8000)
        except browser_error:
            notices = page.locator('h1:visible,h2:visible,[role=alert]:visible,[role=status]:visible')
            state = gate(page.url, ' '.join(n.inner_text() for n in notices.all()[:10]))
            if state != 'login_required' or not login:
                return state, []
            print('Sign in yourself in the visible Chrome window. Waiting up to two minutes.',
                  flush=True, file=sys.stderr)
            try:
                landing = (r'^https://x\.com/(?:home|search)(?:[/?]|$)' if is_x else
                           r'^https://www\.linkedin\.com/(?:feed|search/results/content)(?:[/?]|$)')
                page.wait_for_url(re.compile(landing), timeout=120000, wait_until='domcontentloaded')
                page.goto(query['url'], wait_until='domcontentloaded', timeout=22000)
                selectors.first.wait_for(state='attached', timeout=8000)
            except browser_error:
                return 'login_required', []
        actual = urlsplit(page.url)
        expected = urlsplit(query['url'])
        key = 'q' if is_x else 'keywords'
        if ((actual.scheme, actual.netloc, actual.path) != (expected.scheme, expected.netloc, expected.path) or
                parse_qs(actual.query).get(key) != parse_qs(expected.query)[key]):
            return 'unrecognized', []
        latest = page.get_by_role('tab', name='Latest', selected=True) if is_x else page.get_by_role(
            'checkbox', name='Latest', checked=True)
        if not latest.count():
            return 'unrecognized', []
        for scroll in range(3):
            for item in selectors.all()[:20]:
                try:
                    card = item if is_x else item.locator('..')
                    if not card.is_visible():
                        continue
                    text = card.inner_text()
                    key = re.sub(r'\b\d+[mhdw]\b', '', text[:350])
                    if key in seen:
                        continue
                    seen.add(key)
                    if not is_x and copy_links and matches(text, query['terms']):
                        if attempts >= MAX_LINKS:
                            return 'partial' if partial else 'read', cards
                        attempts += 1
                    found = extract(page, card, query, copy_links)
                    if found:
                        cards.append(found)
                except (browser_error, ValueError, IndexError):
                    partial = True
                    if not is_x:
                        page.keyboard.press('Escape')
                if len(cards) >= (20 if is_x else MAX_LINKS) or len(seen) >= 40:
                    return 'partial' if partial else 'read', cards
            if scroll < 2:
                page.mouse.wheel(0, 1000)
                page.wait_for_timeout(900)
        return 'partial' if partial else 'read', cards
    except browser_error:
        return ('partial' if cards else 'failed'), cards


def scan(plan, login, copy_links):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise RuntimeError('Install Python Playwright for --public or use the Codex browser with --plan.') from exc
    results, stop = [], {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=False)
            try:
                context = browser.new_context(locale='en-US', timezone_id='UTC', accept_downloads=False)
                context.set_default_timeout(3000)
                for query in plan['queries']:
                    channel = query['channel']
                    status, cards = stop.get(channel), []
                    if not status:
                        page = context.new_page()
                        try:
                            status, cards = visit(page, query, login, copy_links, Error)
                        finally:
                            page.close()
                        if status in ('blocked', 'limited', 'login_required', 'failed', 'unrecognized'):
                            stop[channel] = status
                    results.append(dict(id=query['id'], status=status, cards=cards,
                                        observed_at=datetime.now(UTC).isoformat()))
            finally:
                browser.close()
    except Error as exc:
        raise RuntimeError('Could not use local Chrome. Check the browser installation and visible desktop.') from exc
    return dict(plan_id=plan['plan_id'], results=results)
