import tempfile,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from src.event_stream import _message,sort_key,utc
from src.event_store import EventStore,initialise_database
from src.settings import ROOT,Settings
from src.publisher import validate_delay
from src.validate import validate_data

class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.db=Path(cls.tmp.name)/'test.duckdb'
        initialise_database(cls.db,Settings().source_database,ROOT/'data/generated/stations.csv');cls.store=EventStore(cls.db)
        cls.station=cls.store.con.execute('SELECT station_id FROM charger_master WHERE number_of_plugs>=2 LIMIT 1').fetchone()[0]
    @classmethod
    def tearDownClass(cls):cls.store.close();cls.tmp.cleanup()
    def setUp(self):self.run='test-'+uuid.uuid4().hex
    def e(self,kind,ts='2025-09-15T10:00:00+00:00',**body):return {**_message(kind,ts,self.station,body),'run_id':self.run,'dataset_sha256':'a'*64}
    def ingest(self,e,**kw):return self.store.ingest(e,'test/'+e['event_type'],transport='offline',**kw)
    def price(self,p=.5,ts='2025-09-15T10:00:00+00:00'):return self.e('price_update',ts,price_per_kwh=p,wholesale_per_kwh=.1)
    def start(self):return self.e('session_start',session_id='s1',connector_id=1,vehicle_model='Test',price_per_kwh=.5)
    def meter(self,t='2025-09-15T10:05:00+00:00',energy=2):return self.e('meter',t,session_id='s1',connector_id=1,power_kw=10,energy_kwh=energy,soc_pct=45,voltage_v=400,current_a=25)
    def end(self):return self.e('session_end','2025-09-15T10:20:00+00:00',session_id='s1',connector_id=1,start_ts='2025-09-15T10:00:00+00:00',charge_end_ts='2025-09-15T10:15:00+00:00',charge_minutes=15,energy_kwh=2.5,avg_kw=10,peak_kw=10,cost_aud=1.25,price_per_kwh=.5,vehicle_model='Test')
    def test_full_mapping_order_price_suppression_and_meter_physics(self):self.assertTrue(all(validate_data(ROOT/'data/generated')['checks'].values()))
    def test_source_identity_and_real_coordinates(self):
        c=self.store.con;self.assertEqual(c.execute('SELECT count(*) FROM charger_master').fetchone()[0],430);self.assertEqual(c.execute('SELECT count(*) FROM station_source_record').fetchone()[0],433)
        self.assertEqual(c.execute('SELECT count(*) FROM charger_master m JOIN charger_location l ON m.source_location_id=l.location_id WHERE m.latitude<>l.latitude OR m.longitude<>l.longitude').fetchone()[0],0)
    def test_duplicate_delivery_and_run_isolation(self):
        e=self.start();self.assertEqual(self.ingest(e),'accepted');self.assertEqual(self.ingest(e),'duplicate');m=self.store.snapshot(self.run)['metrics']
        self.assertEqual((m['active_sessions'],m['deliveries'],m['unique_events']),(1,2,1));e={**e,'run_id':self.run+'-again'};self.assertEqual(self.ingest(e),'accepted')
    def test_late_prices_cannot_regress(self):
        self.ingest(self.price(.8,'2025-09-15T12:00:00+00:00'));self.ingest(self.price(.5));self.assertEqual(self.store.con.execute('SELECT price_per_kwh FROM price_state WHERE run_id=?',[self.run]).fetchone()[0],.8)
    def test_station_marker_arrives_only_for_selected_run(self):
        self.assertFalse(any(s['received_event'] for s in self.store.snapshot(self.run)['stations']))
        self.ingest(self.price())
        received=[s['station_id'] for s in self.store.snapshot(self.run)['stations'] if s['received_event']]
        self.assertEqual(received,[self.station])
        self.assertFalse(any(s['received_event'] for s in self.store.snapshot(self.run+'-other')['stations']))
    def test_station_popup_history_and_curve_are_run_scoped(self):
        self.ingest(self.start());self.ingest(self.meter())
        snap=self.store.snapshot(self.run)
        station=next(s for s in snap['stations'] if s['station_id']==self.station)
        self.assertEqual(station['station_completed_sessions'],0)
        self.assertEqual(snap['active_curves']['s1'][0]['energy_kwh'],2)
        self.ingest(self.end());self.ingest(self.end())
        snap=self.store.snapshot(self.run)
        station=next(s for s in snap['stations'] if s['station_id']==self.station)
        self.assertEqual((station['station_completed_sessions'],station['station_completed_energy_kwh'],station['station_revenue_aud']),(1,2.5,1.25))
        self.assertEqual(snap['active_curves'],{})
        other=self.store.snapshot(self.run+'-other')
        self.assertTrue(all(s['station_completed_sessions']==0 for s in other['stations']))
        self.assertEqual(other['active_curves'],{})
    def test_session_lifecycle_totals_no_double_counting(self):
        self.ingest(self.start());self.ingest(self.meter());m=self.store.snapshot(self.run)['metrics'];self.assertEqual((m['active_sessions'],m['completed_energy_kwh']),(1,0))
        self.ingest(self.end());self.ingest(self.end());m=self.store.snapshot(self.run)['metrics'];self.assertEqual((m['active_sessions'],m['completed_sessions'],m['completed_energy_kwh'],m['simulated_revenue_aud']),(0,1,2.5,1.25));self.assertEqual((m['mean_charging_minutes'],m['mean_connected_minutes']),(15,20))
    def test_end_before_start_and_late_meter_rebuild(self):
        self.ingest(self.end());self.ingest(self.meter());self.ingest(self.start());self.assertEqual(self.store.snapshot(self.run)['metrics']['active_sessions'],0);self.assertEqual(len(self.store.curve(self.run,'s1')),1)
        before=self.store.snapshot(self.run)['metrics'];self.store.con.execute((ROOT/'database/schema.sql').read_text());self.assertEqual(before,self.store.snapshot(self.run)['metrics'])
    def test_latest_meter_wins(self):
        self.ingest(self.start());self.ingest(self.meter('2025-09-15T10:10:00+00:00',3));self.ingest(self.meter());self.assertEqual(self.store.snapshot(self.run)['active'][0]['latest_energy_kwh'],3)
    def test_invalid_unknown_retained_and_bad_payload_visible(self):
        e={**_message('price_update','2025-09-15T10:00:00+00:00','unknown',{'price_per_kwh':.5,'wholesale_per_kwh':.1}),'run_id':self.run,'dataset_sha256':'a'*64}
        self.assertEqual(self.ingest(e),'invalid');self.assertEqual(self.ingest(self.price(),retained=True),'invalid');self.assertEqual(self.store.ingest('not json','test/meter',transport='offline'),'invalid');self.assertEqual(self.store.ingest('[]','test/meter',transport='offline'),'invalid')
        self.assertGreaterEqual(self.store.con.execute("SELECT count(*) FROM received_delivery WHERE status='invalid' AND error IS NOT NULL").fetchone()[0],4)
    def test_nonfinite_and_connector_bounds_rejected(self):
        self.assertEqual(self.ingest(self.e('session_start',session_id='bad',connector_id=999,vehicle_model='Test',price_per_kwh=.5)),'invalid');self.assertEqual(self.ingest(self.price(float('nan'))),'invalid')
    def test_dataset_hash_mismatch_rejected(self):
        self.ingest(self.price());self.assertEqual(self.ingest({**self.price(.6),'dataset_sha256':'b'*64}),'invalid')
    def test_coordinated_thread_access(self):
        e=self.price()
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:self.ingest(e),range(16)))
        self.assertEqual((results.count('accepted'),results.count('duplicate')),(1,15));self.assertEqual(self.store.snapshot(self.run)['metrics']['deliveries'],16)
    def test_utc_conversion_across_sydney_dst(self):
        self.assertEqual(utc('2026-10-04T03:00:00'),'2026-10-03T17:00:00+00:00');self.assertEqual(utc('2026-10-04T03:00:00+11:00'),'2026-10-03T16:00:00+00:00')
    def test_equal_time_connector_release_precedes_start(self):
        end=self.end();start=self.start();start['event_ts']=end['event_ts'];self.assertLess(sort_key(end),sort_key(start))
    def test_delay_lower_bound_nonfinite_rejected(self):
        for value in [0,.099,-1,float('nan'),float('inf')]:
            with self.assertRaises(ValueError):validate_delay(value)
        validate_delay(.1)
    def test_initialisation_is_non_destructive(self):
        self.ingest(self.price());self.store.close();initialise_database(self.db,Settings().source_database,ROOT/'data/generated/stations.csv');self.__class__.store=EventStore(self.db);self.assertEqual(self.store.snapshot(self.run)['metrics']['unique_events'],1)
if __name__=='__main__':unittest.main()
