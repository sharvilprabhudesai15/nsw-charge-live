"""Verify a completed real-MQTT run through the owner API; no competing DB connection."""
import argparse,json,time
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from src.settings import Settings,load_env_file
from src.publisher import iter_file

def run_metadata(snapshot,run_id):
    run=next((r for r in snapshot['runs'] if r['run_id']==run_id),None)
    if run is None:
        raise RuntimeError(f"Run '{run_id}' has not been received. Start the subscriber, wait for READY, "
                           'then run the publisher successfully before validating.')
    return run

def require_ready(health):
    if not (health.get('ready') and health.get('connected')):
        raise RuntimeError('Subscriber is not connected/subscribed to MQTT. Restart the subscriber after '
                           f"configuration/code changes and wait for READY. Status: {health}")

def wait_for_snapshot(api_url,run_id,expected_events,minimum_deliveries=0,timeout=30):
    """Wait for unique facts AND duplicate delivery records to reach their targets."""
    required_deliveries=max(minimum_deliveries,expected_events)
    deadline=time.perf_counter()+timeout
    while True:
        with urlopen(api_url+'/snapshot?'+urlencode({'run_id':run_id}),timeout=15) as r:
            snapshot=json.load(r)
        m=snapshot['metrics']
        if m['unique_events']>=expected_events and m['deliveries']>=required_deliveries:
            return snapshot
        if time.perf_counter()>=deadline:
            raise RuntimeError(f"Timed out waiting for run '{run_id}': "
                               f"unique events {m['unique_events']}/{expected_events}, "
                               f"deliveries {m['deliveries']}/{required_deliveries}. "
                               'The subscriber may still be draining queued deliveries; inspect its status/logs.')
        time.sleep(.25)

def main():
    load_env_file();s=Settings();p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-id',required=True);p.add_argument('--events',type=Path,default=s.generated_dir/'demo_events.jsonl');p.add_argument('--output',type=Path,default=Path('validation/live_validation.json'));p.add_argument('--minimum-deliveries',type=int,default=0);a=p.parse_args()
    with urlopen(s.api_url+'/health',timeout=5) as r: require_ready(json.load(r))
    events=list(iter_file(a.events));expected=Counter(e['event_type'] for e in events)
    snapshot=wait_for_snapshot(s.api_url,a.run_id,len(events),a.minimum_deliveries)
    run=run_metadata(snapshot,a.run_id);assert run['transport']=='mqtt','offline is not MQTT'
    assert snapshot['metrics']['unique_events']==len(events),'missing/extra unique events'
    assert snapshot['event_counts']==dict(expected),'event-type counts differ'
    ends=[e for e in events if e['event_type']=='session_end'];m=snapshot['metrics']
    assert m['completed_sessions']==len(ends)
    assert abs(m['completed_energy_kwh']-sum(e['energy_kwh'] for e in ends))<1e-6
    assert abs(m['simulated_revenue_aud']-sum(e['cost_aud'] for e in ends))<1e-6
    assert m['deliveries']>=max(a.minimum_deliveries,len(events)), 'raw delivery target not reached'
    assert m['invalid_deliveries']==0
    log=a.events.parent/f'publish_{a.run_id}.jsonl';timings=list(iter_file(log))
    intervals=[(b['perf_counter_ns']-aa['perf_counter_ns'])/1_000_000_000 for aa,b in zip(timings,timings[1:])]
    assert all(i>=.1 for i in intervals),'application publish pacing below 0.1 seconds'
    result={'status':'passed','run_id':a.run_id,'metrics':m,'event_counts':snapshot['event_counts'],'minimum_observed_publish_interval':min(intervals) if intervals else None,'scope':'real MQTT persistence, event types, analytics and application publication log; browser behaviour requires visual checks'}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':
    try:main()
    except (RuntimeError,AssertionError,OSError,ValueError) as error:
        raise SystemExit(f'Validation failed: {error}') from None
