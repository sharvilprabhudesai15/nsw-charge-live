"""Reproduce one-minute release evidence using fresh isolated databases."""
import argparse,json,shutil,time,os
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode
from src.demo_runtime import DemoRuntime
from src.settings import ROOT

def read(url):
 with urlopen(url,timeout=60) as r:return json.load(r)

def main():
 p=argparse.ArgumentParser();p.add_argument('kind',choices=['full','network','detail']);a=p.parse_args()
 run_id={'full':'mqtt-full-20260915','network':'network-1min','detail':'rubric-capture-01'}[a.kind]
 runtime=DemoRuntime(ROOT/'data/generated',mode='station' if a.kind=='detail' else 'network')
 runtime.run_id=run_id
 try:
  started=runtime.start(dashboard=a.kind!='full')
  if a.kind=='full':
   runtime.events=runtime.run_dir/'full_events.jsonl';shutil.copy2(ROOT/'data/generated/event_stream.jsonl',runtime.events)
   started['demo']={'mode':'full','events':sum(1 for _ in runtime.events.open()),'source_sha256':__import__('hashlib').sha256(runtime.events.read_bytes()).hexdigest()}
   manifest_path=runtime.run_dir/'run_manifest.json'
   manifest=json.loads(manifest_path.read_text());manifest['demo']=started['demo'];manifest_path.write_text(json.dumps(manifest,indent=2))
  (ROOT/'validation'/f'{a.kind}_run_location.json').write_text(json.dumps({**started,'api_url':runtime.api_url,'run_id':run_id},indent=2))
  print(json.dumps({'phase':'started','kind':a.kind,**started,'api_url':runtime.api_url}),flush=True)
  runtime.publish(.1)
  result=runtime.validate()
  snap=read(runtime.api_url+'/snapshot?'+urlencode({'run_id':run_id}))
  analytics=read(runtime.api_url+'/analytics?'+urlencode({'run_id':run_id}))
  for name,value in [(f'{a.kind}_mqtt_live_validation.json',result),(f'{a.kind}_snapshot.json',snap),(f'{a.kind}_analytics.json',analytics)]:
   (ROOT/'validation'/name).write_text(json.dumps(value,indent=2))
  if a.kind=='detail':
   runtime.publish(.1,start_index=max(0,result['metrics']['unique_events']-1))
   runtime.publish(.1)
   result=runtime.validate(minimum_deliveries=2*result['metrics']['unique_events']+1)
   (ROOT/'validation/detail_mqtt_duplicate_validation.json').write_text(json.dumps(result,indent=2))
  runtime.stop()
  target=ROOT/'database'/{'full':'full_mqtt_1min.duckdb','network':'network_mqtt_1min.duckdb','detail':'aemo_cache_mqtt.duckdb'}[a.kind]
  shutil.copy2(runtime.database,target)
  shutil.copy2(runtime.events.parent/f'publish_{run_id}.jsonl',ROOT/'validation'/f'{a.kind}_mqtt_publication_log.jsonl')
  (ROOT/'validation'/f'{a.kind}_completed.json').write_text(json.dumps({'status':'passed','database':str(target),'metrics':result['metrics'],'events':str(runtime.events)},indent=2))
  print(json.dumps({'phase':'completed','kind':a.kind,'database':str(target),'metrics':result['metrics']}),flush=True)
 finally:runtime.stop()
if __name__=='__main__':main()
