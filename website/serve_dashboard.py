#!/usr/bin/env python3
"""Serve the NSW Charge live dashboard and bridge its live reads to the local subscriber API."""
import argparse
import errno
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler
import webbrowser


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def local_api_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'}
            or parsed.username or parsed.password or parsed.path not in {'', '/'}
            or parsed.query or parsed.fragment):
        raise ValueError('Subscriber API must be an HTTP loopback origin, such as http://127.0.0.1:8765')
    if not parsed.port or not 1 <= parsed.port <= 65535:
        raise ValueError('Subscriber API needs a valid port')
    return value.rstrip('/')


def make_handler(directory, api_url, default_live=False):
    class Handler(SimpleHTTPRequestHandler):
        def json_response(self, body, status=200):
            payload = json.dumps(body, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def read_api(self, path, **params):
            query = '?' + urlencode(params) if params else ''
            with build_opener(NoRedirect()).open(api_url + path + query, timeout=8) as response:
                return json.load(response)

        def do_GET(self):
            parsed = urlsplit(self.path)
            if parsed.path == '/healthz':
                self.json_response({'status': 'ok', 'dashboard': 'white-nsw-charge'})
            elif parsed.path == '/api/config':
                self.json_response({'default_live': default_live, 'refresh_seconds': 5})
            elif parsed.path == '/api/live':
                try:
                    query = parse_qs(parsed.query)
                    health = self.read_api('/health')
                    run_id = query.get('run_id', [''])[0]
                    snapshot = self.read_api('/snapshot', **({'run_id': run_id} if run_id else {}))
                    analytics = self.read_api('/analytics', run_id=snapshot['run_id']) if snapshot.get('run_id') else {'hourly': [], 'top_stations': [], 'deliveries': []}
                    self.json_response({'health': health, 'snapshot': snapshot, 'analytics': analytics})
                except Exception:
                    self.json_response({'error': 'Subscriber unavailable. Start the notebook or live MQTT demo, or select Saved evidence.'}, 503)
            elif parsed.path.startswith('/api/'):
                self.json_response({'error': 'Unknown dashboard endpoint'}, 404)
            else:
                super().do_GET()

    return partial(Handler, directory=str(directory))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8502, help='Local port (default 8502)')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--api-url', default=os.getenv('API_URL', 'http://127.0.0.1:8765'))
    parser.add_argument('--live', action='store_true', help='Open in live MQTT mode; saved examples stay available')
    parser.add_argument('--strict-port', action='store_true', help='Fail if the requested port is busy (for managed demos)')
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('--port must be between 0 and 65535')
    try:
        api_url = local_api_url(args.api_url)
    except ValueError as error:
        parser.error(str(error))
    directory = Path(__file__).resolve().parent / 'nsw-ev-dashboard' / 'dist'
    if not (directory / 'index.html').is_file():
        parser.error('Keep this launcher with nsw-ev-dashboard/dist.')
    handler = make_handler(directory, api_url, args.live)
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), handler)
    except OSError as error:
        if error.errno != errno.EADDRINUSE or args.port == 0 or args.strict_port:
            raise
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    url = f'http://127.0.0.1:{server.server_port}/'
    print(f'NSW Charge dashboard: {url}', flush=True)
    print('Keep this terminal open. Control+C stops the website. Street maps require internet.', flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nDashboard stopped.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
