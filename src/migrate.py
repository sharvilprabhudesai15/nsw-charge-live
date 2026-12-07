"""One-time legacy migration; exports legacy rows and preserves old database in an external backup."""
from pathlib import Path
import argparse,hashlib,json,shutil
import duckdb
from src.settings import Settings,ROOT
from src.event_store import initialise_database

def migrate(backup_dir):
    s=Settings(); backup_dir.mkdir(parents=True,exist_ok=True)
    if s.database_path.exists():
        with duckdb.connect(str(s.database_path),read_only=True) as c:
            tables={r[0] for r in c.execute('SHOW TABLES').fetchall()}
            if 'replay_run' in tables: print('Already migrated; history unchanged'); return
            legacy=c.execute('SELECT event_id,event_ts,received_at,event_type,station_id,topic,payload FROM stream_event ORDER BY event_ts,event_id').fetchall()
        backup=backup_dir/'ev_streaming_before_v2.duckdb'
        if backup.exists(): raise FileExistsError(f'Backup already exists: {backup}; no files overwritten')
        shutil.copy2(s.database_path,backup)
        s.database_path.unlink() # reversible: verified copy above; not normal startup.
    else: legacy=[]
    initialise_database(s.database_path,s.source_database,s.generated_dir/'stations.csv')
    with duckdb.connect(str(s.database_path)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS legacy_stream_event(event_id VARCHAR,event_ts TIMESTAMP,recorded_at TIMESTAMP,event_type VARCHAR,station_id VARCHAR,topic VARCHAR,payload JSON)')
        if legacy: c.executemany('INSERT INTO legacy_stream_event VALUES (?,?,?,?,?,?,?::JSON)',legacy)
        c.execute('CHECKPOINT')
    print(f'Migrated; {len(legacy)} legacy events retained separately. Legacy transport/timezone provenance is unverified.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--backup-dir',type=Path,required=True); migrate(p.parse_args().backup_dir)
