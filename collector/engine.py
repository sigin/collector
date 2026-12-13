"""Config-driven collection of public sources; never purchase or bypass access controls."""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

import requests
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
AGENT = 'CollectorMonitor/0.2 (+https://github.com/sigin/collector)'


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def compact(s):
    return ' '.join(str(s or '').split())


def money(v):
    if v is None or isinstance(v, bool):
        return None
    s = str(v).replace('R$', '').strip().replace(' ', '')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        d = Decimal(s)
        return float(d.quantize(Decimal('.01'))) if d.is_finite() and d > 0 else None
    except (InvalidOperation, ValueError):
        return None


def nodes(x):
    if isinstance(x, list):
        for i in x:
            yield from nodes(i)
    elif isinstance(x, dict):
        yield x
        for i in x.values():
            if isinstance(i, (dict, list)):
                yield from nodes(i)


def typed(node, name):
    t = node.get('@type', [])
    return name in (t if isinstance(t, list) else [t])


def jsonld(soup):
    for el in soup.select('script[type="application/ld+json"]'):
        try:
            yield from nodes(json.loads(el.string or el.get_text()))
        except (ValueError, TypeError):
            continue


def evidence(text, pattern):
    m = re.search(pattern, text, re.I)
    return compact(text[max(0, m.start()-55):m.end()+90])[:210] if m else None


class Fetcher:
    def __init__(self, domains):
        self.domains = domains
        self.session = requests.Session()
        self.session.headers['User-Agent'] = AGENT
        self.rules = {}

    def allowed(self, url):
        p = urlsplit(url)
        h = p.hostname or ''
        return p.scheme == 'https' and not p.username and not p.password and p.port in (None,443) and any(h == d or h.endswith('.'+d) for d in self.domains)

    def permitted(self, url):
        if not self.allowed(url):
            raise ValueError('domain or scheme not allowed')
        p = urlsplit(url)
        origin = p.scheme+'://'+p.netloc
        if origin not in self.rules:
            r = self.session.get(origin+'/robots.txt', timeout=15, allow_redirects=False)
            if r.status_code in (404,410):
                self.rules[origin] = None
            elif r.status_code == 200:
                rule = RobotFileParser()
                rule.parse(r.text.splitlines())
                self.rules[origin] = rule
            else:
                raise RuntimeError(f'robots.txt unavailable or restricted: HTTP {r.status_code}')
        rule = self.rules[origin]
        if rule and not rule.can_fetch(AGENT, url):
            raise RuntimeError('robots.txt disallows collection')

    def get(self, url):
        for _ in range(6):
            self.permitted(url)
            time.sleep(.7)
            with self.session.get(url, timeout=(10,25), allow_redirects=False, stream=True) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers['Location'])
                    continue
                r.raise_for_status()
                chunks = bytearray()
                for chunk in r.iter_content(65536):
                    chunks.extend(chunk)
                    if len(chunks)>5_000_000:
                        raise RuntimeError('response too large')
                return url, bytes(chunks), dict(r.headers)
        raise RuntimeError('too many redirects')


def meta(soup, name):
    el = soup.find('meta', attrs={'property':name}) or soup.find('meta', attrs={'name':name})
    return el.get('content') if el else None


def extract_price_text(text, pattern):
    """Only a labelled currency amount, not any number or installment."""
    m = re.search(pattern, compact(text), re.I)
    return money(m.group(1)) if m else None


def explicit_accessory(text, pattern):
    mention = evidence(text, pattern)
    if not mention:
        return {'status':'not_informed','evidence':None}
    # Do not guess kit contents from a mere mention, a navigation link or a photo.
    negative = evidence(text, r'(?:não\s+(?:acompanha|inclui|inclus[oa])|vendid[oa]\s+separadamente|sem)\s+(?:a\s+|o\s+)?(?:'+pattern+r')')
    positive = evidence(text, r'(?:acessório\s+incluso|inclui|acompanha|inclus[oa]|contém)\s*[:\-]?\s*(?:um[a]?\s+|a\s+|o\s+)?(?:'+pattern+r')')
    status = 'mentioned_review_required' if negative and positive else 'not_included' if negative else 'included' if positive else 'mentioned_review_required'
    return {'status':status,'evidence':negative or positive or mention}


def extract_product(body, cfg, source):
    soup = BeautifulSoup(body, 'html.parser')
    pc = cfg['product']
    pattern = pc['title_regex']
    product = next((p for p in jsonld(soup) if typed(p,'Product') and re.search(pattern,str(p.get('name','')),re.I)),{})
    title = compact(product.get('name') or (soup.h1.get_text(' ',strip=True) if soup.h1 else meta(soup,'og:title')))
    if not re.search(pattern,title,re.I):
        raise ValueError('product identity not confirmed')
    raw_offers=product.get('offers',[])
    if isinstance(raw_offers,dict): raw_offers=[raw_offers]
    offers=[o for o in (raw_offers or []) if isinstance(o,dict) and not typed(o,'AggregateOffer')]
    offer=offers[0] if len(offers)==1 and len(raw_offers)==1 else {}
    currency=offer.get('priceCurrency') or meta(soup,'product:price:currency')
    raw_price=offer.get('price') if offer else meta(soup,'product:price:amount') if not raw_offers else None
    price=money(raw_price) if currency==pc.get('currency') else None
    availability={'InStock':'in_stock','OutOfStock':'out_of_stock','SoldOut':'out_of_stock','PreOrder':'preorder','BackOrder':'backorder'}.get(str(offer.get('availability') or '').split('/')[-1],'unknown')
    parts=[BeautifulSoup(str(product.get('description') or ''),'html.parser').get_text(' ',strip=True)]
    for selector in source.get('description_selectors',pc.get('description_selectors',[])):
        parts.extend(el.get_text(' ',strip=True) for el in soup.select(selector)[:3])
    desc=compact(' '.join(parts))[:24000]
    checks={k:evidence(title+' '+desc,p) for k,p in pc.get('evidence',{}).items()}
    # Scoped product purchase boxes only, never body text with related products.
    purchase = compact(' '.join(el.get_text(' ',strip=True) for selector in source.get('purchase_selectors',[]) for el in soup.select(selector)[:1]))
    pix_pattern = r'R\$\s*([\d.]+,\d{2})\s*(?:à\s+vista\s+)?(?:no|via|com|por)\s*(?:desconto\s+)?pix\b'
    pix_price = extract_price_text(purchase,pix_pattern)
    if pix_price is None:
        pix_price = extract_price_text(purchase,r'\bpix\s*[:\-]?\s*R\$\s*([\d.]+,\d{2})')
    # A missing structured offer is not replaced with an unlabelled HTML number.
    price_kind = 'published_structured_offer' if price is not None else 'unknown'
    if availability == 'unknown':
        av = soup.select_one('[itemprop="availability"]')
        if av:
            av_value = (av.get('href') or av.get('content') or '').split('/')[-1]
            availability = {'InStock':'in_stock','OutOfStock':'out_of_stock','SoldOut':'out_of_stock','PreOrder':'preorder','BackOrder':'backorder'}.get(av_value,'unknown')
    accessories={}
    for name,pat in pc.get('accessories',{}).items():
        accessories[name]=explicit_accessory(title+' '+desc,pat)
    model = next((m for m in cfg.get('models',[]) if re.search(m['pattern'],title,re.I)),None)
    if cfg.get('models') and not model:
        raise ValueError('model identity not confirmed')
    size = '4/4' if re.search(r'(?<!\d)4\s*[/_-]\s*4(?!\d)|\btamanho\s+inteiro\b',title+' '+desc,re.I) else 'unknown'
    if pc.get('require_full_size') and re.search(r'(?<!\d)(?:1\s*/\s*[248]|3\s*/\s*4|7\s*/\s*8)(?!\d)',title,re.I):
        raise ValueError('fractional-size violin excluded')
    if pc.get('require_full_size') and not re.search(r'\bviolino\b|\bviolin\b',title,re.I):
        raise ValueError('instrument type not confirmed')
    rating = product.get('aggregateRating') or {}
    if not isinstance(rating,dict): rating={}
    try:
        score=float(rating.get('ratingValue'))
        count=int(rating.get('reviewCount') or rating.get('ratingCount'))
        best=float(rating.get('bestRating',5))
        review_data={'value':score,'count':count,'best':best,'provenance':'listing_structured_aggregate'} if 0<score<=best and count>0 else None
    except (ValueError,TypeError,OverflowError):
        review_data=None
    seller=offer.get('seller')
    if isinstance(seller,dict): seller=seller.get('name')
    return {'title':title,'seller':compact(seller or source.get('seller')) or None,'price':price,'currency':currency,
            'price_kind':price_kind, 'availability':availability,
            'condition':str(offer.get('itemCondition') or product.get('itemCondition') or 'unknown').split('/')[-1],
            'model':model['id'] if model else None,'model_profile':model,'size':size,'rating':review_data,'evidence':checks,'accessories':accessories,'pix_price':pix_price,'coupon':None,'shipping':None,'total':None,'delivery':None,
            'luthier_status':'pending_review' if checks.get('luthier') else 'not_confirmed','qualification':'candidate',
            'notes':['Evidence requires review of individual adjustment, seller, size, condition and inclusion. Checkout values not assumed.']}


def extract_generic(body, source):
    kind=source.get('type','html')
    if kind=='json':
        obj=json.loads(body)
        for key in source.get('path',[]): obj=obj[key]
        return {'value':obj}
    if kind=='rss':
        soup=BeautifulSoup(body,'xml')
        return {'items':[{k:compact(el.find(k).get_text()) if el.find(k) else '' for k in ('title','link','pubDate')} for el in soup.find_all('item')[:50]]}
    soup=BeautifulSoup(body,'html.parser')
    fields={}
    for name,sel in source.get('selectors',{}).items():
        el=soup.select_one(sel)
        fields[name]=compact(el.get_text(' ',strip=True)) if el else None
    return {'fields':fields}


def discover(body,base,source,fetcher,cfg):
    out=[]
    for a in BeautifulSoup(body,'html.parser').select(source.get('link_selector','a[href]')):
        u=urldefrag(urljoin(base,a.get('href','')))[0]
        if fetcher.allowed(u) and re.search(source['link_regex'],u,re.I) and re.search(cfg['product']['title_regex'],compact(a.get_text(' ',strip=True)+' '+u.replace('-',' ')),re.I) and u not in out:
            out.append(u)
        if len(out)>=source.get('limit',5): break
    return out


def brave_search(cfg):
    key=os.getenv('BRAVE_SEARCH_API_KEY')
    if not key: return [],[{'type':'search','status':'not_configured','detail':'BRAVE_SEARCH_API_KEY absent; direct URLs and configured lists still run'}]
    urls,events=[],[]
    for q in cfg.get('search_queries',[])[:8]:
        try:
            r=requests.get('https://api.search.brave.com/res/v1/web/search',params={'q':q,'country':'BR','search_lang':'pt-br','count':10},headers={'X-Subscription-Token':key,'Accept':'application/json'},timeout=25)
            r.raise_for_status()
            hits=r.json().get('web',{}).get('results',[])
            urls.extend(x['url'] for x in hits if isinstance(x.get('url'),str))
            # Search results are discovery only. Never record snippets as current prices.
            events.append({'type':'search','query':q,'status':'ok','count':len(hits),
                           'discovery_urls':[x['url'] for x in hits if isinstance(x.get('url'),str)]})
        except (requests.RequestException,ValueError,KeyError) as exc:
            events.append({'type':'search','query':q,'status':'error','detail':type(exc).__name__})
        time.sleep(1)
    return urls,events


def mercado_search(cfg):
    """Optional official API; a token must be supplied by the user, not scraped."""
    key = os.getenv('MELI_ACCESS_TOKEN')
    queries = cfg.get('mercado_queries',[])
    if not queries:
        return [], []
    if not key:
        return [], [{'type':'mercado_api','status':'not_configured','detail':'MELI_ACCESS_TOKEN absent; official API not queried'}]
    events, urls = [], []
    for q in queries[:4]:
        event={'type':'mercado_api','query':q}
        try:
            r=requests.get('https://api.mercadolibre.com/sites/MLB/search',
                           params={'q':q,'limit':20},headers={'Authorization':'Bearer '+key,'Accept':'application/json'},
                           timeout=25,allow_redirects=False)
            r.raise_for_status()
            if r.status_code!=200:
                raise ValueError('unexpected API response')
            matches=[]
            for item in r.json().get('results',[])[:20]:
                title=compact(item.get('title'))
                url=item.get('permalink')
                if not isinstance(url,str) or not re.search(cfg['product']['title_regex'],title,re.I):
                    continue
                url=url.replace('http://','https://',1) if url.startswith('http://') else url
                matches.append({'title':title,'url':url,'id':item.get('id'),'seller_id':(item.get('seller') or {}).get('id'),
                                'price':money(item.get('price')),'currency':item.get('currency_id'),
                                'condition':item.get('condition'),'provenance':'official_search_api_candidate'})
                urls.append(url)
            event.update(status='ok',count=len(matches),candidates=matches)
        except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
            code=getattr(getattr(exc,'response',None),'status_code',None)
            event.update(status='error',detail=f'Official API: {type(exc).__name__}'+(f' HTTP {code}' if code else ''))
        events.append(event)
        time.sleep(1)
    return urls,events


def collect(cfg):
    fetcher=Fetcher(cfg['allowed_domains']); queue=list(cfg['sources']); rows=[]; events=[]; seen=set()
    if cfg.get('search_queries'):
        urls,events=brave_search(cfg)
        queue += [{'url':u,'type':'product','origin':'search'} for u in urls[:35] if fetcher.allowed(u)]
    api_urls,api_events=mercado_search(cfg)
    events.extend(api_events)
    queue += [{'url':u,'type':'product','origin':'mercado_api'} for u in api_urls if fetcher.allowed(u)]
    while queue and len(seen)<cfg.get('max_requests',40):
        src=queue.pop(0); url=src['url']
        if url in seen: continue
        seen.add(url); ev={'url':url,'type':src.get('type','html'),'at':now()}
        for attempt in range(2):
            try:
                final,body,headers=fetcher.get(url)
                ev.update(final_url=final,http_last_modified=headers.get('Last-Modified'),sha256=hashlib.sha256(body).hexdigest())
                if src.get('type')=='listing':
                    links=discover(body,final,src,fetcher,cfg)
                    queue += [{'url':u,'type':'product','origin':url,'seller':src.get('seller')} for u in links]
                    ev['discovered']=len(links)
                else:
                    data=extract_product(body,cfg,src) if src.get('type')=='product' else extract_generic(body,src)
                    rows.append({'source_url':url,'url':final,'observed_at':now(),'data':data})
                ev['status']='ok'; ev.pop('detail',None)
                if src.get('type')=='listing' and not links:
                    ev.update(status='empty_unverified',detail='No extractable matching links; not proof of no offers')
                if src.get('type')=='product' and data['price'] is None:
                    ev.update(status='partial',detail='Product found but no unambiguous published price')
                break
            except (requests.RequestException,ValueError,RuntimeError,KeyError,TypeError) as exc:
                code=getattr(getattr(exc,'response',None),'status_code',None)
                msg=compact(str(exc))
                category='robots' if 'robots.txt' in msg else 'access_denied' if code in (401,403,429) else 'http' if code else 'network' if isinstance(exc,requests.RequestException) else 'extraction'
                ev.update(status='error',detail=msg[:400],attempts=attempt+1,category=category,http_status=code)
                if attempt==0 and (isinstance(exc,requests.Timeout) or code in (500,502,503,504)):
                    time.sleep(3); continue
                break
        events.append(ev)
    if queue:
        events.append({'type':'budget','status':'partial','detail':f'{len(queue)} queued URLs left at request limit'})
    # Redirects and discovery can point at the same listing.
    unique={}
    for row in rows:
        unique.setdefault(row['url'],row)
    return list(unique.values()),events


def persist(cfg,rows,events,out):
    out.mkdir(parents=True,exist_ok=True); stamp=now(); date=dt.datetime.now(ZoneInfo(cfg.get('timezone','America/Sao_Paulo'))).date().isoformat()
    prices=[r for r in rows if r['data'].get('price') is not None]
    incomplete=[e for e in events if e.get('status')!='ok']
    status='failed' if not rows or (cfg.get('product') and not prices) else 'partial' if incomplete else 'ok'
    r={'schema':1,'monitor':cfg['id'],'name':cfg.get('name',cfg['id']),'date':date,'run_at':stamp,'status':status,'observations':rows,'events':events,'references':cfg.get('references',[]),'models':cfg.get('models',[]),'metrics':{'observations':len(rows),'prices':len(prices),'available':sum(x['data'].get('availability')=='in_stock' for x in rows),'errors':sum(x.get('status')=='error' for x in events)}}
    (out/'latest.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (out/'history.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(r,ensure_ascii=False)+'\n')
    cols=['date','run_at','status','url','seller','title','price','currency','availability','condition','qualification','luthier_status','espaleira','shipping','pix_price','coupon']
    p=out/'history.csv'; exists=p.exists()
    with p.open('a',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols)
        if not exists: w.writeheader()
        for row in rows or [{'url':'','data':{}}]:
            d=row['data']; w.writerow({**{k:d.get(k) for k in cols},'date':date,'run_at':stamp,'status':status,'url':row['url'],'espaleira':d.get('accessories',{}).get('espaleira',{}).get('status')})
    lines=[f'# {cfg.get("name",cfg["id"])}','',f'Data: {date} | Status: {status} | Observações: {len(rows)}','','Preços publicados; candidatos não qualificados automaticamente.','']
    for row in rows:
        d=row['data']; lines += [f'- {d.get("title",row["url"])}: {d.get("price")} {d.get("currency") or ""}; {d.get("availability","")}; {d.get("luthier_status","")}',f'  - {row["url"]}']
    lines+=['','## Diagnóstico']+[f'- {e.get("url",e.get("type"))}: {e["status"]} {e.get("detail", "")}' for e in incomplete]
    (out/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return r


def main():
    p=argparse.ArgumentParser(); p.add_argument('monitor'); p.add_argument('--out',type=Path); a=p.parse_args()
    if not re.fullmatch(r'[a-z0-9_-]+',a.monitor): p.error('invalid monitor ID')
    cfg=yaml.safe_load((ROOT/'monitors'/(a.monitor+'.yaml')).read_text(encoding='utf-8'))
    if cfg['id']!=a.monitor: p.error('monitor ID mismatch')
    rows,events=collect(cfg); r=persist(cfg,rows,events,a.out or ROOT/'data'/a.monitor)
    print(json.dumps({k:r[k] for k in ('monitor','date','status')},ensure_ascii=False)); return 2 if r['status']=='failed' else 0

if __name__=='__main__': sys.exit(main())
