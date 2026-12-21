"""Read ordinary public search pages or local HTML saved from a results page."""
import json
import re
from html.parser import HTMLParser
from urllib.parse import quote, urljoin

from ci.collect import post_url
from ops.watch_feed import command, published, FeedError, HANDLE


def search_url(net,term):
    site=('https://www.tiktok.com/search?q=' if net=='tiktok'
          else 'https://www.instagram.com/explore/search/keyword/?q=')
    return site+quote(term,safe='')


class Results(HTMLParser):
    def __init__(self,net):
        super().__init__()
        self.net=net
        self.link=None
        self.script=False
        self.cards={}
        self.items=[]

    def add(self,url,author,caption,views=None,date=None):
        try:
            platform,code,url=post_url(url)
        except (ValueError,AttributeError):
            return
        if platform!=self.net or (platform=='reels' and '/reel/' not in url):
            return
        if not HANDLE.fullmatch(author) or author.startswith('.') or '..' in author:
            return
        if platform=='tiktok' and '/@'+author.lower()+'/' not in url.lower():
            return
        old=self.cards.get(code,{})
        if old and old['creator']!=author.lower():
            return
        self.cards[code]=dict(id=code,url=url,platform=platform,creator=author.lower(),
                              caption=str(caption or old.get('caption',''))[:1800],
                              views=views if type(views)==int and views>=0 else old.get('views'),
                              published=date or old.get('published'))

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='script':
            self.script=a.get('type')=='application/json' or a.get('id')=='__UNIVERSAL_DATA_FOR_REHYDRATION__'
        if tag=='a':
            url=urljoin(search_url(self.net,''),a.get('href') or '')
            self.link=[url,[a.get('aria-label') or '']]
        if tag=='img' and self.link:
            self.link[1].append(a.get('alt') or '')

    def handle_data(self,data):
        if self.script:
            try:
                self.items.append(json.loads(data))
            except (RecursionError,ValueError):
                pass
        elif self.link:
            self.link[1].append(data.strip())

    def handle_endtag(self,tag):
        if tag=='script':
            self.script=False
        if tag=='a' and self.link:
            url,parts=self.link
            self.link=None
            tt=re.match(r'https://(?:www\.)?tiktok\.com/@([\w.-]+)/video/',url)
            ig=re.fullmatch(r'https://(?:www\.)?instagram\.com/([\w.]+)/reel/([\w-]+)/?(?:\?.*)?',url)
            caption=' '.join(p for p in parts if p)
            if tt:
                self.add(url,tt[1],caption)
            elif ig:
                self.add('https://www.instagram.com/reel/'+ig[2]+'/',ig[1],caption)
            elif '/reel/' in url:
                owner=re.search(r'\bon Instagram by ([\w.]+)\b',caption)
                if owner:
                    self.add(url,owner[1],caption)

    def extract(self):
        while self.items:
            item=self.items.pop()
            if isinstance(item,list):
                self.items.extend(item)
            if not isinstance(item,dict):
                continue
            self.items.extend(v for v in item.values() if isinstance(v,(list,dict)))
            if self.net=='tiktok':
                author=item.get('author')
                stats=item.get('stats')
                if not isinstance(author,dict) or not isinstance(stats,dict) or 'video' not in item:
                    continue
                handle=str(author.get('uniqueId') or '')
                url=f"https://www.tiktok.com/@{handle}/video/{item.get('id')}"
                self.add(url,handle,item.get('desc'),stats.get('playCount'),published(item.get('createTime')))
            else:
                owner=item.get('owner') or item.get('user')
                if not isinstance(owner,dict) or item.get('product_type')!='clips':
                    continue
                code=item.get('shortcode') or item.get('code')
                if not isinstance(code,str):
                    continue
                caption=item.get('caption')
                self.add(f'https://www.instagram.com/reel/{code}/',str(owner.get('username') or ''),
                         caption.get('text') if isinstance(caption,dict) else caption,
                         item.get('play_count',item.get('video_view_count')),
                         published(item.get('taken_at') or item.get('taken_at_timestamp')))
        return list(self.cards.values())[:60]


def search(net,term):
    raw=command(['/usr/bin/curl','-q','-fsS','--proxy','','--max-time','15','--max-filesize',
                 '6000000','--proto','=https','-w','\n%{http_code}','--',search_url(net,term)])
    html,status=raw.rsplit('\n',1)
    if status!='200' or re.search(r'<title[^>]*>[^<]*(login|log in|captcha|security check)|"login_required"\s*:\s*true',html,re.I):
        raise FeedError('restricted')
    page=Results(net)
    page.feed(html)
    return page.extract()
