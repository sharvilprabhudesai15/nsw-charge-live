"""Prepare a fresh network demo and launch its four services in macOS Terminal."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from src.demo_runtime import choose_free_port
from src.event_store import initialise_database
from src.prepare_demo import prepare_network
from src.publisher import validate_delay
from src.settings import ROOT, Settings

WAIT_SCRIPT = '''import json, os, socket, sys, time
from urllib.request import urlopen
kind = sys.argv[1]
deadline = time.monotonic() + 90
last = ''
while time.monotonic() < deadline:
    try:
        if kind == 'broker':
            with socket.create_connection(('127.0.0.1', int(os.environ['MQTT_PORT'])), timeout=1): pass
        elif kind == 'subscriber':
            with urlopen(os.environ['API_URL']+'/health', timeout=2) as response: state=json.load(response)
            if not (state.get('ready') and state.get('connected')): raise RuntimeError(str(state))
        else:
            with urlopen(os.environ['EV_DASHBOARD_URL']+'/healthz', timeout=2) as response:
                if json.load(response).get('dashboard') != 'white-nsw-charge': raise RuntimeError('Dashboard is starting')
        break
    except Exception as error:
        last=str(error)
        time.sleep(.25)
else:
    raise SystemExit(f'{kind} startup timed out: {last}. Check the preceding Terminal window.')
if len(sys.argv)>2 and sys.argv[2]=='open':
    subprocess_result = __import__('subprocess').run(['/usr/bin/open', os.environ['EV_DASHBOARD_URL']])
    if subprocess_result.returncode: print('Open the printed dashboard URL manually.')
'''

def prepare(delay=.1):
    validate_delay(delay)
    for module in ['duckdb','paho.mqtt.client','streamlit','streamlit_folium','folium','plotly','pandas']:
        try: available=importlib.util.find_spec(module)
        except ModuleNotFoundError: available=None
        if available is None: raise RuntimeError(f'Missing {module}; install requirements.txt using {sys.executable}')
    broker=os.getenv('MOSQUITTO_BIN') or shutil.which('mosquitto')
    if not broker:
        broker=next((str(p) for p in [Path('/opt/homebrew/sbin/mosquitto'),Path('/usr/local/sbin/mosquitto')] if p.is_file()),None)
    if not broker: raise RuntimeError('Install local Mosquitto or set MOSQUITTO_BIN before launching.')
    data=ROOT/'data/aemo_20260915'
    run=ROOT/'outputs/four_terminals'/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    run.mkdir(parents=True,exist_ok=False)
    ports=[]
    for preferred in [1883,8765,8501]: ports.append(choose_free_port(preferred,ports))
    mqtt_port,api_port,dashboard_port=ports
    database=run/'ev_streaming.duckdb'
    initialise_database(database,Settings().source_database,data/'stations.csv')
    events=run/'demo_events.jsonl'
    sample=prepare_network(data/'event_stream.jsonl',events,data/'stations.csv')
    run_id='four-terminals-'+run.name
    url=f'http://127.0.0.1:{dashboard_port}'
    config=run/'mosquitto.conf'
    config.write_text(f'listener {mqtt_port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
    environment={
        'DATABASE_PATH':str(database),'GENERATED_DIR':str(data),
        'MQTT_HOST':'127.0.0.1','MQTT_PORT':str(mqtt_port),
        'MQTT_TOPIC_PREFIX':'comp5339/group04/v2/'+run_id,
        'MQTT_USERNAME':'','MQTT_PASSWORD':'','MQTT_TLS':'false',
        'MQTT_BIND_ADDRESS':'127.0.0.1','API_PORT':str(api_port),
        'API_URL':f'http://127.0.0.1:{api_port}',
        'EV_DASHBOARD_URL':url,'STREAMLIT_GLOBAL_DEVELOPMENT_MODE':'false'}
    env_file=run/'environment.sh'
    env_file.write_text(''.join('export '+k+'='+shlex.quote(v)+'\n' for k,v in environment.items()))
    wait=run/'wait_for.py';wait.write_text(WAIT_SCRIPT)
    command=lambda *args:shlex.join(str(a) for a in args)
    python=sys.executable
    scripts=[]
    steps=[
        ('1 - MQTT broker',[command(broker,'-c',config,'-v')]),
        ('2 - Subscriber and database',[command(python,wait,'broker'),command(python,'-m','src.subscriber')]),
        ('3 - Dashboard',[
            command(python,wait,'subscriber'),
            command(python,wait,'dashboard','open')+' &',
            command(python,'website/serve_dashboard.py','--port',str(dashboard_port),'--api-url',environment['API_URL'],'--live','--no-browser','--strict-port')]),
        ('4 - Publisher and validation',[
            command(python,wait,'subscriber'),command(python,wait,'dashboard'),
            command(python,'-m','src.publisher','--events',events,'--run-id',run_id,'--delay',str(delay)),
            command(python,'-m','src.live_validate','--events',events,'--run-id',run_id,'--output',run/'live_validation.json'),
            command('echo','Replay complete. Keep windows 1-3 open to use the dashboard.')])]
    for i,(title,commands) in enumerate(steps,1):
        script=run/f'{i}_service.command'
        script.write_text('#!/bin/zsh\nset -eu\ncd '+shlex.quote(str(ROOT))+'\nsource '+shlex.quote(str(env_file))+
            '\nprintf '+shlex.quote('\033]0;'+title+'\007')+'\n'+command('echo',title)+'\n'+
            command('echo','Dashboard: '+url)+'\n'+'\n'.join(commands)+'\n')
        script.chmod(0o755);scripts.append(script)
    # Passing paths as argv avoids interpolating file paths into AppleScript code.
    applescript=run/'open_four.applescript'
    applescript.write_text('''on run argv
tell application "Terminal"
    activate
    repeat with servicePath in argv
        do script ("/bin/zsh " & quoted form of (contents of servicePath))
    end repeat
end tell
end run
''')
    manifest={'dashboard':url,'run_dir':str(run),'database':str(database),'run_id':run_id,
        'ports':{'broker':mqtt_port,'subscriber_api':api_port,'dashboard':dashboard_port},
        'sample':sample,'scripts':[str(p) for p in scripts],'applescript':str(applescript)}
    (run/'run_manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--delay',type=float,default=.1)
    parser.add_argument('--prepare-only',action='store_true',help='Check dependencies and create scripts without opening Terminal')
    args=parser.parse_args()
    if not args.prepare_only and sys.platform!='darwin':parser.error('Four Terminal windows require macOS.')
    info=prepare(args.delay)
    print(json.dumps(info,indent=2),flush=True)
    if not args.prepare_only:
        subprocess.run(['/usr/bin/osascript',info['applescript'],*info['scripts']],check=True)
        print('Four Terminal windows opened. The dashboard opens after startup. Stop publisher, dashboard, subscriber, then broker with Ctrl-C.')

if __name__=='__main__':main()
