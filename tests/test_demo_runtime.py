import json
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.demo_runtime import DemoRuntime, choose_free_port
from src.generate_dataset import load_wholesale_hourly


class DemoRuntimeTests(unittest.TestCase):
    def test_occupied_and_excluded_ports_are_not_reused(self):
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen(1)
            port = occupied.getsockname()[1]
            self.assertNotEqual(choose_free_port(port), port)
            self.assertNotEqual(choose_free_port(port, {port}), port)

    def test_invalid_ports_rejected(self):
        for port in [0, -1, 65536, True, 1883.5]:
            with self.assertRaises(ValueError):
                choose_free_port(port)

    def test_cleanup_stops_only_owned_handles(self):
        unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
        owned = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
        demo = DemoRuntime()
        demo.processes['subscriber'] = owned
        try:
            demo.stop()
            self.assertIsNotNone(owned.poll())
            self.assertIsNone(unrelated.poll())
            demo.stop()  # Safe for a repeated cleanup cell.
        finally:
            unrelated.terminate()
            unrelated.wait(timeout=5)

    def test_wholesale_cache_does_not_gain_verified_origin(self):
        from datetime import datetime, timedelta
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            start = datetime(2026, 9, 15)
            lines = ['REGION,SETTLEMENTDATE,RRP'] + [
                'NSW1,'+(start+timedelta(minutes=5*i)).strftime('%Y/%m/%d %H:%M:%S')+',100'
                for i in range(1, 13)]
            (path/'PRICE_AND_DEMAND_202609_NSW1.csv').write_text('\n'.join(lines)+'\n')
            (path/'source_provenance.json').write_text(json.dumps({'independently_verified': False}))
            load_wholesale_hourly(start, start+timedelta(hours=1), 'NSW1', path)
            manifest = json.loads((path/'wholesale_manifest.json').read_text())
            self.assertIn('origin not independently verified', manifest['source'])
            self.assertFalse(manifest['input_provenance']['independently_verified'])


if __name__ == '__main__':
    unittest.main()
