"""Single DuckDB owner: MQTT ingestion plus a loopback read API for Streamlit."""
from __future__ import annotations
import argparse, hashlib, json, logging, signal, threading, uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from src.event_store import EventStore, initialise_database
from src.settings import Settings,load_env_file
LOG=logging.getLogger(__name__)

class MqttIngestor:
    def __init__(self,settings,store):
        import paho.mqtt.client as mqtt
        self.settings=settings; self.store=store; self.ready=threading.Event(); self.connected=False; self.error=None
        self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='group04-sub-'+hashlib.sha256(settings.topic_prefix.encode()).hexdigest()[:12],clean_session=False,manual_ack=True)
        if settings.username: self.client.username_pw_set(settings.username,settings.password)
        if settings.tls: self.client.tls_set()
        self.client.reconnect_delay_set(min_delay=1,max_delay=15)
        self.client.on_connect=self._connect; self.client.on_subscribe=self._subscribe
        self.client.on_connect_fail=self._connect_fail
        self.client.on_disconnect=self._disconnect; self.client.on_message=self._message
    def _connect(self,client,_user,_flags,reason,_props):
        self.connected=reason==0
        if reason!=0: self.error=f'CONNACK rejected: {reason}'; return
        self.error=None; client.subscribe(self.settings.topic_prefix+'/+',qos=1)
    def _subscribe(self,_client,_user,_mid,reasons,_props):
        if any(r.is_failure for r in reasons): self.error=f'SUBACK rejected: {reasons}'; return
        self.ready.set(); LOG.info('READY: subscription acknowledged; start publisher now')
    def _connect_fail(self,_client,_user):
        self.connected=False; self.ready.clear()
        self.error=(f'TCP connection to {self.settings.broker_host}:{self.settings.broker_port} failed '
                    f'(source {self.settings.mqtt_bind_address or "automatic"}); check broker and binding settings')
        LOG.warning('%s; reconnecting',self.error)
    def _disconnect(self,_client,_user,_flags,reason,_props):
        self.connected=False; self.ready.clear()
        if reason!=0: self.error=f'disconnected: {reason}; reconnecting'
    def _message(self,client,_user,msg):
        try:
            status=self.store.ingest(msg.payload,msg.topic,retained=msg.retain,transport='mqtt')
            client.ack(msg.mid,msg.qos)  # ACK only after transaction (including invalid delivery log).
            if status=='invalid': LOG.warning('Invalid delivery recorded on %s',msg.topic)
        except Exception:
            self.error='Storage failed; message not acknowledged. See service log.'
            LOG.exception('Persistence failed')
    def start(self):
        self.client.connect_async(self.settings.broker_host,self.settings.broker_port,60,
                                  bind_address=self.settings.mqtt_bind_address)
        self.client.loop_start()
    def stop(self):
        self.client.disconnect(); self.client.loop_stop(); self.ready.clear()

def make_handler(store,ingestor):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u=urlsplit(self.path); q=parse_qs(u.query)
            try:
                if u.path=='/health': result={'ready':ingestor.ready.is_set(),'connected':ingestor.connected,'error':ingestor.error}
                elif u.path=='/snapshot': result=store.snapshot(q.get('run_id',[None])[0])
                elif u.path=='/curve': result=store.curve(q.get('run_id',[''])[0],q.get('session_id',[''])[0])
                elif u.path=='/station-sessions': result=store.station_sessions(q.get('run_id',[''])[0],q.get('station_id',[''])[0])
                elif u.path=='/analytics': result=store.analytics(q.get('run_id',[''])[0])
                else: self.send_error(404); return
                data=json.dumps(result,default=str,allow_nan=False).encode()
                self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data)))
                self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
            except Exception as e: LOG.exception('API failed'); self.send_error(500,str(e))
        def log_message(self,*args): pass
    return Handler

def main():
    load_env_file(); s=Settings(); p=argparse.ArgumentParser(description=__doc__); p.add_argument('--initialise',action='store_true'); a=p.parse_args()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    if a.initialise: initialise_database(s.database_path,s.source_database,s.generated_dir/'stations.csv')
    store=EventStore(s.database_path); ingestor=MqttIngestor(s,store)
    server=ThreadingHTTPServer(('127.0.0.1',s.api_port),make_handler(store,ingestor))
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    stopped=threading.Event()
    for sig in [signal.SIGINT,signal.SIGTERM]: signal.signal(sig,lambda *_:stopped.set())
    try: ingestor.start(); LOG.info('Owner API on %s; waiting for broker SUBACK',s.api_url); stopped.wait()
    finally: ingestor.stop(); server.shutdown(); server.server_close(); thread.join(); store.close()
if __name__=='__main__': main()
