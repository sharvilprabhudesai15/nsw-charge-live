"""Export read-only, clearly separated analytics for the standalone website."""
from pathlib import Path
import hashlib,json,threading,sys
from datetime import date,datetime
import duckdb
from plotly.offline import get_plotlyjs
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.event_store import EventStore,records
from src.dashboard_analytics import history
from src.station_labels import station_label
OUT=ROOT/'website/nsw-ev-dashboard/dist'
OUT.mkdir(parents=True,exist_ok=True)
def encode(v):
    if isinstance(v,(datetime,date)):return v.isoformat()
    raise TypeError(type(v).__name__)
def clean(snapshot):
    snapshot.pop('runs',None)
    for s in snapshot['stations']:s['station_name']=station_label(s)
    return snapshot
datasets=[]
for filename,title,description in [
    ('connector_demo_snapshot.json','Paused MQTT demonstration','687 genuinely received one-minute MQTT events; saved paused state with active connector readings.'),
    ('combined_snapshot.json','Completed MQTT network replay','1,257 genuinely received one-minute MQTT events, 24 completed sessions at 12 sites; 430 locations with price state.')]:
    s=clean(json.loads((ROOT/'validation'/filename).read_text()))
    analytics=json.loads((ROOT/'validation/combined_analytics.json').read_text()) if filename=='combined_snapshot.json' else {'hourly':[],'top_stations':[],'deliveries':[]}
    datasets.append({'key':'paused' if filename.startswith('connector') else 'network','title':title,'description':description,'transport':'mqtt','snapshot':s,'analytics':analytics})
with duckdb.connect(str(ROOT/'database/aemo_cache_demo.duckdb'),read_only=True) as c:
    c.execute("SET TimeZone='UTC'")
    adapter=EventStore.__new__(EventStore);adapter.con=c;adapter.lock=threading.RLock()
    s=clean(adapter.snapshot('offline-cache-20260915'))
    analytics=history(c,s['run_id'])
    analytics['sessions']=records(c,'SELECT * FROM session_history WHERE run_id=? ORDER BY started_at,session_id',[s['run_id']])
    analytics['duration_by_type']=records(c,'''SELECT m.site_type,count(*) sessions,avg(h.charge_minutes) charging,
        avg(h.connected_minutes) connected,avg(h.energy_kwh) energy FROM session_history h
        JOIN charger_master m USING(station_id) WHERE run_id=? GROUP BY m.site_type ORDER BY m.site_type''',[s['run_id']])
    datasets.append({'key':'offline','title':'Full dataset validation','description':'137,031 one-minute events persisted offline for all 4,064 sessions. This is SQL validation, not a full MQTT replay.','transport':'offline','snapshot':s,'analytics':analytics})
with duckdb.connect(str(ROOT/'database/aemo_cache_mqtt.duckdb'),read_only=True) as c:
    c.execute("SET TimeZone='UTC'")
    adapter=EventStore.__new__(EventStore);adapter.con=c;adapter.lock=threading.RLock()
    s=clean(adapter.snapshot('rubric-capture-01'))
    a=history(c,s['run_id'])
    a['delivery_status']=records(c,'SELECT status,count(*) n FROM received_delivery WHERE run_id=? GROUP BY status ORDER BY status',[s['run_id']])
    datasets.append({'key':'detail','title':'MQTT duplicate delivery test','description':'464 unique received events, 929 deliveries and 14 completed sessions. Duplicate copies do not increase totals.','transport':'mqtt','snapshot':s,'analytics':a})
events=[]
with (ROOT/'data/aemo_20260915/event_stream.jsonl').open() as f:
    seen=set()
    for line in f:
        e=json.loads(line)
        if e['event_type'] not in seen:events.append(e);seen.add(e['event_type'])
        if len(seen)==4:break
payload={'generated_on':'2026-10-30','mode':'saved-evidence','datasets':datasets,'event_examples':events,
    'source_note':'Synthetic usage and tariffs at real Assignment 1 locations. Bundled datasets are saved replay evidence. Live mode separately polls the local subscriber API every five seconds. Display timezone: Australia/Sydney. Meter interval: one minute.'}
raw=json.dumps(payload,default=encode,separators=(',',':'),allow_nan=False)
(OUT/'data.json').write_text(raw)
(OUT/'data.js').write_text('window.EV_DATA='+raw+';\n')
(OUT/'plotly.min.js').write_text(get_plotlyjs())
manifest={'source_hashes':{n:hashlib.sha256((ROOT/'validation'/n).read_bytes()).hexdigest() for n in ['connector_demo_snapshot.json','combined_snapshot.json','combined_analytics.json']},
    'website_data_sha256':hashlib.sha256(raw.encode()).hexdigest(),'datasets':[{'key':d['key'],'run_id':d['snapshot']['run_id'],'transport':d['transport'],'events':d['snapshot']['metrics']['unique_events']} for d in datasets]}
(ROOT/'validation/website_data_provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Exported four isolated saved datasets; canonical and received totals remain separate.')
