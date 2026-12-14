"""Monitor freshness checks. Never re-label an old observation as current."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def check(root, monitor, timezone, now=None):
    zone = ZoneInfo(timezone)
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(zone)
    today = now.date()
    deadline = dt.datetime.combine(today, dt.time.fromisoformat(monitor['due']), zone) + dt.timedelta(minutes=monitor.get('grace_minutes',60))
    record = {'monitor':monitor['id'], 'name':monitor.get('name',monitor['id']),
              'date':today.isoformat(), 'deadline':deadline.isoformat(), 'run_at':None,
              'state':'missing', 'usable_today':False}
    try:
        data = json.loads((root/'data'/monitor['id']/'latest.json').read_text(encoding='utf-8'))
        if data.get('monitor') != monitor['id']:
            raise ValueError('monitor mismatch')
        stamp = dt.datetime.fromisoformat(data['run_at'].replace('Z','+00:00'))
        if stamp.tzinfo is None:
            raise ValueError('timestamp without timezone')
        local_stamp = stamp.astimezone(zone)
        if data.get('date') != local_stamp.date().isoformat() or stamp > now + dt.timedelta(minutes=2):
            raise ValueError('inconsistent or future timestamp')
        rows = data.get('observations',[])
        if not isinstance(rows,list):
            raise ValueError('invalid observations')
        record.update(run_at=data['run_at'],collection_status=data.get('status'),observations=len(rows))
        prices = sum(isinstance(r.get('data',{}).get('price'),(int,float))
                     and not isinstance(r['data']['price'],bool) and 0 < r['data']['price'] < float('inf') for r in rows)
        record['prices'] = prices
        if local_stamp.date() != today:
            record['state'] = 'stale'
        elif data.get('status') not in ('ok','partial') or not rows or (monitor.get('require_price') and not prices):
            record['state'] = 'failed'
        else:
            record.update(state='partial' if data['status']=='partial' else 'ok',usable_today=True)
    except FileNotFoundError:
        pass
    except (ValueError,KeyError,TypeError,AttributeError,OSError) as exc:
        record.update(state='invalid',detail=str(exc)[:200])
    record['overdue'] = not record['usable_today'] and now >= deadline
    return record


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--monitor')
    parser.add_argument('--matrix',action='store_true')
    parser.add_argument('--audit',action='store_true')
    args=parser.parse_args()
    cfg=json.loads((ROOT/'monitors/schedule.json').read_text(encoding='utf-8'))
    if args.matrix:
        print(json.dumps({'monitor':[m['id'] for m in cfg['monitors']]}))
        return 0
    monitors=[m for m in cfg['monitors'] if not args.monitor or m['id']==args.monitor]
    if not monitors:
        parser.error('monitor not registered')
    report=[check(ROOT,m,cfg['timezone']) for m in monitors]
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if args.audit:
        summary=['## Collector: verificação de saúde','',
                 '| Monitor | Estado | Última coleta | Vencido |','|---|---|---|---|']
        for r in report:
            summary.append(f"| {r['name']} | {r['state']} | {r['run_at'] or '—'} | {'sim' if r['overdue'] else 'não'} |")
        if os.getenv('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:
                f.write('\n'.join(summary)+'\n')
        return 1 if any(r['overdue'] for r in report) else 0
    return 0 if all(r['usable_today'] for r in report) else 1


if __name__=='__main__':
    raise SystemExit(main())
