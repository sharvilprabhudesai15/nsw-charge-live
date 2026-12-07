"""Create appendix schematics and a sharp export of a verified connector popup."""
from pathlib import Path
import hashlib,json,shutil,sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.station_labels import station_label
from src.station_popup import popup_html
REPORT=ROOT/'report'

def box(ax,x,y,text,width=1.3,height=.66,colour='#e9f2f7',dashed=False):
    patch=FancyBboxPatch((x,y),width,height,boxstyle='round,pad=.03,rounding_size=.05',
        linewidth=1,edgecolor='#536878',facecolor=colour,linestyle='--' if dashed else '-')
    ax.add_patch(patch);ax.text(x+width/2,y+height/2,text,ha='center',va='center',fontsize=9.4,color='#172b3a')

def arrow(ax,start,end):
    ax.add_patch(FancyArrowPatch(start,end,arrowstyle='-|>',mutation_scale=11,color='#536878',linewidth=1.3))

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
fig,ax=plt.subplots(figsize=(7.5,3.35));ax.set(xlim=(-.1,7.5),ylim=(-.15,3.2));ax.axis('off')
xs=[.05,1.56,3.07,4.58,6.09]
for x,text in zip(xs,['Assignment 1\ncharger catalogue','Station mapping\n430 DC sites','Generate prices,\nsessions, meters','Ordered JSONL\nprice changes','MQTT publisher\nQoS 1, >=0.1 s']):box(ax,x,2.2,text)
for i in range(4):arrow(ax,(xs[i]+1.33,2.53),(xs[i+1]-.04,2.53))
for x,text in zip(xs,['NSW Charge live\ndashboard\n5-second refresh','Local HTTP API\nread requests','DuckDB\nA1 + events','Subscriber\nValidate; commit','Mosquitto\nlocal broker']):box(ax,x,.65,text)
arrow(ax,(xs[-1]+.65,2.16),(xs[-1]+.65,1.37))
for i in range(4,0,-1):arrow(ax,(xs[i]-.04,.98),(xs[i-1]+1.33,.98))
ax.text(3.72,1.65,'The subscriber owns DuckDB and the read API; MQTT ACK follows commit.',
    ha='center',va='center',fontsize=9.2,color='#334155')
ax.text(3.72,.15,'Only received events drive the dashboard. Run IDs keep replays separate.',ha='center',fontsize=9.3,color='#334155')
fig.tight_layout(pad=.4);fig.savefig(REPORT/'appendix_architecture.png',dpi=400,facecolor='white');plt.close(fig)

fig,ax=plt.subplots(figsize=(7.5,2.5));ax.set(xlim=(-.1,7.5),ylim=(-.1,2.35));ax.axis('off')
labels=['Price update\nLatest tariff','Session start\nOccupy connector','Meter readings\nkW, kWh, SoC','Charge completion\nNested timestamp','Session end\nUnplug; release']
for i,(x,text) in enumerate(zip(xs,labels)):box(ax,x,1.35,text,dashed=i==3,colour='#f5f6f7' if i==3 else '#e9f2f7')
for i in range(4):arrow(ax,(xs[i]+1.33,1.68),(xs[i+1]-.04,1.68))
arrow(ax,(xs[1],.8),(xs[3]+1.3,.8));ax.text(4.0,.95,'Charging duration',ha='center',fontsize=9.5)
arrow(ax,(xs[1],.22),(xs[4]+1.3,.22));ax.text(4.5,.37,'Connected duration (includes idle time until unplug)',ha='center',fontsize=9.1)
fig.tight_layout(pad=.4);fig.savefig(REPORT/'appendix_lifecycle.png',dpi=400,facecolor='white');plt.close(fig)

snapshot=json.loads((ROOT/'validation/connector_demo_snapshot.json').read_text())
station=next(dict(s) for s in snapshot['stations'] if s['station_id']=='loc_a208e210af8307c18114')
station['station_name']=station_label(station)
markup=popup_html(station,snapshot['active'],snapshot['active_curves'],include_price_history=False)
# Remove only the on-screen scrolling bound, so every received detail prints.
markup=markup.replace('max-height:420px;overflow:auto;','max-height:none;overflow:visible;')
html=f'''<!doctype html><html><head><meta charset="utf-8"><title>Verified connector popup detail</title>
<style>*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:white}}
body{{width:1400px}}main{{width:350px;zoom:4;padding:10px;font-family:Arial,sans-serif;color:#172b3a}}
h1{{font-size:13px;margin:0 0 12px}}</style></head><body><main>
<h1>Received connector cards at Albury</h1>{markup}</main></body></html>'''
(REPORT/'appendix_connector.html').write_text(html)
shutil.copy2(ROOT/'validation/colour_map.png',REPORT/'appendix_colour_map.png')
manifest={'method':'400 dpi code-based schematics; genuine map screenshot cropped to its map bounds without resampling or altered values; popup HTML rendered at CSS zoom 4 from the verified received snapshot, with its scrolling bound removed for printing and the separate price panel omitted from this connector-focused figure.',
    'source_snapshots':{n:hashlib.sha256((ROOT/'validation'/n).read_bytes()).hexdigest() for n in ['colour_demo_snapshot.json','connector_demo_snapshot.json']},
    'schematics':['appendix_architecture.png','appendix_lifecycle.png'],'map_screenshot':'appendix_colour_map.png',
    'map_crop':{'path':'appendix_map_crop.png','method':'Fresh browser screenshot of the map element','resampled':False},
    'map_event_prefix':687,'connector_event_prefix':687,'run_id':'network-1min','presentation_only':True}
(ROOT/'validation/appendix_assets_provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Prepared two schematics, genuine map screenshot and connector popup HTML.')
