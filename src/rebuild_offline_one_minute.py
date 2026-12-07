"""Rebuild the full offline database and verify one-minute source consistency."""
from src.event_store import initialise_database
from src.replay_to_store import load
from src.settings import ROOT,Settings
from src.validate import validate_data
import json,shutil

target=ROOT/'database/aemo_cache_demo_1min_build.duckdb'
initialise_database(target,Settings().source_database,ROOT/'data/generated/stations.csv')
print('Offline load started',flush=True)
counts=load(target,ROOT/'data/generated/event_stream.jsonl','offline-cache-20260915')
result=validate_data(ROOT/'data/generated',target,'offline-cache-20260915')
(ROOT/'validation/data_validation.json').write_text(json.dumps(result,indent=2,default=str))
shutil.move(target,ROOT/'database/aemo_cache_demo.duckdb')
print(json.dumps({'status':'passed','counts':counts,'csv_rows':result['csv_rows'],'events':result['events']}),flush=True)
