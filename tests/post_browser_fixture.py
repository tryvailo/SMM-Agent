"""Optional DOM test of the standalone driver. Fixture routes fulfill every URL locally."""
import unittest
from datetime import date
from playwright.sync_api import sync_playwright, Error

from posts.browser import plan_for
from posts.native import visit


PRODUCT = dict(name='Sample', language='en')
REQUEST = dict(posts=[dict(id=channel, channel=channel, topic='Approval', author='expert',
                           keywords=['design review']) for channel in ('x', 'linkedin')])
X_PAGE = """
<button role="tab" aria-selected="true">Latest</button>
<main><article>
<a href="/studio/status/123?s=22"><time datetime="2026-08-15T11:00:00Z">1h</time></a>
<p>Design review for the third draft</p></article>
<article><p>Ad</p><a href="/ad/status/456"><time datetime="2026-08-15T11:00:00Z">2h</time></a>
<p>Design review for a fourth draft</p></article></main>"""
LI_PAGE = """
<input type="checkbox" checked aria-label="Latest">
<main><div><h2 style="height:0;overflow:hidden">Feed post</h2>
<a href="https://www.linkedin.com/in/designer/">Author</a><span>10m • </span>
<button aria-label="Open control menu for post by Author" onclick="document.querySelector('[role=menuitem]').hidden=false">More</button>
<p>The design review happened yesterday.</p>
</div></main>
<button role="menuitem" hidden onclick="setTimeout(()=>document.querySelector('[role=alert] a').href='https://www.linkedin.com/posts/designer-share-123-h/',100)">Copy link to post</button>
<div role="alert"><a href="https://www.linkedin.com/posts/stale-share-101-a/">View post</a></div>
"""
DETAIL = """<main><a href="https://www.linkedin.com/in/designer/">Author</a><p>The design review happened yesterday.</p></main>"""


class BrowserDOM(unittest.TestCase):
    def test_original_card_link_and_stale_alert(self):
        queries = plan_for(PRODUCT, REQUEST, 'case', date(2026,8,15))['queries']
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                ctx = browser.new_context(service_workers='block')
                ctx.set_default_timeout(1600)
                requested = []

                def fixture(route):
                    url = route.request.url
                    requested.append(url)
                    if url.startswith('https://x.com/search?'):
                        body = X_PAGE
                    elif url.startswith('https://www.linkedin.com/search/results/content/'):
                        body = LI_PAGE
                    elif url == 'https://www.linkedin.com/posts/designer-share-123-h/':
                        body = DETAIL
                    else:
                        return route.abort()
                    route.fulfill(content_type='text/html;charset=utf-8', body=body)

                ctx.route('**/*', fixture)
                for query in queries:
                    page = ctx.new_page()
                    status, cards = visit(page, query, False, True, Error)
                    page.close()
                    self.assertEqual(status, 'read', (requested, cards))
                    self.assertEqual(len(cards), 1, (query["channel"], requested))
                    expected = ('https://x.com/studio/status/123' if query['channel']=='x' else
                                'https://www.linkedin.com/posts/designer-share-123-h/')
                    self.assertEqual(cards[0]['url'], expected)
                self.assertFalse(any('stale' in url for url in requested))
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
