"""Bounded chronological replays for a station detail or the full location map."""
import argparse,csv,hashlib,json
from pathlib import Path
from collections import defaultdict
from src.publisher import iter_file
from src.settings import Settings
from src.event_stream import sort_key

def prepare_network(source,output,stations_file,activity_stations=12,sessions_per_station=2):
    """Receive an initial price at every location and complete sample sessions at spread sites.

    Every output event is an unchanged member of the canonical source. Locations
    outside the activity sample show received price state, not invented sessions.
    """
    if activity_stations<1 or sessions_per_station<1:
        raise ValueError('Activity station and session counts must be positive')
    events=sorted(iter_file(source),key=sort_key)
    prices={}; starts={}; ends={}; meters=set()
    for e in events:
        if e['event_type']=='price_update':prices.setdefault(e['station_id'],e)
        elif e['event_type']=='session_start':starts[e['session_id']]=e
        elif e['event_type']=='session_end':ends[e['session_id']]=e
        elif e['event_type']=='meter':meters.add(e['session_id'])
    with stations_file.open(newline='') as f:
        stations={r['station_id']:r for r in csv.DictReader(f)}
    if set(prices)!=set(stations):raise ValueError('An initial source price is required for every mapped station')
    sessions=defaultdict(list)
    for sid,e in starts.items():
        if sid in ends and sid in meters:sessions[e['station_id']].append(sid)
    candidates=sorted(s for s in sessions if len(sessions[s])>=sessions_per_station)
    if len(candidates)<activity_stations:raise ValueError('Insufficient stations with complete metered sessions')
    def coordinate(s):return float(stations[s]['lat']),float(stations[s]['lon'])
    # Farthest-point selection spreads activity across NSW rather than one suburb.
    chosen=[max(candidates,key=lambda s:(coordinate(s)[0],s))]
    while len(chosen)<activity_stations:
        def distance(s):
            y,x=coordinate(s)
            return min((y-coordinate(c)[0])**2+(.84*(x-coordinate(c)[1]))**2 for c in chosen)
        chosen.append(max((s for s in candidates if s not in chosen),key=lambda s:(distance(s),s)))
    selected=set()
    for station in chosen:
        selected.update(sorted(sessions[station],key=lambda s:sort_key(starts[s]))[:sessions_per_station])
    cutoffs={s:max(ends[sid]['event_ts'] for sid in selected if starts[sid]['station_id']==s) for s in chosen}
    first_ids={e['event_id'] for e in prices.values()}
    result_events=[e for e in events if e['event_id'] in first_ids or
        e.get('session_id') in selected or
        (e['event_type']=='price_update' and e['station_id'] in cutoffs and e['event_ts']<=cutoffs[e['station_id']])]
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(''.join(json.dumps(e,separators=(',',':'))+'\n' for e in result_events))
    result={'mode':'network','map_stations':len(prices),'activity_stations':len(chosen),
        'activity_station_ids':chosen,'completed_sessions':len(selected),'events':len(result_events),
        'types':{k:sum(e['event_type']==k for e in result_events) for k in ['price_update','session_start','meter','session_end']},
        'minimum_seconds':round((len(result_events)-1)*.1,1),'recommended_demo_delay':.1,
        'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
        'scope':'All locations receive an initial price; complete charging activity is sampled at geographically spread stations. Other locations have price state only. Full-day activity remains in event_stream.jsonl.'}
    output.with_suffix('.manifest.json').write_text(json.dumps(result,indent=2));return result

def prepare(source,output):
    grouped=defaultdict(list)
    for e in iter_file(source):grouped[e['station_id']].append(e)
    # Keep the report station stable while one-minute metering adds messages.
    preferred='loc_36aa62d0a0702b525702'
    if preferred in grouped:
        chosen=grouped[preferred]
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(''.join(json.dumps(e,separators=(',',':'))+'\n' for e in chosen))
        result={'station_id':preferred,'events':len(chosen),'types':{k:sum(e['event_type']==k for e in chosen) for k in ['price_update','session_start','meter','session_end']},'minimum_seconds':(len(chosen)-1)*.1,'recommended_demo_delay':.1}
        output.with_suffix('.manifest.json').write_text(json.dumps(result,indent=2));return result
    choices=[]
    for station,events in grouped.items():
        active=set();completed=0;overlap=False
        for e in events:
            if e['event_type']=='session_start':active.add(e['session_id'])
            elif e['event_type']=='session_end':active.discard(e['session_id']);completed+=1
            elif e['event_type']=='meter' and completed and active:overlap=True
        if 60<=len(events)<=180 and completed>=3 and overlap:choices.append((abs(len(events)-120),station,events))
    if not choices:raise ValueError('No suitable small chronological demo; use full stream with --limit')
    _,station,chosen=min(choices,key=lambda r:(r[0],r[1]));output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(''.join(json.dumps(e,separators=(',',':'))+'\n' for e in chosen))
    result={'station_id':station,'events':len(chosen),'types':{k:sum(e['event_type']==k for e in chosen) for k in ['price_update','session_start','meter','session_end']},'minimum_seconds':(len(chosen)-1)*.1,'recommended_demo_delay':.5}
    output.with_suffix('.manifest.json').write_text(json.dumps(result,indent=2));return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Settings().generated_dir/'event_stream.jsonl');p.add_argument('--output',type=Path,default=Settings().generated_dir/'demo_events.jsonl');a=p.parse_args();print(prepare(a.source,a.output))
