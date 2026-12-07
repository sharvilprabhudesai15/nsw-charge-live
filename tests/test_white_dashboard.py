"""The white dashboard must read only its configured local owner API."""
import importlib.util
import json
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen
from src.settings import ROOT

spec = importlib.util.spec_from_file_location('white_server', ROOT/'website/serve_dashboard.py')
white = importlib.util.module_from_spec(spec)
spec.loader.exec_module(white)


class WhiteDashboardTests(unittest.TestCase):
    def test_remote_targets_and_credentials_rejected(self):
        for target in ['https://example.com:443', 'http://example.com:8765',
                       'http://user:secret@127.0.0.1:8765', 'http://127.0.0.1:8765/path',
                       'http://127.0.0.1:8765?target=external', 'http://127.0.0.1']:
            with self.assertRaises(ValueError):
                white.local_api_url(target)
        self.assertEqual(white.local_api_url('http://127.0.0.1:8765/'), 'http://127.0.0.1:8765')

    def test_selected_run_is_encoded_and_no_saved_data_is_returned_on_failure(self):
        paths = []
        class API(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                value = {'ready': True, 'connected': True} if self.path=='/health' else ({'run_id':'live & / run','runs':[]} if self.path.startswith('/snapshot') else {'hourly':[]})
                body=json.dumps(value).encode();self.send_response(200);self.end_headers();self.wfile.write(body)
            def log_message(self,*args):pass
        api=ThreadingHTTPServer(('127.0.0.1',0),API)
        api_thread=threading.Thread(target=api.serve_forever,daemon=True);api_thread.start()
        server=ThreadingHTTPServer(('127.0.0.1',0),white.make_handler(ROOT/'website/nsw-ev-dashboard/dist',f'http://127.0.0.1:{api.server_port}',True))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(url+'/api/config') as response:self.assertTrue(json.load(response)['default_live'])
            with urlopen(url+'/api/live?run_id=live+%26+%2F+run') as response:body=json.load(response)
            self.assertEqual(body['snapshot']['run_id'],'live & / run')
            self.assertIn('/snapshot?run_id=live+%26+%2F+run',paths)
            self.assertIn('/analytics?run_id=live+%26+%2F+run',paths)
            api.shutdown();api.server_close();api_thread.join()
            with self.assertRaises(HTTPError) as error:urlopen(url+'/api/live')
            self.assertEqual(error.exception.code,503)
            self.assertNotIn('snapshot',json.load(error.exception))
        finally:
            server.shutdown();server.server_close();thread.join()
            api.server_close()
