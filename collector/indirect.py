"""Small, read-only trial of explicitly published third-party interfaces.

No credentials, no website scraping, no affiliate-link visits, no checkout.
Results are isolated from direct observations and never qualify a purchase.
"""
import datetime as dt
import json
import math
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

ROOT=Path(__file__).resolve().parents[1]
DES='https://descontinho.app/api/v1'
CLOO='https://cloo.be/mcp'
OPEN_DATA={'farejapreco':'https://farejapreco.com.br','mundododesconto':'https://mundododesconto.com.br'}
AGENT='CollectorMonitor/0.4 (+https://github.com/sigin/collector)'


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def positive(v):
    return v if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0 else None


def safe_link(v,domain):
    if not isinstance(v,str):
        return None
    p=urlsplit(v)
    return v if p.scheme=='https' and p.hostname in (domain,'www.'+domain) and not p.username and not p.password else None


def model_for(title,models):
    if not isinstance(title,str) or not re.search(r'\bviolino\b|\bviolin\b',title,re.I):
        return None
    if re.search(r'(?<!\d)(?:1\s*/\s*[248]|3\s*/\s*4|7\s*/\s*8)(?!\d)',title):
        return None
    for m in models:
        pat=r'\s*[-_]?\s*'.join(map(re.escape,m.split())) if ' ' in m else re.escape(m[:2 if m[:2] in ('VE','VK') else 3])+r'[\s_-]*'+re.escape(m[2 if m[:2] in ('VE','VK') else 3:])
        if re.search(r'\b'+pat+r'\b',title,re.I):
            return m
    return None


def normalize(row,provider,models):
    if not isinstance(row,dict):
        return None
    title=row.get('title')
    model=model_for(title,models)
    if not model:
        return None
    is_des=provider=='descontinho'
    source=safe_link(row.get('pageUrl') if is_des else row.get('url'),'descontinho.app' if is_des else 'cloo.be')
    if not source:
        return None
    discount=row.get('discount') if isinstance(row.get('discount'),dict) else {}
    history=row.get('price_history') if isinstance(row.get('price_history'),dict) else {}
    verified=row.get('lastReadAt') if is_des else row.get('verified_at')
    # Absence of source timestamp is preserved, never replaced with collection time.
    source_price=positive(row.get('price'))
    currency=row.get('currency') if is_des else row.get('currency','BRL')
    return {'provider':provider,'id':str(row.get('id') or source),'model':model,'title':title[:300],
            'source_url':source,'marketplace':'Shopee' if is_des else None,
            'price':source_price if currency=='BRL' else None,'currency':currency,
            'source_verified_at':verified,'retrieved_at':stamp(),'price_status':row.get('price_status'),
            'sales':row.get('sales'),'rating':row.get('rating'),
            'verified_discount_pct':discount.get('percent') if is_des and discount.get('certainty')=='verified' else None,
            'historical_difference_pct':history.get('vs_usual_pct'),
            'qualification':'indirect_candidate','availability':'unknown','luthier_status':'not_confirmed',
            'shipping':None,'coupon':None,'seller':None}


def normalize_open(row,provider,models):
    """Open-data sources: preserve source restrictions and attribution."""
    if not isinstance(row,dict):
        return None
    base=OPEN_DATA[provider]
    source=safe_link(row.get('product_url'),urlsplit(base).hostname)
    if not source or not isinstance(row.get('id'),str):
        return None
    # Mundo do Desconto does not distribute titles/prices in its API.
    # Link slug is a discovery hint, not independently verified product identity.
    title=row.get('product') if provider=='farejapreco' else urlsplit(source).path.split('/')[-1].replace('-',' ')
    model=model_for(title,models)
    if not model:
        return None
    verified=row.get('price_checked_at') or row.get('last_updated') if provider=='farejapreco' else None
    price=None
    if provider=='farejapreco' and row.get('price_status')=='published' and row.get('currency')=='BRL' and verified:
        try:
            parsed=dt.datetime.fromisoformat(verified.replace('Z','+00:00'))
            if parsed.tzinfo is None:
                parsed=parsed.replace(tzinfo=dt.timezone.utc)
            age=dt.datetime.now(dt.timezone.utc)-parsed
            if dt.timedelta(minutes=-5)<=age<=dt.timedelta(days=3):
                price=positive(row.get('price'))
        except (ValueError,TypeError,AttributeError):
            pass
    return {'provider':provider,'id':row['id'],'title':title[:300],'model':model,'source_url':source,
            'marketplace':row.get('store'),'price':price,'currency':'BRL' if price else row.get('currency'),
            'source_verified_at':verified,'retrieved_at':stamp(),'price_status':row.get('price_status'),
            'qualification':'indirect_candidate','availability':'unknown','luthier_status':'not_confirmed',
            'shipping':None,'coupon':None,'seller':None,'identity_source':'product_title' if provider=='farejapreco' else 'url_slug_hint'}


def list_rows(data):
    if isinstance(data,list):
        return [r for r in data if isinstance(r,dict)]
    if isinstance(data,dict):
        for key in ('data','ofertas','offers','results','items','produtos','products','pages','resultados'):
            if key in data and isinstance(data[key],(dict,list)):
                return list_rows(data[key])
        if ('title' in data and ('url' in data or 'pageUrl' in data)) or ('id' in data and 'product_url' in data):
            return [data]
    raise ValueError('unrecognized response structure')


def decode_rpc(response):
    response.raise_for_status()
    if 'text/event-stream' in response.headers.get('Content-Type',''):
        for line in response.text.splitlines():
            if line.startswith('data:'):
                obj=json.loads(line[5:].strip())
                if 'result' in obj or 'error' in obj:
                    return obj
        raise ValueError('no JSON-RPC response in event stream')
    return response.json()


class MCP:
    def __init__(self,session):
        self.session=session
        self.counter=0
        self.headers={'Accept':'application/json, text/event-stream','Content-Type':'application/json'}
    def rpc(self,method,params,notification=False):
        self.counter+=1
        body={'jsonrpc':'2.0','method':method,'params':params}
        if not notification:
            body['id']=self.counter
        response=self.session.post(CLOO,json=body,headers=self.headers,timeout=(8,25),allow_redirects=False)
        if response.is_redirect:
            raise ValueError('unexpected redirect')
        response.raise_for_status()
        if response.headers.get('Mcp-Session-Id'):
            self.headers['Mcp-Session-Id']=response.headers['Mcp-Session-Id']
        if notification:
            return None
        obj=decode_rpc(response)
        if obj.get('error') or obj.get('id')!=self.counter:
            raise ValueError('JSON-RPC error or mismatched response')
        return obj['result']
    def connect(self):
        result=self.rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'CollectorMonitor','version':'0.4.0'}})
        self.headers['MCP-Protocol-Version']=result['protocolVersion']
        self.rpc('notifications/initialized',{},notification=True)
    def call(self,name,args):
        result=self.rpc('tools/call',{'name':name,'arguments':args})
        if result.get('isError'):
            raise ValueError('MCP tool returned an error')
        if isinstance(result.get('structuredContent'),(dict,list)):
            return result['structuredContent']
        for part in result.get('content',[]):
            if part.get('type')=='text':
                try:
                    return json.loads(part['text'])
                except (ValueError,KeyError):
                    continue
        raise ValueError('no structured JSON result')


def error(event,exc):
    response=getattr(exc,'response',None)
    code=response.status_code if response is not None else None
    event.update(status='error',http_status=code,detail=f'{type(exc).__name__}: {str(exc)[:180]}')


def run(cfg,session=None):
    session=session or requests.Session()
    session.headers.update({'User-Agent':AGENT})
    events=[]; candidates={}
    def probe(provider,query,fn,control=False):
        event={'provider':provider,'query':query,'retrieved_at':stamp(),'control':control}
        try:
            result=fn()
            rows=list_rows(result)
            normalize_row=normalize_open if provider in OPEN_DATA else normalize
            matches=[] if control else [c for r in rows if (c:=normalize_row(r,provider,cfg['models']))]
            for c in matches:
                candidates[(provider,c['id'])]=c
            event.update(status=('control_ok' if rows else 'control_empty') if control else 'matched' if matches else 'no_matching_result',
                         returned=len(rows),matched=len(matches))
            if isinstance(result,dict):
                event['response_keys']=sorted(result.keys())[:25]
            if rows:
                event['row_keys']=sorted(rows[0].keys())[:30]
        except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError) as exc:
            error(event,exc)
        events.append(event)
        time.sleep(1)
        return event
    def des_get(path,params=None):
        response=session.get(DES+path,params=params,timeout=(8,25),allow_redirects=False)
        if response.is_redirect:
            raise ValueError('unexpected redirect')
        response.raise_for_status()
        return response.json()
    for item in cfg.get('shopee_items',[])[:2]:
        if re.fullmatch(r'\d+',item):
            probe('descontinho','item:'+item,lambda item=item:des_get('/products/'+item))
    # q is only a page filter, not full catalog search. No pagination sweep.
    probe('descontinho','violino (limited catalog page)',lambda:des_get('/products',{'q':'violino','category':'hobbies','limit':min(100,cfg.get('descontinho_limit',100))}))
    # A small positive control: check that the catalog and parser can return rows.
    probe('descontinho','control: unfiltered page',lambda:des_get('/products',{'limit':3}),control=True)
    mcp=MCP(session)
    try:
        mcp.connect()
    except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError) as exc:
        event={'provider':'cloo.be','query':'initialize','retrieved_at':stamp()}
        error(event,exc); events.append(event)
    else:
        for q in cfg.get('queries',[])[:3]:
            probe('cloo.be',q,lambda q=q:mcp.call('buscar_ofertas',{'termo':q,'limite':min(20,cfg.get('cloo_limit',10))}))
        probe('cloo.be','control: air fryer',lambda:mcp.call('buscar_ofertas',{'termo':'air fryer','limite':3}),control=True)
        probe('cloo.be','violino',lambda:mcp.call('buscar_ofertas',{'termo':'violino','limite':10}))
        # Read only a bounded number of matching offers; do not bulk harvest.
        ids=[c['id'] for c in candidates.values() if c['provider']=='cloo.be'][:min(2,cfg.get('cloo_max_details',2))]
        for item in ids:
            probe('cloo.be','detail:'+item,lambda item=item:mcp.call('fetch',{'id':item}))
    # Both interfaces document GET /api/v1/produtos. Mundo do Desconto
    # returns discovery links only; never fetch its HTML to republish withheld data.
    for provider,base in OPEN_DATA.items():
        def search(q,limit=8):
            resp=session.get(base+'/api/v1/produtos',params={'q':q,'limite':limit},
                             timeout=(8,20),allow_redirects=False)
            if resp.is_redirect:
                raise ValueError('unexpected redirect')
            resp.raise_for_status()
            return resp.json()
        # Stop on rate limiting; do not circumvent provider quotas.
        for query,control in [('Eagle VE144',False),('Eagle VE145',False),('violino',False),('iPhone 17',True)]:
            event=probe(provider,('control: ' if control else '')+query,
                        lambda q=query,c=control:search(q,3 if c else 8),control=control)
            if event.get('http_status')==429:
                break
    return {'schema':1,'experiment':'indirect','run_at':stamp(),'status':'partial' if any(e['status']=='error' for e in events) else 'ok',
            'candidates':list(candidates.values()),'events':events,
            'limitations':['No guarantee of full catalog coverage, price freshness, stock, seller identity, shipping or individual luthier setup.',
                           'Indirect candidates never enter the direct price series. Source timestamps are not retrieval timestamps.',
                           'Descontinho and cloo.be may receive affiliate commission; source links are attribution, not verified checkout links.',
                           'FarejaPreço prices are cited with original date and product_url; Mundo do Desconto is discovery only.']}


def main():
    cfg=json.loads((ROOT/'monitors/indirect_experiment.json').read_text(encoding='utf-8'))
    report=run(cfg)
    out=ROOT/'experiments'/'indirect';out.mkdir(parents=True,exist_ok=True)
    (out/'latest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (out/'history.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(report,ensure_ascii=False)+'\n')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if any(e['status']!='error' for e in report['events']) else 2


if __name__=='__main__':
    raise SystemExit(main())
