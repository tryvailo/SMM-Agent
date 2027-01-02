"""Bounded, anonymous metadata reads from public social profiles."""
import json
import re
import subprocess
from datetime import datetime, timezone
from html.parser import HTMLParser

from ci.collect import post_url

HANDLE = re.compile(r'[a-zA-Z0-9_.]{2,32}')
LIMIT = 20


class FeedError(Exception):
    """A fixed reason code, never a response body."""


def published(value):
    if type(value) in (int, float) and 0 < value < 10**10:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return None


def command(args):
    result = subprocess.run(args, timeout=35, capture_output=True, text=True, errors='replace')
    if result.returncode:
        if re.search(r'login|log in|sign.in|rate.limit|429|403|captcha|challenge', result.stderr, re.I):
            raise FeedError('restricted')
        raise FeedError('unavailable')
    return result.stdout


def tiktok(handle, link=None, *, depth=LIMIT):
    url = 'https://www.tiktok.com/@'+handle
    if link:
        net, code, url = post_url(link)
        if net!='tiktok' or '/@'+handle+'/' not in url.lower():
            raise ValueError('Wrong post')
    fmt = '{"id":%(id)j,"caption":%(description)j,"stamp":%(timestamp)j,"day":%(upload_date)j,"views":%(view_count)j,"likes":%(like_count)j,"comments":%(comment_count)j,"shares":%(repost_count)j}'
    args = ['yt-dlp','--ignore-config','--no-plugin-dirs','--no-remote-components',
            '--no-cache-dir','--no-update','--proxy','','--skip-download','--no-warnings',
            '--socket-timeout','8','--extractor-retries','0','--retries','0']
    args += ['--no-playlist'] if link else ['--flat-playlist','--playlist-end',str(depth)]
    output = command(args+['--print',fmt,'--',url])
    for line in output.splitlines()[:depth]:
        item = json.loads(line)
        pid = str(item.get('id'))
        if not re.fullmatch(r'[0-9]{12,24}',pid) or (link and code!=pid):
            continue
        date = published(item.get('stamp'))
        if not date and re.fullmatch('[0-9]{8}',str(item.get('day'))):
            date = datetime.strptime(item['day'],'%Y%m%d').date().isoformat()
        yield dict(id=pid,url=f'https://www.tiktok.com/@{handle}/video/{pid}',
                   published=date,views=item.get('views'),caption=item.get('caption'),
                   likes=item.get('likes'),comments=item.get('comments'),shares=item.get('shares'))


class PublicPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.script = False
        self.items = []

    def handle_starttag(self, tag, attrs):
        self.script = tag=='script' and dict(attrs).get('type')=='application/json'

    def handle_endtag(self, tag):
        if tag=='script':
            self.script = False

    def handle_data(self, data):
        if self.script:
            try:
                self.items.append(json.loads(data))
            except (ValueError,RecursionError):
                pass


def instagram(handle, link=None, *, include_hidden=False):
    url = 'https://www.instagram.com/'+handle+'/'
    if link:
        net, code, url = post_url(link)
        if net!='reels' or '/reel/' not in url:
            raise ValueError('Wrong post')
    # Only the public HTML. No redirects to login, saved sessions or private endpoints.
    body = command(['/usr/bin/curl','-q','-fsS','--proxy','','--max-time','15',
                    '--max-filesize','6000000','--proto','=https','-w','\n%{http_code}','--',url])
    data, status = body.rsplit('\n',1)
    if status!='200' or re.search(r'"login_required"\s*:\s*true|<title[^>]*>\s*(Login|Log in)|Please wait a few minutes',data,re.I):
        raise FeedError('restricted')
    page = PublicPage()
    page.feed(data)
    seen = set()
    while page.items and len(seen)<LIMIT:
        item = page.items.pop()
        if isinstance(item,list):
            page.items.extend(item)
        if not isinstance(item,dict):
            continue
        page.items.extend(x for x in item.values() if isinstance(x,(list,dict)))
        pid = item.get('shortcode') or item.get('code')
        if not isinstance(pid,str) or not re.fullmatch(r'[\w-]{5,30}',pid,re.ASCII) or pid in seen:
            continue
        author = item.get('owner') or item.get('user')
        if not isinstance(author,dict) or str(author.get('username')).lower()!=handle:
            continue
        if (link and pid!=code) or (item.get('product_type')!='clips' and item.get('is_video') is not True):
            continue
        views = item.get('play_count')
        if views is None:
            views = item.get('video_view_count')
        if type(views)!=int:
            if not include_hidden:
                continue
            views=None
        caption = item.get('caption')
        seen.add(pid)
        yield dict(id=pid,url=f'https://www.instagram.com/reel/{pid}/',views=views,
                   likes=item.get('like_count'),comments=item.get('comment_count'),
                   caption=caption.get('text') if isinstance(caption,dict) else caption,
                   published=published(item.get('taken_at') or item.get('taken_at_timestamp')))
    if not seen:
        raise FeedError('no_public_counts')


def fetch(net, handle, link=None, *, include_hidden=False, depth=LIMIT):
    if net not in ('tiktok','reels') or not HANDLE.fullmatch(handle) or handle in ('.','..'):
        raise ValueError('Invalid profile')
    if type(depth) is not int or not 1 <= depth <= 130:
        raise ValueError('Invalid profile depth')
    if net=='tiktok':
        return list(tiktok(handle,link,depth=depth))
    return list(instagram(handle,link,include_hidden=include_hidden))
