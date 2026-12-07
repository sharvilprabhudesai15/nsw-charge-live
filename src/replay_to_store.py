"""Explicit OFFLINE validation replay; never represented as MQTT receipt history."""
import argparse,hashlib,json
from pathlib import Path
from src.event_store import EventStore
from src.settings import Settings,load_env_file

def load(database,events_path,run_id):
    digest=hashlib.sha256(events_path.read_bytes()).hexdigest(); s=EventStore(database); counts={}
    try:
        with events_path.open() as f:
            for line in f:
                if not line.strip(): continue
                e={**json.loads(line),'run_id':run_id,'dataset_sha256':digest}
                status=s.ingest(e,'offline/'+e['event_type'],transport='offline')
                counts[status]=counts.get(status,0)+1
    finally: s.close()
    return counts
if __name__=='__main__':
    load_env_file(); settings=Settings(); p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,default=settings.generated_dir/'event_stream.jsonl'); p.add_argument('--run-id',required=True)
    a=p.parse_args(); print(load(settings.database_path,a.events,a.run_id))
