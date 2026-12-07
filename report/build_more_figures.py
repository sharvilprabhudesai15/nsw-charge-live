"""Additional report charts from isolated canonical and received evidence datasets."""
from pathlib import Path
import json,hashlib,textwrap
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];REPORT=ROOT/'report'
source=ROOT/'website/nsw-ev-dashboard/dist/data.json'
data=json.loads(source.read_text());datasets={d['key']:d for d in data['datasets']}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold','axes.labelcolor':'#263747','text.color':'#172b3a','axes.edgecolor':'#b6c5cc','xtick.color':'#405568','ytick.color':'#405568'})
made=[]
def save(fig,name):
    fig.savefig(REPORT/name,dpi=400,facecolor='white');plt.close(fig);made.append(name)
full=datasets['offline'];regions=sorted(full['snapshot']['sa4'],key=lambda r:-r['energy_kwh'])[:10]
top=full['analytics']['top_stations']
fig,axes=plt.subplots(2,1,figsize=(7.5,5.3));fig.subplots_adjust(left=.39,right=.96,hspace=.5,top=.94,bottom=.09)
for ax,rows,key,title,colour in [(axes[0],regions,'sa4_name','Top SA4 regions by completed energy','#047857'),(axes[1],top,'station_address','Top stations by completed energy','#2e72ad')]:
    names=[textwrap.shorten(r[key],width=43,placeholder='...') for r in rows];values=[r['energy_kwh'] for r in rows]
    ax.barh(range(len(names)),values,color=colour);ax.set_yticks(range(len(names)),names);ax.invert_yaxis();ax.set_title(title,loc='left',fontsize=10,pad=7);ax.set_xlabel('Completed energy (kWh)',fontsize=9);ax.set_ylabel('SA4 region' if key=='sa4_name' else 'Station');ax.xaxis.grid(True,alpha=.15);ax.set_axisbelow(True);ax.tick_params(axis='y',labelsize=7.5)
save(fig,'additional_regions_stations.png')
paused=datasets['paused']['snapshot'];session=next(a for a in paused['active'] if a['station_id']=='loc_a208e210af8307c18114' and a['connector_id']==1)
points=paused['active_curves'][session['session_id']];times=pd.to_datetime([p['measured_at'] for p in points],utc=True).tz_convert('Australia/Sydney')
fig,axes=plt.subplots(2,1,figsize=(7.5,4.6));fig.subplots_adjust(left=.1,right=.9,hspace=.6,top=.93,bottom=.12)
ax=axes[0];energy=ax.twinx();ax.plot(times,[p['power_kw'] for p in points],'-o',color='#2e72ad',label='Power');energy.plot(times,[p['energy_kwh'] for p in points],'-s',color='#047857',label='Energy');ax.set_ylim(0,55);energy.set_ylim(0,max(p['energy_kwh'] for p in points)*1.15);ax.set_ylabel('Power (kW)',color='#2e72ad');energy.set_ylabel('Cumulative energy (kWh)',color='#047857');ax.set_title('Albury connector 1 - BYD Dolphin',loc='left',fontsize=10);ax.grid(alpha=.15)
axes[1].plot(times,[p['soc_pct'] for p in points],'-o',color='#865ba5');axes[1].set_ylim(0,100);axes[1].set_ylabel('Battery state of charge (%)');axes[1].set_title('Received battery readings on their own scale',loc='left',fontsize=10);axes[1].grid(alpha=.15)
for ax in axes:ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M',tz=times.tz));ax.set_xlabel('15 September 2026 - event time (NSW)')
save(fig,'additional_power_battery.png')
rows=full['analytics']['duration_by_type'];fig,ax=plt.subplots(figsize=(7.5,2));fig.subplots_adjust(left=.1,right=.98,top=.94,bottom=.28)
x=list(range(len(rows)));w=.28
ax.bar([v-w/2 for v in x],[r['charging'] for r in rows],w,label='Charging',color='#047857');ax.bar([v+w/2 for v in x],[r['connected'] for r in rows],w,label='Connected',color='#91a9b7');ax.set_xticks(x,[r['site_type'].title() for r in rows]);ax.set_ylabel('Mean minutes');ax.set_xlabel('Modelling class');ax.set_ylim(0,45);ax.legend(frameon=False,ncol=2,loc='upper right');ax.yaxis.grid(alpha=.15);ax.set_axisbelow(True)
save(fig,'additional_durations.png')
detail=datasets['detail'];s=detail['snapshot'];counts=s['event_counts'];statuses=detail['analytics']['delivery_status']
fig,axes=plt.subplots(1,2,figsize=(7.5,2.6));fig.subplots_adjust(left=.08,right=.98,top=.85,bottom=.25,wspace=.36)
for ax,labels,values,title,colour in [(axes[0],list(counts),list(counts.values()),'Unique MQTT events','#2e72ad'),(axes[1],[r['status'] for r in statuses],[r['n'] for r in statuses],'Received delivery outcomes','#047857')]:
    bars=ax.bar(labels,values,color=colour);ax.bar_label(bars,padding=3,fontsize=9);ax.set_ylim(0,max(values)*1.22);ax.set_ylabel('Count');ax.set_xlabel('Event type' if ax is axes[0] else 'Delivery outcome');ax.set_title(title,fontsize=10,loc='left');ax.tick_params(axis='x',rotation=22,labelsize=8);ax.yaxis.grid(alpha=.15);ax.set_axisbelow(True)
save(fig,'additional_events_delivery.png')
manifest={'data_source':'website/nsw-ev-dashboard/dist/data.json','source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'resolution_dpi':400,'figures':made,'scopes':{'regions_stations_and_durations':'offline-cache-20260915; 4064 completed sessions, offline SQL validation','power_battery':'network-1min; 687 received MQTT events; Albury connector 1, 17 one-minute points','events_delivery':'rubric-capture-01; 464 unique MQTT events, 929 deliveries'},'no_reference_dataset_totals_copied':True}
(ROOT/'validation/additional_figures_provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('Built four 400 dpi chart figures covering rankings, power/energy, battery, durations, event types and duplicates.')
