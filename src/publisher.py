"""Bounded/resumable MQTT replay with global >=0.1-second pacing and readiness checks."""
from __future__ import annotations
import argparse, hashlib, json, math, threading, time, uuid
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import urlopen
from src.settings import Settings,load_env_file
from src.event_stream import write_jsonl,sort_key

def validate_delay(delay):
    if not math.isfinite(delay) or delay<.1: raise ValueError('delay must be finite and >= 0.1 seconds; accelerated modes below this are forbidden')

def wait_ready(settings,timeout=20):
    deadline=time.perf_counter()+timeout; error=''
    while time.perf_counter()<deadline:
        try:
            with urlopen(settings.api_url+'/health',timeout=2) as r: h=json.load(r)
            if h['ready'] and h['connected']: return
            error=str(h)
        except Exception as e: error=str(e)
        time.sleep(.25)
    raise RuntimeError('Subscriber is not ready (start broker, then subscriber): '+error)

def iter_file(path):
    with path.open() as f:
        for line in f:
            if line.strip(): yield json.loads(line)

def check_file(path):
    previous=None; n=0
    for e in iter_file(path):
        key=sort_key(e)
        if previous and key<previous: raise ValueError('Input is not globally event-time ordered')
        previous=key; n+=1
    return n

def publish(path,settings,run_id,delay=.1,limit=None,start_index=0,log_path=None):
    validate_delay(delay)
    if limit is not None and limit<1 or start_index<0: raise ValueError('limit must be positive; start-index must be nonnegative')
    count=check_file(path); digest=hashlib.sha256(path.read_bytes()).hexdigest()
    expected=max(0,min(count-start_index,limit or count)); print(f'{expected} events; at least {max(0,expected-1)*delay:.1f}s; run={run_id}',flush=True)
    if expected==0: return 0
    wait_ready(settings)
    import paho.mqtt.client as mqtt
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='group04-pub-'+uuid.uuid4().hex[:10])
    if settings.username: client.username_pw_set(settings.username,settings.password)
    if settings.tls: client.tls_set()
    client.reconnect_delay_set(1,15); ready=threading.Event()
    def connected(_c,_u,_f,reason,_p):
        if reason==0: ready.set()
    def disconnected(_c,_u,_f,_r,_p): ready.clear()
    client.on_connect=connected; client.on_disconnect=disconnected
    client.connect(settings.broker_host,settings.broker_port,60,bind_address=settings.mqtt_bind_address)
    client.loop_start(); sent=0; previous=None
    log_path=log_path or path.parent/f'publish_{run_id}.jsonl'
    try:
        if not ready.wait(15): raise RuntimeError('Publisher CONNACK timeout; check credentials and broker')
        # A rapid resume is a new process, but its first call must also respect
        # the previous invocation's last publication. Read only the log tail.
        if log_path.exists() and log_path.stat().st_size:
            with log_path.open('rb') as old_log:
                old_log.seek(max(0,log_path.stat().st_size-8192))
                last=json.loads(old_log.read().splitlines()[-1])
            last_return=last.get('publish_return_perf_counter_ns')
            now=time.perf_counter_ns()
            if last.get('clock')=='perf_counter_ns' and isinstance(last_return,int) and 0<=now-last_return<math.ceil(delay*1_000_000_000):
                previous=last_return
        with log_path.open('a') as log:
            for index,e in enumerate(iter_file(path)):
                if index<start_index: continue
                if not ready.wait(30): raise RuntimeError('MQTT reconnect timeout; resume with same run-id/start-index')
                # Use the high-resolution Windows
                # performance counter and recheck after sleeping, including early wakes.
                if previous is not None:
                    deadline_ns=previous+math.ceil(delay*1_000_000_000)
                    while True:
                        remaining_ns=deadline_ns-time.perf_counter_ns()
                        if remaining_ns<=0: break
                        time.sleep(remaining_ns/1_000_000_000)
                e={**e,'run_id':run_id,'dataset_sha256':digest,'published_at':datetime.now(timezone.utc).isoformat()}
                payload=json.dumps(e)
                call_ns=time.perf_counter_ns()
                result=client.publish(settings.topic_prefix+'/'+e['event_type'],payload,qos=1,retain=False)
                # Base the next deadline on return from publish, conservatively
                # guaranteeing spacing between actual calls even after preemption.
                previous=time.perf_counter_ns()
                result.wait_for_publish(timeout=30)
                if not result.is_published(): raise RuntimeError(f'PUBACK timeout at index {index}; resume same run-id at this index')
                sent+=1
                log.write(json.dumps({'index':index,'event_id':e['event_id'],'event_type':e['event_type'],
                    'perf_counter_ns':call_ns,'publish_return_perf_counter_ns':previous,
                    'clock':'perf_counter_ns','published_at':e['published_at']})+'\n'); log.flush()
                if sent%100==0: print(f'PUBACK {sent}/{expected}; next index {index+1}',flush=True)
                if limit and sent>=limit: break
    finally: client.disconnect(); client.loop_stop()
    return sent

def main():
    load_env_file(); s=Settings(); p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir',type=Path,default=s.generated_dir); p.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float,default=s.publish_delay); p.add_argument('--limit',type=int); p.add_argument('--start-index',type=int,default=0)
    p.add_argument('--run-id'); p.add_argument('--export-only',action='store_true'); p.add_argument('--dry-run',action='store_true')
    a=p.parse_args(); validate_delay(a.delay)
    if a.export_only: write_jsonl(a.data_dir,a.data_dir/'event_stream.jsonl'); return
    path=a.events or a.data_dir/'event_stream.jsonl'
    if a.dry_run: n=check_file(path); print(f'{n} events; minimum full replay {(n-1)*a.delay/3600:.2f} hours'); return
    if not a.run_id: p.error('--run-id is required: reuse it for idempotent resume; choose a new value for a new replay')
    if any(ch not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for ch in a.run_id): p.error('run-id must use letters, digits, - or _')
    print('Published',publish(path,s,a.run_id,a.delay,a.limit,a.start_index))
if __name__=='__main__': main()
