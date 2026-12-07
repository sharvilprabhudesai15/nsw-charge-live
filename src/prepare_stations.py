"""One operational DC station per A1 location, with conservative capacity and explicit lineage."""
from __future__ import annotations
import argparse, csv, json, hashlib
from pathlib import Path
import duckdb
from src.settings import Settings, load_env_file
from src.station_labels import station_label

def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as f:
        w=csv.DictWriter(f, fieldnames=fields or list(rows[0])); w.writeheader(); w.writerows(rows)

def build_stations(source_db: Path, output: Path, per_type: int | None = None) -> int:
    if per_type is not None and per_type < 1: raise ValueError('per-type must be positive')
    if not source_db.exists(): raise FileNotFoundError(f'Missing A1 database: {source_db}')
    with duckdb.connect(str(source_db), read_only=True) as c:
        records=c.execute('''SELECT l.location_id, l.station_name, l.station_address, l.postcode,
            l.latitude,l.longitude,l.sa4_code,g.sa4_name,c.charger_record_id,c.charger_type,
            c.number_of_plugs,c.rating_kw_max,o.operator_name,
            (SELECT string_agg(DISTINCT connector_types, '; ' ORDER BY connector_types)
             FROM augmentation_match a WHERE a.location_id=l.location_id AND a.accepted) connector_types
            FROM charger_location l JOIN charger_characteristic c USING(location_id)
            JOIN charging_operator o USING(operator_id) LEFT JOIN geographic_region g USING(sa4_code)
            ORDER BY l.location_id,c.charger_record_id''').fetchdf().to_dict('records')
        counts={t:c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ['charger_location','charger_characteristic','augmentation_match','charging_operator','geographic_region','pipeline_metadata']}
    eligible={}; exclusions=[]
    for r in records:
        reason = ('not operational DC (AC or upcoming)' if r['charger_type']!='DC' else
                  'invalid connector count or power' if r['number_of_plugs']<1 or not (r['rating_kw_max']>=24) else '')
        if reason: exclusions.append({'charger_record_id':r['charger_record_id'],'location_id':r['location_id'],'reason':reason})
        else: eligible.setdefault(r['location_id'],[]).append(r)
    mapping=[]; lineage=[]
    for loc, rows in sorted(eligible.items()):
        r=rows[0]; plugs=max(x['number_of_plugs'] for x in rows); rating=max(x['rating_kw_max'] for x in rows)
        # Sydney SA4 prefix is an explicit modelling proxy, not measured site utilisation.
        site_type='urban' if (r['sa4_name'] or '').startswith('Sydney') else 'regional'
        mapping.append({'station_id':loc,'source_location_id':loc,'name':station_label({**r,'station_id':loc}),
            'address':r['station_address'],'postcode':r['postcode'] or '', 'lat':r['latitude'],'lon':r['longitude'],
            'sa4_code':r['sa4_code'],'sa4_name':r['sa4_name'],'operator':'; '.join(sorted({x['operator_name'] for x in rows})),
            'plug_types':r['connector_types'] or 'Unknown (not inferred)','site_type':site_type,'connectors':plugs,'max_kw':rating,
            'capacity_rule':'max reported DC plugs across records; not sum; simulated independent connectors',
            'power_rule':'max reported DC rating applied to simulated connectors; shared cabinet limits unknown'})
        lineage.extend({'station_id':loc,'charger_record_id':x['charger_record_id'],'reported_plugs':x['number_of_plugs'],
                        'reported_max_kw':x['rating_kw_max'],'operator':x['operator_name']} for x in rows)
    if per_type:
        mapping=[r for kind in ['urban','regional'] for r in sorted([m for m in mapping if m['site_type']==kind],key=lambda x:(-x['max_kw'],x['station_id']))[:per_type]]
        selected={m['station_id'] for m in mapping}; lineage=[r for r in lineage if r['station_id'] in selected]
    fields=['station_id','name','lat','lon','site_type','connectors','max_kw']
    write_csv(output,[{k:r[k] for k in fields} for r in mapping],fields)
    write_csv(output.parent/'station_mapping.csv',mapping)
    write_csv(output.parent/'station_source_records.csv',lineage)
    write_csv(output.parent/'excluded_records.csv',exclusions)
    (output.parent/'station_manifest.json').write_text(json.dumps({'source_counts':counts,'source_sha256':hashlib.sha256(source_db.read_bytes()).hexdigest(),
        'eligible_full_locations':len(eligible),'selected_locations':len(mapping),'selected_source_records':len(lineage),
        'scope':'full eligible operational DC list' if per_type is None else 'explicit small real-station subset',
        'urban_rule':'A1 SA4 name begins Sydney; all other SA4 regional (modelling proxy)'},indent=2))
    return len(mapping)

def main():
    load_env_file(); s=Settings(); p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-db',type=Path,default=s.source_database); p.add_argument('--output',type=Path,default=s.generated_dir/'stations.csv')
    p.add_argument('--per-type',type=int,default=None,help='optional DEMO subset; default includes ALL eligible locations')
    a=p.parse_args(); print(f'Prepared {build_stations(a.source_db,a.output,a.per_type)} stations')
if __name__=='__main__': main()
