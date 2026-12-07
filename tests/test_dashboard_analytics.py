import tempfile
import unittest
import uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path

from src.event_store import EventStore,initialise_database
from src.event_stream import _message
from src.settings import ROOT,Settings
from src.station_popup import price_curve
from src.live_map import marker_colour


class DashboardAnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.path=Path(cls.temp.name)/'analytics.duckdb'
        initialise_database(cls.path,Settings().source_database,ROOT/'data/generated/stations.csv')
        cls.store=EventStore(cls.path)
        cls.stations=[r[0] for r in cls.store.con.execute('SELECT station_id FROM charger_master ORDER BY station_id LIMIT 2').fetchall()]

    @classmethod
    def tearDownClass(cls):
        cls.store.close();cls.temp.cleanup()

    def setUp(self):self.run='analytics-'+uuid.uuid4().hex

    def ingest(self,station,kind,ts,**body):
        event={**_message(kind,ts,station,body),'run_id':self.run,'dataset_sha256':'a'*64}
        self.assertEqual(self.store.ingest(event,'test/'+kind,transport='offline'),'accepted')

    def test_hourly_means_carry_latest_station_price_without_future_or_change_count_bias(self):
        a,b=self.stations
        for station,ts,value in [(a,'10:00',.4),(b,'10:00',1),(a,'10:30',.6),(a,'12:00',.8)]:
            self.ingest(station,'price_update',f'2026-09-15T{ts}:00+00:00',price_per_kwh=value,wholesale_per_kwh=.1)
        result=self.store.analytics(self.run)['hourly']
        self.assertEqual(len(result),3)
        for row,expected in zip(result,[.7,.8,.9]):
            self.assertAlmostEqual(row['avg_price'],expected)
            self.assertEqual(row['priced_stations'],2)
        self.assertAlmostEqual(self.store.snapshot(self.run)['metrics']['average_current_price'],.9)

    def test_station_price_range_uses_all_history_but_popup_points_are_bounded(self):
        first=datetime(2026,9,15,10,tzinfo=timezone.utc)
        for i in range(65):
            self.ingest(self.stations[0],'price_update',(first+timedelta(minutes=i)).isoformat(),price_per_kwh=.4+i*.01,wholesale_per_kwh=.1)
        s=next(r for r in self.store.snapshot(self.run)['stations'] if r['station_id']==self.stations[0])
        self.assertEqual((s['price_event_count'],len(s['price_history'])),(65,60))
        self.assertAlmostEqual(s['min_price'],.4);self.assertAlmostEqual(s['max_price'],1.04)
        self.assertAlmostEqual(s['price_history'][0]['price_per_kwh'],.45)
        other=self.store.snapshot(self.run+'-other')
        self.assertTrue(all(s['price_event_count']==0 for s in other['stations']))
        self.assertEqual(self.store.analytics(self.run+'-other')['hourly'],[])

    def test_station_session_lookup_keeps_older_history_outside_global_recent_list(self):
        first=datetime(2026,9,15,0,tzinfo=timezone.utc)
        for i in range(32):
            station=self.stations[0] if i==0 else self.stations[1]
            start=first+timedelta(hours=i);end=start+timedelta(minutes=20)
            common={'session_id':f's-{i}','connector_id':1,'vehicle_model':'Test','price_per_kwh':.5}
            self.ingest(station,'session_start',start.isoformat(),**common)
            self.ingest(station,'session_end',end.isoformat(),**common,start_ts=start.isoformat(),charge_end_ts=(start+timedelta(minutes=15)).isoformat(),charge_minutes=15,energy_kwh=2,avg_kw=8,peak_kw=8,cost_aud=1)
        self.assertFalse(any(s['station_id']==self.stations[0] for s in self.store.snapshot(self.run)['recent']))
        selected=self.store.station_sessions(self.run,self.stations[0])
        self.assertEqual(len(selected),1);self.assertEqual(selected[0]['session_id'],'s-0')
        self.assertEqual(self.store.station_sessions(self.run+'-other',self.stations[0]),[])
        self.assertEqual(sum(s['completed_sessions'] for s in self.store.analytics(self.run)['top_stations']),32)

    def test_empty_unknown_run_is_finite_and_isolated(self):
        self.assertEqual(self.store.analytics(self.run),{'hourly':[],'top_stations':[],'deliveries':[]})
        metrics=self.store.snapshot(self.run)['metrics']
        self.assertIsNone(metrics['average_current_price'])
        self.assertEqual(metrics['in_progress_energy_kwh'],0)

    def test_single_price_chart_and_full_occupancy_colour_are_displayable(self):
        markup=price_curve([{'effective_ts':'2026-09-15T00:00:00+00:00','price_per_kwh':.7}])
        self.assertIn('AUD/kWh',markup);self.assertIn('event time (NSW)',markup)
        self.assertIn('10:00',markup)
        self.assertNotIn('nan',markup.lower());self.assertNotIn('inf',markup.lower())
        self.assertEqual(marker_colour(0,4),'#047857')
        self.assertEqual(marker_colour(1,4),'#facc15')
        self.assertEqual(marker_colour(4,4),'#b91c1c')
