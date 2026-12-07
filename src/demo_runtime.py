"""Notebook-friendly isolated demo runtime.

Each launch uses a fresh A1 database copy and separate ports/topic. Only processes
created by this object are stopped. Ingestion does not depend on an open browser.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

from src.event_store import initialise_database
from src.settings import ROOT, Settings
from src.prepare_demo import prepare_network


def choose_free_port(preferred, excluded=()):
    if isinstance(preferred, bool) or not isinstance(preferred, int) or not 1 <= preferred <= 65535:
        raise ValueError('Port must be an integer between 1 and 65535')
    candidates = [preferred] if preferred not in excluded else []
    for candidate in candidates + [0] * 20:
        try:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', candidate))
                selected = sock.getsockname()[1]
                if selected not in excluded:
                    return selected
        except OSError:
            if candidate == 0:
                raise
    raise RuntimeError('Could not choose distinct loopback ports')


class DemoRuntime:
    def __init__(self, data_dir=None, run_dir=None, mode='network'):
        if mode not in {'network','station'}:raise ValueError('Demo mode must be network or station')
        self.mode=mode
        self.data_dir = Path(data_dir or ROOT/'data/aemo_20260915').resolve()
        self.run_dir = Path(run_dir or ROOT/'outputs/runs'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')).resolve()
        self.processes = {}
        self.logs = []
        self.environment = None
        self.run_id = 'notebook-demo'

    def _launch(self, name, arguments):
        log = (self.run_dir/f'{name}.log').open('a', buffering=1)
        self.logs.append(log)
        process = subprocess.Popen(arguments, cwd=ROOT, env=self.environment, stdout=log, stderr=subprocess.STDOUT)
        self.processes[name] = process
        return process

    def _wait(self, probe, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for name, process in self.processes.items():
                if process.poll() is not None:
                    raise RuntimeError(f'{name} stopped; inspect {self.run_dir/name}.log')
            try:
                if probe():
                    return
            except (OSError, ValueError):
                pass
            time.sleep(.2)
        raise TimeoutError(f'Service startup timed out; inspect logs in {self.run_dir}')

    @staticmethod
    def _port_ready(port):
        with socket.create_connection(('127.0.0.1', port), timeout=.5):
            return True

    def _subscribed(self):
        with urlopen(self.api_url+'/health', timeout=2) as response:
            health = json.load(response)
        return health.get('connected') and health.get('ready')

    def start(self, dashboard=True):
        if self.processes:
            raise RuntimeError('This demo already started; call stop() before another start')
        broker = os.getenv('MOSQUITTO_BIN') or shutil.which('mosquitto')
        if not broker:
            broker = next((str(p) for p in [Path('/opt/homebrew/sbin/mosquitto'), Path('/usr/local/sbin/mosquitto')] if p.is_file()), None)
        if not broker:
            raise RuntimeError('Install Mosquitto or set MOSQUITTO_BIN to its executable. The manual Docker workflow is in README.md.')
        source=self.data_dir/('event_stream.jsonl' if self.mode=='network' else 'demo_events.jsonl')
        if not source.is_file():raise FileNotFoundError(source)
        # Never reuse or reset a prior demo directory or a packaged database.
        self.run_dir.mkdir(parents=True, exist_ok=False)
        self.events = self.run_dir/'demo_events.jsonl'
        if self.mode=='network':
            self.demo_summary=prepare_network(source,self.events,self.data_dir/'stations.csv')
        else:
            shutil.copy2(source,self.events)
            self.demo_summary={'mode':'station','map_stations':1,'events':sum(1 for _ in self.events.open())}
        for port_name, preferred in [('mqtt_port', 1883), ('api_port', 8765), ('dashboard_port', 8501)]:
            used = {getattr(self, name) for name in ['mqtt_port', 'api_port', 'dashboard_port'] if hasattr(self, name)}
            setattr(self, port_name, choose_free_port(preferred, used))
        self.api_url = f'http://127.0.0.1:{self.api_port}'
        self.url = f'http://127.0.0.1:{self.dashboard_port}'
        self.database = self.run_dir/'ev_streaming.duckdb'
        initialise_database(self.database, Settings().source_database, self.data_dir/'stations.csv')
        config = self.run_dir/'mosquitto.conf'
        config.write_text(f'listener {self.mqtt_port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
        self.environment = {**os.environ,
            'DATABASE_PATH': str(self.database), 'GENERATED_DIR': str(self.data_dir),
            'MQTT_HOST': '127.0.0.1', 'MQTT_PORT': str(self.mqtt_port),
            'MQTT_TOPIC_PREFIX': 'comp5339/group04/v2/notebook/'+self.run_dir.name,
            'MQTT_USERNAME': '', 'MQTT_PASSWORD': '', 'MQTT_TLS': 'false',
            'MQTT_BIND_ADDRESS': '127.0.0.1', 'API_PORT': str(self.api_port),
            'API_URL': self.api_url, 'STREAMLIT_GLOBAL_DEVELOPMENT_MODE': 'false'}
        try:
            self._launch('broker', [broker, '-c', str(config)])
            self._wait(lambda: self._port_ready(self.mqtt_port))
            self._launch('subscriber', [sys.executable, '-m', 'src.subscriber'])
            self._wait(self._subscribed)
            if dashboard:
                self._launch('dashboard', [sys.executable, 'website/serve_dashboard.py',
                    '--port', str(self.dashboard_port), '--api-url', self.api_url,
                    '--live', '--no-browser', '--strict-port'])
                self._wait(lambda: self._port_ready(self.dashboard_port))
            (self.run_dir/'run_manifest.json').write_text(json.dumps({
                'data_dir': str(self.data_dir), 'database': str(self.database), 'run_id': self.run_id,
                'api_url': self.api_url, 'dashboard_url': self.url,
                'demo':self.demo_summary,
                'source_generation': json.loads((self.data_dir/'generation_manifest.json').read_text())}, indent=2))
        except BaseException:
            self.stop()
            raise
        return {'dashboard': self.url, 'run_dir': str(self.run_dir), 'database': str(self.database),'demo':self.demo_summary}

    def publish(self, delay=.1, start_index=0, limit=None):
        if not self.environment or not self.processes or not self._subscribed():
            raise RuntimeError('Start this demo and wait for the subscriber before publishing')
        command = [sys.executable, '-m', 'src.publisher', '--events', str(self.events),
            '--run-id', self.run_id, '--delay', str(delay), '--start-index', str(start_index)]
        if limit is not None:
            command += ['--limit', str(limit)]
        subprocess.run(command, cwd=ROOT, env=self.environment, check=True)

    def validate(self, minimum_deliveries=0):
        output = self.run_dir/'live_validation.json'
        subprocess.run([sys.executable, '-m', 'src.live_validate', '--events', str(self.events),
            '--run-id', self.run_id, '--minimum-deliveries', str(minimum_deliveries),
            '--output', str(output)], cwd=ROOT, env=self.environment, check=True)
        return json.loads(output.read_text())

    def stop(self):
        # Only this object's Popen handles are owned; never discover/kill by port or name.
        for name in ['dashboard', 'subscriber', 'broker']:
            process = self.processes.get(name)
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        self.processes.clear()
        for log in self.logs:
            log.close()
        self.logs.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT/'data/aemo_20260915')
    parser.add_argument('--delay', type=float, default=.1)
    parser.add_argument('--mode',choices=['network','station'],default='network',help='Network: all map locations and sampled sessions; station: one-minute report-detail replay')
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    demo = DemoRuntime(args.data_dir,mode=args.mode)
    try:
        print(json.dumps(demo.start(), indent=2), flush=True)
        if not args.no_browser:
            import webbrowser
            webbrowser.open(demo.url)
        demo.publish(args.delay)
        demo.validate()
        print('Demo remains open. Press Ctrl-C to stop its services.', flush=True)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        demo.stop()


if __name__ == '__main__':
    main()
