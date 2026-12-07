"""Bounded real-broker check in an isolated temporary DB/topic; no dashboard/browser claim."""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile,threading,time,uuid
from collections import Counter
from dataclasses import replace
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
from src.event_store import EventStore,initialise_database
from src.publisher import publish
from src.settings import Settings,load_env_file,ROOT
from src.subscriber import MqttIngestor,make_handler

def main():
    load_env_file();p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'validation/real_mqtt_smoke.json');a=p.parse_args()
    settings=Settings();run='smoke-'+uuid.uuid4().hex[:10]
    with tempfile.TemporaryDirectory(prefix='group04-mqtt-') as d:
        folder=Path(d);database=folder/'smoke.duckdb';events=folder/'demo_events.jsonl'
        shutil.copy2(settings.generated_dir/'demo_events.jsonl',events)
        initialise_database(database,settings.source_database,settings.generated_dir/'stations.csv')
        store=EventStore(database)
        settings=replace(settings,database_path=database,topic_prefix=settings.topic_prefix+'/validation/'+run)
        ingestor=MqttIngestor(settings,store)
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(store,ingestor))
        settings=replace(settings,api_port=server.server_address[1],api_url=f'http://127.0.0.1:{server.server_address[1]}')
        server_thread=threading.Thread(target=server.serve_forever,daemon=True);server_thread.start()
        observations={'peak_active':0,'max_received_curve_points':0,'growing_sessions':set()};sizes={};stop=threading.Event()
        def observe():
            while not stop.is_set():
                snapshot=store.snapshot(run);observations['peak_active']=max(observations['peak_active'],snapshot['metrics']['active_sessions'])
                for session in snapshot['active']:
                    sid=session['session_id'];size=len(store.curve(run,sid));observations['max_received_curve_points']=max(observations['max_received_curve_points'],size)
                    if sizes.get(sid,0)>0 and size>sizes[sid]:observations['growing_sessions'].add(sid)
                    sizes[sid]=size
                stop.wait(.25)
        observer=threading.Thread(target=observe,daemon=True)
        try:
            ingestor.start();observer.start()
            first=publish(events,settings,run,delay=.1)
            environment={**os.environ,'API_URL':settings.api_url,'API_PORT':str(settings.api_port)}
            command=[sys.executable,'-m','src.live_validate','--events',str(events),'--run-id',run,'--output',str(folder/'first.json')]
            subprocess.run(command,check=True,env=environment,capture_output=True,text=True)
            before=store.snapshot(run)['metrics']
            second=publish(events,settings,run,delay=.1)
            subprocess.run(command+['--minimum-deliveries',str(first+second)],check=True,env=environment,capture_output=True,text=True)
            after=store.snapshot(run)['metrics']
            assert before['unique_events']==after['unique_events']==first
            assert before['completed_sessions']==after['completed_sessions']
            assert after['deliveries']==first+second
            assert observations['peak_active']>0 and observations['growing_sessions']
            stop.set();observer.join()
            result={'status':'passed','transport':'real local MQTT broker, QoS 1',
                'first_publish_messages':first,'duplicate_replay_messages':second,
                'metrics_after_first_replay':before,'metrics_after_duplicate_replay':after,
                'event_counts':store.snapshot(run)['event_counts'],
                'peak_active_sessions_observed':observations['peak_active'],
                'maximum_curve_points_observed_while_active':observations['max_received_curve_points'],
                'sessions_with_observed_curve_growth':len(observations['growing_sessions']),
                'first_validation':json.loads((folder/'first.json').read_text()),
                'scope':'Actual MQTT publisher/broker/subscriber/API/storage and meter-curve data; no browser rendering or real-AEMO claim',
                'isolation':'Separate temporary DB and unique MQTT topic namespace; user subscriber and main DB left running/unchanged'}
            a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2,default=str));print(json.dumps(result,indent=2,default=str))
        finally:
            stop.set()
            if observer.is_alive():observer.join()
            ingestor.client.unsubscribe(settings.topic_prefix+'/+')
            ingestor.stop();server.shutdown();server.server_close();server_thread.join();store.close()
if __name__=='__main__':main()
