"""Ordered canonical messages from supplied-generator CSVs; all application timestamps UTC."""
from __future__ import annotations
import csv, hashlib, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
EVENT_TYPES=('price_update','meter','session_end','session_start')
PRIORITY={n:i for i,n in enumerate(EVENT_TYPES)}
AEST=timezone(timedelta(hours=10))

def utc(value):
    d=datetime.fromisoformat(value.replace('Z','+00:00'))
    if d.tzinfo is None: d=d.replace(tzinfo=AEST)
    return d.astimezone(timezone.utc).isoformat()

def _float(r,k): return None if r.get(k) in (None,'') else float(r[k])
def _id(payload): return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:32]
def _message(kind,ts,station,body):
    p={'schema_version':2,'event_type':kind,'event_ts':utc(ts),'station_id':station,**body}
    p['event_id']=_id(p); return p

def sort_key(e):
    # Half-open occupancy: end releases connector before a new start at same timestamp.
    # Final meter precedes end even at zero idle; end releases capacity before new start.
    return (datetime.fromisoformat(e['event_ts']),PRIORITY[e['event_type']],e['station_id'],e.get('connector_id',0),e['event_id'])

def read_events(data_dir:Path) -> Iterator[dict]:
    events=[]; prices={}
    with (data_dir/'prices_hourly.csv').open(newline='') as f:
        rows=sorted(csv.DictReader(f),key=lambda r:(utc(r['ts']),r['station_id']))
    for r in rows:
        station=r['station_id']; price=float(r['price_per_kwh'])
        if prices.get(station)==price: continue
        prices[station]=price
        events.append(_message('price_update',r['ts'],station,{'price_per_kwh':price,'wholesale_per_kwh':_float(r,'wholesale_per_kwh')}))
    with (data_dir/'sessions.csv').open(newline='') as f:
        for r in csv.DictReader(f):
            common={'session_id':r['session_id'],'connector_id':int(r['connector_id']),'vehicle_model':r['vehicle_model'],'price_per_kwh':_float(r,'price_per_kwh')}
            events.append(_message('session_start',r['start_ts'],r['station_id'],common))
            events.append(_message('session_end',r['end_ts'],r['station_id'],{**common,
                'start_ts':utc(r['start_ts']),'charge_end_ts':utc(r['charge_end_ts']),
                **{k:_float(r,k) for k in ['charge_minutes','energy_kwh','avg_kw','peak_kw','cost_aud']}}))
    with (data_dir/'session_metering.csv').open(newline='') as f:
        for r in csv.DictReader(f):
            events.append(_message('meter',r['ts'],r['station_id'],{'session_id':r['session_id'],'connector_id':int(r['connector_id']),
                **{k:_float(r,k) for k in ['voltage_v','current_a','power_kw','energy_kwh','soc_pct']}}))
    yield from sorted(events,key=sort_key)

def write_jsonl(data_dir,output):
    output.parent.mkdir(parents=True,exist_ok=True); counts={k:0 for k in EVENT_TYPES}
    with output.open('w') as f:
        for e in read_events(data_dir): f.write(json.dumps(e,separators=(',',':'))+'\n'); counts[e['event_type']]+=1
    with (data_dir/'prices_hourly.csv').open() as f: raw=sum(1 for _ in csv.DictReader(f))
    n=sum(counts.values()); manifest={'events':n,'counts':counts,'unchanged_prices_suppressed':raw-counts['price_update'],
        'minimum_replay_seconds':max(0,n-1)*.1,'minimum_replay_hours':max(0,n-1)*.1/3600,
        'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'equal_time_order':EVENT_TYPES}
    output.with_suffix('.manifest.json').write_text(json.dumps(manifest,indent=2)); print(json.dumps(manifest,indent=2)); return n
