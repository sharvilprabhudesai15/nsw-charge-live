"""Executable data/SQL integrity checks, with explicit provenance and blocked live checks."""
import argparse,csv,json
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
from src.event_stream import read_events,sort_key,_id
from src.event_store import EventStore
from src.settings import Settings

def rows(path):
    with path.open(newline='') as f:return list(csv.DictReader(f))
def validate_data(data_dir,database=None,run_id=None):
    checks={};stations=rows(data_dir/'stations.csv');mapping=rows(data_dir/'station_mapping.csv');st={r['station_id']:r for r in stations}
    sessions=rows(data_dir/'sessions.csv');meters=rows(data_dir/'session_metering.csv');prices=rows(data_dir/'prices_hourly.csv')
    assert len(st)==len(stations)==len(mapping);checks['station_uniqueness']=True
    sid={s['session_id']:s for s in sessions};assert len(sid)==len(sessions);checks['unique_session_ids']=True
    occupied=defaultdict(list)
    for s in sessions:
        assert s['station_id'] in st and 1<=int(s['connector_id'])<=int(st[s['station_id']]['connectors'])
        start,charge,end=[datetime.fromisoformat(s[k]) for k in ['start_ts','charge_end_ts','end_ts']];assert start<charge<=end
        assert abs((charge-start).total_seconds()/60-float(s['charge_minutes']))<.11
        assert abs(float(s['avg_kw'])*float(s['charge_minutes'])/60-float(s['energy_kwh']))<.25
        assert abs(float(s['energy_kwh'])*float(s['price_per_kwh'])-float(s['cost_aud']))<.02
        occupied[s['station_id'],s['connector_id']].append((start,end))
    for intervals in occupied.values():
        ordered=sorted(intervals);assert all(a[1]<=b[0] for a,b in zip(ordered,ordered[1:]))
    checks['lifecycle_capacity_no_overlapping_connected_sessions']=True;prior={}
    for m in meters:
        s=sid[m['session_id']];assert (m['station_id'],m['connector_id'])==(s['station_id'],s['connector_id'])
        t=datetime.fromisoformat(m['ts']);assert datetime.fromisoformat(s['start_ts'])<t<=datetime.fromisoformat(s['charge_end_ts'])
        energy=float(m['energy_kwh']);assert 0<=energy<=float(s['energy_kwh'])+.006
        assert 0<=float(m['power_kw'])<=float(st[m['station_id']]['max_kw'])+.011
        assert abs(float(m['power_kw'])-float(m['voltage_v'])*float(m['current_a'])/1000)<.15
        assert 0<=float(m['soc_pct'])<=100
        if m['session_id'] in prior:
            last=prior[m['session_id']];assert t>last[0] and energy>=last[1] and float(m['soc_pct'])>=last[2]
        prior[m['session_id']]=(t,energy,float(m['soc_pct']))
    checks['meter_references_energy_physics_and_soc']=True
    manifest=json.loads((data_dir/'generation_manifest.json').read_text())
    step=int(manifest['meter_every_minutes']);grouped=defaultdict(list)
    for m in meters:grouped[m['session_id']].append(datetime.fromisoformat(m['ts']))
    for session in sessions:
        observed=sorted(grouped[session['session_id']]);start=datetime.fromisoformat(session['start_ts'])
        assert len(observed)==int(float(session['charge_minutes']))//step
        if observed:
            assert (observed[0]-start).total_seconds()==step*60
            assert all((b-a).total_seconds()==step*60 for a,b in zip(observed,observed[1:]))
    checks['meter_sampling_interval_matches_generation_manifest']=True
    events=list(read_events(data_dir));assert events==sorted(events,key=sort_key)
    assert len({e['event_id'] for e in events})==len(events)
    assert all(e['event_id']==_id({k:v for k,v in e.items() if k!='event_id'}) for e in events)
    counts=Counter(e['event_type'] for e in events)
    assert counts['session_start']==counts['session_end']==len(sessions) and counts['meter']==len(meters)
    last={}
    for e in events:
        if e['event_type']=='price_update':assert last.get(e['station_id'])!=e['price_per_kwh'];last[e['station_id']]=e['price_per_kwh']
    checks['four_types_stable_ids_order_and_price_suppression']=True
    if database:
        store=EventStore(database)
        try:
            c=store.con
            assert c.execute('SELECT count(*) FROM charger_master m JOIN charger_location l ON m.source_location_id=l.location_id WHERE m.latitude<>l.latitude OR m.longitude<>l.longitude OR m.station_id<>l.location_id').fetchone()[0]==0
            checks['a1_exact_location_mapping']=True
            assert c.execute("SELECT count(*) FROM station_source_record s JOIN charger_characteristic c USING(charger_record_id) WHERE c.charger_type<>'DC'").fetchone()[0]==0
            checks['no_upcoming_or_ac_source_records']=True
            if run_id:
                snap=store.snapshot(run_id);metrics=snap['metrics']
                direct=c.execute('SELECT count(*),coalesce(sum(energy_kwh),0),coalesce(sum(cost_aud),0) FROM session_history WHERE run_id=?',[run_id]).fetchone()
                assert direct[0]==metrics['completed_sessions'] and abs(direct[1]-metrics['completed_energy_kwh'])<1e-8 and abs(direct[2]-metrics['simulated_revenue_aud'])<1e-8
                assert c.execute('SELECT count(*) FROM connector_occupancy WHERE run_id=? AND active_sessions>1',[run_id]).fetchone()[0]==0
                checks['dashboard_metrics_equal_direct_sql_and_occupancy_valid']=True;checks['observed_run_metrics']=metrics
        finally:store.close()
    return {'checks':checks,'csv_rows':{'stations':len(stations),'prices':len(prices),'sessions':len(sessions),'meters':len(meters)},'events':len(events),'event_counts':dict(counts),'minimum_replay_seconds':(len(events)-1)*.1,
        'wholesale':json.loads((data_dir/'aemo_cache/wholesale_manifest.json').read_text()),
        'not_verified_here':['clean dependency installation','real broker MQTT delivery and pacing','browser marker updates and chart growth','map/session state preservation','genuine running-dashboard screenshots']}
if __name__=='__main__':
    s=Settings();p=argparse.ArgumentParser(description=__doc__);p.add_argument('--data-dir',type=Path,default=s.generated_dir);p.add_argument('--database',type=Path,default=s.database_path);p.add_argument('--run-id');p.add_argument('--output',type=Path,default=Path('validation/data_validation.json'))
    a=p.parse_args();result=validate_data(a.data_dir,a.database,a.run_id);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2,default=str));print(json.dumps(result,indent=2,default=str))
