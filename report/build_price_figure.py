"""Sharp publication figure from saved, received MQTT API data."""
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
NSW=ZoneInfo("Australia/Sydney")

def local_time(value):
    instant=datetime.fromisoformat(str(value).replace("Z","+00:00"))
    return (instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)).astimezone(NSW)
import hashlib,json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as dates

ROOT=Path(__file__).resolve().parents[1]
station=json.loads((ROOT/'validation/combined_selected_station.json').read_text())
history=json.loads((ROOT/'validation/combined_analytics.json').read_text())
points=station['price_history']
t=[local_time(p['effective_ts']) for p in points]
hours=history['hourly'];ht=[local_time(p['hour']) for p in hours]
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.grid':True,'grid.alpha':.18})
fig,axes=plt.subplots(1,2,figsize=(7.5,3.15),layout='constrained')
axes[0].step(t,[p['price_per_kwh'] for p in points],where='post',color='#0369a1',label='Simulated tariff')
axes[0].plot(t,[p['price_per_kwh'] for p in points],'o',color='#0369a1',markersize=3)
axes[0].scatter(t,[p['wholesale_per_kwh'] for p in points],color='#b45309',s=15,label='Wholesale at updates')
lower=min(0,min(p['wholesale_per_kwh'] for p in points)-.02)
axes[0].set(title='Selected station price events',ylabel='AUD/kWh',xlabel='Event time (NSW)',ylim=(lower,.8))
axes[0].legend(loc='center left',fontsize=8,frameon=False)
axes[1].bar(ht,[r['session_starts'] for r in hours],width=.032,color='#a6ccef',label='Session starts')
axes[1].set(title='Network replay by hour',ylabel='Received session starts',xlabel='Simulated hour (NSW)')
price_axis=axes[1].twinx()
price_axis.plot(ht,[r['avg_price'] for r in hours],color='#b91c1c',label='Mean tariff',linewidth=1.8)
price_axis.set_ylabel('Tariff (AUD/kWh)',color='#b91c1c');price_axis.tick_params(axis='y',labelcolor='#b91c1c');price_axis.grid(False)
axes[1].legend(loc='upper left',fontsize=8,frameon=False);price_axis.legend(loc='upper right',fontsize=8,frameon=False)
for ax in axes:
 ax.xaxis.set_major_locator(dates.AutoDateLocator(minticks=3,maxticks=4,tz=NSW))
 ax.xaxis.set_major_formatter(dates.DateFormatter('%d %b\n%H:%M',tz=NSW))
 ax.tick_params(labelsize=9)
out=ROOT/'report/received_price_analytics.png'
fig.savefig(out,dpi=400,facecolor='white');fig.savefig(out.with_suffix('.svg'),facecolor='white');plt.close(fig)
(ROOT/'validation/price_figure_provenance.json').write_text(json.dumps({
 'source':'Actual subscriber API snapshots from 1,257-event network-1min MQTT run',
 'station':station['station_address'],'price_events':len(points),'hourly_rows':len(hours),
 'price_scope':'Wholesale values only at received price update timestamps; no missing wholesale hours are interpolated.',
 'hourly_scope':'Latest received station prices carried forward to each hour start; mean excludes unknown prices.',
 'display_timezone':'Australia/Sydney','storage_timezone':'UTC',
 'path':out.name,'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'dpi':400,
 'effective_dpi_at_450pt':480},indent=2)+'\n')
print(out)
