import unittest,json,io
from unittest.mock import patch
from src.settings import Settings
from src.live_validate import run_metadata,require_ready,wait_for_snapshot

class RuntimeErrorTests(unittest.TestCase):
    def test_duplicate_backlog_waits_even_when_unique_events_are_complete(self):
        states=[{'metrics':{'unique_events':120,'deliveries':n}} for n in [178,220,241]]
        with patch('src.live_validate.urlopen',side_effect=[io.BytesIO(json.dumps(s).encode()) for s in states]) as read,patch('src.live_validate.time.sleep') as sleep:
            self.assertEqual(wait_for_snapshot('http://localhost','dup',120,241),states[-1])
            self.assertEqual(read.call_count,3)
            self.assertEqual(sleep.call_count,2)
    def test_delivery_timeout_explains_both_observed_and_required_counts(self):
        state={'metrics':{'unique_events':120,'deliveries':178}}
        with patch('src.live_validate.urlopen',return_value=io.BytesIO(json.dumps(state).encode())):
            with self.assertRaisesRegex(RuntimeError,'unique events 120/120, deliveries 178/241'):
                wait_for_snapshot('http://localhost','dup',120,241,timeout=0)
    def test_local_mqtt_binds_explicit_loopback(self):
        with patch.dict('os.environ',{},clear=True):
            self.assertEqual(Settings(broker_host='127.0.0.1').mqtt_bind_address,'127.0.0.1')
            self.assertEqual(Settings(broker_host='localhost').mqtt_bind_address,'127.0.0.1')
            self.assertEqual(Settings(broker_host='::1').mqtt_bind_address,'::1')
            self.assertEqual(Settings(broker_host='broker.example').mqtt_bind_address,'')
        with patch.dict('os.environ',{'MQTT_BIND_ADDRESS':'192.0.2.1'}):
            self.assertEqual(Settings().mqtt_bind_address,'192.0.2.1')
    def test_unreceived_run_has_actionable_error(self):
        with self.assertRaisesRegex(RuntimeError,'has not been received'):
            run_metadata({'runs':[]},'demo-01')
        expected={'run_id':'demo-01','transport':'mqtt'}
        self.assertEqual(run_metadata({'runs':[expected]},'demo-01'),expected)
    def test_unready_subscriber_has_actionable_error(self):
        with self.assertRaisesRegex(RuntimeError,'wait for READY'):
            require_ready({'ready':False,'connected':False,'error':None})
        require_ready({'ready':True,'connected':True})
if __name__=='__main__':unittest.main()
