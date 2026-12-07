"""One serialized database owner; projections derive deterministically from unique received events."""
from __future__ import annotations
import csv, json, math, shutil, threading, uuid
from datetime import datetime, timezone
from pathlib import Path
import duckdb
from src.settings import ROOT
from src.event_stream import EVENT_TYPES, _id

def records(c,sql,params=None):
    result=c.execute(sql,params or []); names=[d[0] for d in result.description]
    return [dict(zip(names,row)) for row in result.fetchall()]

def initialise_database(database:Path, source_database:Path, stations_csv:Path):
    """Copy A1 once; subsequent starts only apply non-destructive DDL and stable metadata."""
    if not source_database.exists(): raise FileNotFoundError(source_database)
    database.parent.mkdir(parents=True,exist_ok=True)
    if not database.exists(): shutil.copy2(source_database,database)
    with duckdb.connect(str(database)) as c:
        tables={r[0] for r in c.execute('SHOW TABLES').fetchall()}
        if 'stream_event' in tables and 'replay_run' not in tables:
            raise RuntimeError('Legacy A2 schema: run python -m src.migrate once; baseline must be preserved')
        c.execute((ROOT/'database/schema.sql').read_text())
        with (stations_csv.parent/'station_mapping.csv').open() as f:
            for r in csv.DictReader(f):
                values=[r[k] for k in ['station_id','source_location_id','name','address','postcode','lat','lon','sa4_code','sa4_name','operator','plug_types','connectors','max_kw','site_type']]
                exists=c.execute('SELECT number_of_plugs,max_rating_kw FROM charger_master WHERE station_id=?',[r['station_id']]).fetchone()
                if exists and exists!=(int(r['connectors']),float(r['max_kw'])):
                    raise ValueError('Mapping changed; use a new database to preserve prior run capacities')
                c.execute('INSERT INTO charger_master VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING',values)
        with (stations_csv.parent/'station_source_records.csv').open() as f:
            for r in csv.DictReader(f):
                c.execute('INSERT INTO station_source_record VALUES (?,?) ON CONFLICT DO NOTHING',[r['station_id'],r['charger_record_id']])
        c.execute('CHECKPOINT')

def timestamp(value):
    if not isinstance(value,str): raise ValueError('timestamp must be ISO string with UTC offset')
    d=datetime.fromisoformat(value.replace('Z','+00:00'))
    if d.tzinfo is None: raise ValueError('naive event timestamp is forbidden (use event export UTC)')
    return d.astimezone(timezone.utc)

class EventStore:
    """Only subscriber service should own a persistent connection during live operation."""
    def __init__(self,path:Path):
        self.path=path; self.lock=threading.RLock(); self.con=duckdb.connect(str(path))
        self.con.execute("SET TimeZone='UTC'")
    def close(self):
        with self.lock: self.con.execute('CHECKPOINT'); self.con.close()
    def register_run(self,run_id,dataset_sha256,transport,description=''):
        old=self.con.execute('SELECT dataset_sha256,transport FROM replay_run WHERE run_id=?',[run_id]).fetchone()
        if old and old!=(dataset_sha256,transport): raise ValueError('run_id already belongs to a different dataset or transport; choose new run-id')
        self.con.execute('INSERT INTO replay_run(run_id,dataset_sha256,transport,description) VALUES (?,?,?,?) ON CONFLICT DO NOTHING',[run_id,dataset_sha256,transport,description])
    def _validate(self,e,topic,retained,transport):
        if retained: raise ValueError('retained replay event rejected; clear broker retained topics')
        if not isinstance(e,dict): raise ValueError('payload must be JSON object')
        required={'schema_version','event_id','event_type','event_ts','station_id','run_id','dataset_sha256'}
        if not required<=e.keys(): raise ValueError('missing fields: '+str(sorted(required-e.keys())))
        if e['schema_version']!=2 or e['event_type'] not in EVENT_TYPES: raise ValueError('unsupported event schema/type')
        if not all(isinstance(e[k],str) and e[k] for k in ['event_id','station_id','run_id','dataset_sha256']): raise ValueError('identifiers must be nonempty strings')
        if len(e['run_id'])>128 or len(e['dataset_sha256'])!=64: raise ValueError('invalid run identifier or dataset hash')
        if topic.rsplit('/',1)[-1]!=e['event_type']: raise ValueError('topic/payload type mismatch')
        base={k:v for k,v in e.items() if k not in {'event_id','run_id','dataset_sha256','published_at'}}
        if _id(base)!=e['event_id']: raise ValueError('event_id does not match immutable event content')
        timestamp(e['event_ts'])
        if 'published_at' in e: timestamp(e['published_at'])
        if transport=='mqtt' and 'published_at' not in e: raise ValueError('MQTT event requires publication timestamp')
        master=self.con.execute('SELECT number_of_plugs,max_rating_kw FROM charger_master WHERE station_id=?',[e['station_id']]).fetchone()
        if not master: raise ValueError('unknown/unmapped station')
        kind=e['event_type']
        fields={'price_update':['price_per_kwh','wholesale_per_kwh'],
                'session_start':['price_per_kwh'],
                'meter':['voltage_v','current_a','power_kw','energy_kwh','soc_pct'],
                'session_end':['price_per_kwh','charge_minutes','energy_kwh','avg_kw','peak_kw','cost_aud']}[kind]
        for key in fields:
            v=e.get(key)
            if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v): raise ValueError(f'invalid numeric field {key}')
            if key!='wholesale_per_kwh' and v<0: raise ValueError(f'negative {key}')
        if kind!='price_update':
            conn=e.get('connector_id'); sid=e.get('session_id')
            if isinstance(conn,bool) or not isinstance(conn,int) or not 1<=conn<=master[0]: raise ValueError('connector exceeds mapped simulated capacity')
            if not isinstance(sid,str) or not sid: raise ValueError('missing session_id')
            old=self.con.execute('SELECT station_id,connector_id FROM stream_event WHERE run_id=? AND session_id=? LIMIT 1',[e['run_id'],sid]).fetchone()
            if old and old!=(e['station_id'],conn): raise ValueError('session identity reused for different station/connector')
        if kind=='meter' and (e['soc_pct']>100 or e['power_kw']>master[1]+.011): raise ValueError('meter outside physical model bounds')
        if kind=='session_end':
            start,charge,end=timestamp(e['start_ts']),timestamp(e['charge_end_ts']),timestamp(e['event_ts'])
            if not start<charge<=end: raise ValueError('invalid lifecycle timestamps')
            if abs((charge-start).total_seconds()/60-e['charge_minutes'])>.11: raise ValueError('charging duration mismatch')
    def ingest(self,raw,topic,retained=False,transport='mqtt'):
        """Every delivery persisted. Return accepted/duplicate/invalid; never silently discard errors."""
        received=datetime.now(timezone.utc); delivery=str(uuid.uuid4()); e={}; status='invalid'; error=None
        if isinstance(raw,bytes): raw=raw.decode('utf-8',errors='replace')
        if isinstance(raw,dict): raw=json.dumps(raw,separators=(',',':'))
        with self.lock:
            c=self.con; c.execute('BEGIN')
            try:
                try:
                    e=json.loads(raw); self._validate(e,topic,retained,transport)
                    self.register_run(e['run_id'],e['dataset_sha256'],transport)
                    old=c.execute('SELECT 1 FROM stream_event WHERE run_id=? AND event_id=?',[e['run_id'],e['event_id']]).fetchone()
                    status='duplicate' if old else 'accepted'
                    if not old:
                        c.execute('INSERT INTO stream_event VALUES (?,?,?,?,?,?,?,?,?,?,?::JSON)',[
                            e['run_id'],e['event_id'],timestamp(e['event_ts']),timestamp(e['published_at']) if 'published_at' in e else None,
                            received,e['event_type'],e['station_id'],e.get('connector_id'),e.get('session_id'),topic,raw])
                except (ValueError,TypeError,KeyError,OverflowError) as ex: error=str(ex)
                if not isinstance(e,dict): e={}
                c.execute('INSERT INTO received_delivery VALUES (?,?,?,?,?,?,?,?,?)',[delivery,received,topic,raw,
                    e.get('run_id') if isinstance(e.get('run_id'),str) else None,e.get('event_id') if isinstance(e.get('event_id'),str) else None,
                    retained,status,error])
                c.execute('COMMIT')
                return status
            except Exception:
                c.execute('ROLLBACK'); raise
    def snapshot(self,run_id=None):
        with self.lock:
            c=self.con
            runs=records(c,'SELECT * FROM replay_run ORDER BY created_at DESC,run_id')
            if run_id is None: run_id=runs[0]['run_id'] if runs else ''
            stations=records(c,'''SELECT m.*,p.price_per_kwh,p.effective_ts,coalesce(a.occupied,0) occupied,
                coalesce(h.completed_sessions,0) station_completed_sessions,
                coalesce(h.energy_kwh,0) station_completed_energy_kwh,
                coalesce(h.revenue_aud,0) station_revenue_aud,
                EXISTS (SELECT 1 FROM stream_event e WHERE e.run_id=? AND e.station_id=m.station_id) received_event
                FROM charger_master m LEFT JOIN price_state p ON m.station_id=p.station_id AND p.run_id=?
                LEFT JOIN (SELECT station_id,count(DISTINCT connector_id) occupied FROM active_session WHERE run_id=? GROUP BY station_id) a
                ON a.station_id=m.station_id
                LEFT JOIN (SELECT station_id,count(*) completed_sessions,sum(energy_kwh) energy_kwh,
                    sum(cost_aud) revenue_aud FROM session_history WHERE run_id=? GROUP BY station_id) h
                ON h.station_id=m.station_id ORDER BY m.station_id''',[run_id,run_id,run_id,run_id])
            metrics=records(c,'''SELECT
                (SELECT count(*) FROM active_session WHERE run_id=?) active_sessions,
                (SELECT count(*) FROM session_history WHERE run_id=?) completed_sessions,
                (SELECT coalesce(sum(energy_kwh),0) FROM session_history WHERE run_id=?) completed_energy_kwh,
                (SELECT coalesce(sum(cost_aud),0) FROM session_history WHERE run_id=?) simulated_revenue_aud,
                (SELECT coalesce(avg(charge_minutes),0) FROM session_history WHERE run_id=?) mean_charging_minutes,
                (SELECT coalesce(avg(connected_minutes),0) FROM session_history WHERE run_id=?) mean_connected_minutes,
                (SELECT count(*) FROM stream_event WHERE run_id=?) unique_events,
                (SELECT count(*) FROM received_delivery WHERE run_id=?) deliveries,
                (SELECT count(*) FROM received_delivery WHERE run_id=? AND status='invalid') invalid_deliveries,
                (SELECT max(event_ts) FROM stream_event WHERE run_id=?) last_event_ts,
                (SELECT max(received_at) FROM received_delivery WHERE run_id=?) last_receipt_ts''',[run_id]*11)[0]
            from src.dashboard_analytics import station_prices
            prices=station_prices(c,run_id)
            for station in stations:
                station.update(prices.get(station['station_id'],{'price_event_count':0,'min_price':None,'max_price':None,'price_history':[]}))
            active=records(c,'SELECT * FROM active_session WHERE run_id=? ORDER BY station_id,connector_id,session_id',[run_id])
            current_prices=[s['price_per_kwh'] for s in stations if s['price_per_kwh'] is not None]
            metrics.update(average_current_price=sum(current_prices)/len(current_prices) if current_prices else None,
                reporting_stations=sum(bool(s['received_event']) for s in stations),
                occupied_connectors=sum(s['occupied'] for s in stations),
                reporting_connectors=sum(s['number_of_plugs'] for s in stations if s['received_event']),
                in_progress_energy_kwh=sum(a['latest_energy_kwh'] or 0 for a in active))
            # One bounded query supplies popup curves, avoiding one API call per marker.
            points=records(c,'''SELECT * FROM meter_reading m WHERE run_id=? AND EXISTS
                (SELECT 1 FROM active_session a WHERE a.run_id=m.run_id AND a.session_id=m.session_id)
                QUALIFY row_number() OVER(PARTITION BY session_id ORDER BY measured_at DESC,event_id DESC)<=60
                ORDER BY session_id,measured_at,event_id''',[run_id])
            active_curves={}
            for point in points: active_curves.setdefault(point['session_id'],[]).append(point)
            recent=records(c,'''SELECT h.*,c.station_name FROM session_history h JOIN charger_master c USING(station_id)
                WHERE h.run_id=? ORDER BY ended_at DESC LIMIT 30''',[run_id])
            sa4=records(c,'SELECT * FROM usage_by_sa4 WHERE run_id=? ORDER BY energy_kwh DESC',[run_id])
            event_counts={r['event_type']:r['n'] for r in records(c,'SELECT event_type,count(*) n FROM stream_event WHERE run_id=? GROUP BY event_type',[run_id])}
            return {'run_id':run_id,'runs':runs,'stations':stations,'metrics':metrics,'active':active,'active_curves':active_curves,'recent':recent,'sa4':sa4,'event_counts':event_counts}
    def curve(self,run_id,session_id):
        with self.lock: return records(self.con,'SELECT * FROM meter_reading WHERE run_id=? AND session_id=? ORDER BY measured_at,event_id',[run_id,session_id])
    def station_sessions(self,run_id,station_id):
        with self.lock:
            return records(self.con,'''SELECT * FROM session_history WHERE run_id=? AND station_id=?
                ORDER BY ended_at DESC,session_id LIMIT 30''',[run_id,station_id])
    def analytics(self,run_id):
        from src.dashboard_analytics import history
        with self.lock: return history(self.con,run_id)

def ingest_event(database,event,topic):
    s=EventStore(database)
    try: return s.ingest(event,topic,transport='offline')=='accepted'
    finally: s.close()
