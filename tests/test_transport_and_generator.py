"""Unit checks with a mocked transport; these are NOT real-broker end-to-end tests."""
import csv,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from src.settings import Settings
from src.publisher import publish
from src.event_stream import _message
from src.generate_dataset import load_wholesale_hourly

class TransportAndGeneratorTests(unittest.TestCase):
    def test_real_monotonic_pacing_at_application_publish_calls_mock_transport(self):
        times=[]; retained=[]
        class Result:
            def wait_for_publish(self,timeout):pass
            def is_published(self):return True
        class Client:
            def __init__(self,*a,**kw):pass
            def reconnect_delay_set(self,*a,**kw):pass
            def connect(self,*a,**kw):self.on_connect(self,None,None,0,None)
            def loop_start(self):pass
            def loop_stop(self):pass
            def disconnect(self):pass
            def publish(self,topic,payload,qos,retain):times.append(time.perf_counter());retained.append(retain);return Result()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'events.jsonl'
            events=[_message('price_update',f'2025-09-15T0{i}:00:00+00:00','station',{'price_per_kwh':.5+i*.1,'wholesale_per_kwh':.1}) for i in range(3)]
            path.write_text(''.join(json.dumps(e)+'\n' for e in events))
            with patch('paho.mqtt.client.Client',Client),patch('src.publisher.wait_ready'):
                self.assertEqual(publish(path,Settings(),'mock-pacing',.1),3)
        self.assertTrue(all(b-a>=.1 for a,b in zip(times,times[1:])))
        self.assertEqual(retained,[False]*3)
    def test_wholesale_complete_hours_and_gap_rejection(self):
        from datetime import datetime,timedelta
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'PRICE_AND_DEMAND_202509_NSW1.csv';start=datetime(2025,9,15)
            with path.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['REGION','SETTLEMENTDATE','RRP'])
                for i in range(1,13):w.writerow(['NSW1',(start+timedelta(minutes=i*5)).strftime('%Y/%m/%d %H:%M:%S'),100])
            rates=load_wholesale_hourly(start,start+timedelta(hours=1),'NSW1',d)
            self.assertAlmostEqual(rates[start],.1)
            lines=path.read_text().splitlines();path.write_text('\n'.join(lines[:-1])+'\n')
            with self.assertRaisesRegex(ValueError,'missing/incomplete'):load_wholesale_hourly(start,start+timedelta(hours=1),'NSW1',d)
            self.assertEqual(len(json.loads((Path(d)/'wholesale_manifest.json').read_text())['missing_or_incomplete_hours']),1)
    def test_offline_wholesale_is_explicitly_labelled(self):
        from datetime import datetime,timedelta
        with tempfile.TemporaryDirectory() as d:
            start=datetime(2025,9,15);load_wholesale_hourly(start,start+timedelta(hours=1),'NSW1',d,True)
            manifest=json.loads((Path(d)/'wholesale_manifest.json').read_text())
            self.assertEqual(manifest['real_observed_hours'],0);self.assertIn('NOT REAL AEMO',manifest['source'])
if __name__=='__main__':unittest.main()

class HighResolutionPacingTests(unittest.TestCase):
    def test_early_wakes_and_varying_ack_delays_cannot_shorten_publish_intervals(self):
        class Clock:
            now=1_000_000_000
            @classmethod
            def read(cls):return cls.now
            @classmethod
            def sleep(cls,seconds):cls.now+=max(1,int(seconds*1_000_000_000*.5))
        calls=[]
        class Result:
            def wait_for_publish(self,timeout):Clock.now += [95_700_000,150_000_000,3_000_000][(len(calls)-1)%3]
            def is_published(self):return True
        class Client:
            def __init__(self,*a,**kw):pass
            def reconnect_delay_set(self,*a,**kw):pass
            def connect(self,*a,**kw):self.on_connect(self,None,None,0,None)
            def loop_start(self):pass
            def loop_stop(self):pass
            def disconnect(self):pass
            def publish(self,*args,**kwargs):calls.append(Clock.now);return Result()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'events.jsonl'
            path.write_text(''.join(json.dumps(_message('price_update',f'2026-09-15T0{i}:00:00+00:00','s',{'price_per_kwh':.5,'wholesale_per_kwh':.1}))+'\n' for i in range(6)))
            with patch('paho.mqtt.client.Client',Client),patch('src.publisher.wait_ready'),patch('src.publisher.time.perf_counter_ns',Clock.read),patch('src.publisher.time.sleep',Clock.sleep),patch('src.publisher.time.monotonic',return_value=0):
                self.assertEqual(publish(path,Settings(),'clock-regression',.1),6)
                # Rapid overlapping resume must respect the preceding process's
                # final call as well, even when its ACK consumed only 3 ms.
                self.assertEqual(publish(path,Settings(),'clock-regression',.1,limit=1,start_index=0),1)
            logs=[json.loads(line) for line in (Path(folder)/'publish_clock-regression.jsonl').read_text().splitlines()]
        self.assertTrue(all(b-a>=100_000_000 for a,b in zip(calls,calls[1:])))
        self.assertEqual([r['perf_counter_ns'] for r in logs],calls)
        self.assertTrue(all(r['clock']=='perf_counter_ns' for r in logs))
