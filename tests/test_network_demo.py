import csv,json,tempfile,unittest
from pathlib import Path
from src.event_stream import _message,sort_key
from src.prepare_demo import prepare_network
from src.station_selection import preferred_station

class NetworkDemoTests(unittest.TestCase):
    def fixture(self,folder):
        source=folder/'source.jsonl';stations=folder/'stations.csv';events=[]
        with stations.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['station_id','lat','lon']);w.writeheader()
            for i,(lat,lon) in enumerate([(-28,153),(-34,151),(-35,142)]):
                s=f'station-{i}';w.writerow({'station_id':s,'lat':lat,'lon':lon})
                events.append(_message('price_update','2026-09-15T00:00:00',s,{'price_per_kwh':.6}))
                for j in range(2):
                    sid=f'{s}-session-{j}';body={'session_id':sid,'connector_id':1}
                    for kind,minute in [('session_start',1),('meter',5),('session_end',10)]:
                        events.append(_message(kind,f'2026-09-15T00:{minute+j*15:02d}:00',s,body))
        # Reverse order deliberately: the export must restore canonical chronology.
        source.write_text(''.join(json.dumps(e)+'\n' for e in reversed(events)))
        return source,stations,events

    def test_map_prices_cover_all_locations_with_complete_source_sessions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source,stations,events=self.fixture(p);out=p/'network.jsonl'
            result=prepare_network(source,out,stations,activity_stations=2,sessions_per_station=1)
            chosen=[json.loads(l) for l in out.read_text().splitlines()]
            self.assertEqual(result['map_stations'],3)
            self.assertEqual({e['station_id'] for e in chosen if e['event_type']=='price_update'},{f'station-{i}' for i in range(3)})
            self.assertEqual(chosen,sorted(chosen,key=sort_key))
            self.assertTrue(all(e in events for e in chosen))
            identities={k:{e['session_id'] for e in chosen if e['event_type']==k} for k in ['session_start','meter','session_end']}
            self.assertEqual(identities['session_start'],identities['meter'])
            self.assertEqual(identities['session_start'],identities['session_end'])
            self.assertEqual(len(identities['session_end']),2)
            self.assertEqual(len({e['event_id'] for e in chosen}),len(chosen))

    def test_network_sample_is_repeatable_and_refuses_missing_source_prices(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source,stations,events=self.fixture(p);a=p/'a.jsonl';b=p/'b.jsonl'
            prepare_network(source,a,stations,2,1);prepare_network(source,b,stations,2,1)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            source.write_text(''.join(json.dumps(e)+'\n' for e in events if not(e['event_type']=='price_update' and e['station_id']=='station-0')))
            with self.assertRaisesRegex(ValueError,'initial source price'):
                prepare_network(source,p/'bad.jsonl',stations,2,1)

class StationSelectionTests(unittest.TestCase):
    def test_automatic_selection_follows_arriving_activity(self):
        stations=[{'station_id':s,'received_event':True} for s in ['price-only','busy','history']]
        self.assertEqual(preferred_station(stations,[{'station_id':'busy'}],[],current='price-only'),'busy')
        self.assertEqual(preferred_station(stations,[],[{'station_id':'history'}],current='price-only'),'history')

    def test_explicit_station_is_kept_until_automatic_selection_is_reset(self):
        stations=[{'station_id':s,'received_event':True} for s in ['chosen','busy']]
        active=[{'station_id':'busy'}]
        self.assertEqual(preferred_station(stations,active,[],'chosen',manual=True),'chosen')
        self.assertEqual(preferred_station(stations,active,[],'chosen',manual=False),'busy')

if __name__=='__main__':unittest.main()
