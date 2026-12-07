"""Streamlit/Folium dashboard querying the MQTT database owner, never opening DuckDB."""
from __future__ import annotations
import html,json
from urllib.parse import urlencode
from urllib.request import urlopen
import folium
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium
from src.settings import Settings,load_env_file
from src.station_labels import station_label
from src.station_popup import popup_html
from src.display_time import format_nsw
from src.station_selection import preferred_station
from src.live_map import base_map, stable_map_ids, TrackPopup, ViewCommand, marker_colour, PruneReplacedLayers
load_env_file(); settings=Settings()
st.set_page_config(page_title='NSW Charge live dashboard',layout='wide')
st.title('NSW Charge live dashboard (Streamlit)')
st.caption('Synthetic charging activity at Assignment 1 locations. Display times use NSW local time (Australia/Sydney); stored events remain UTC.')

def get(path,**query):
    with urlopen(settings.api_url+path+('?' + urlencode(query) if query else ''),timeout=15) as r: return json.load(r)

def display_rows(rows):
    frame=pd.DataFrame(rows)
    for column in frame.columns:
        if column.endswith(('_ts','_at')):
            frame[column]=frame[column].map(lambda value: format_nsw(value) if pd.notna(value) and value else '')
    return frame

def label_time(value):
    if not value: return 'No event received'
    return format_nsw(value)

@st.fragment(run_every=5)
def live():
    if st.session_state.get('pending_station'):
        st.session_state['station']=st.session_state.pop('pending_station')
        st.session_state['station_selected_by_user']=True
    try:
        health=get('/health'); initial=get('/snapshot',**({'run_id':st.session_state['run']} if st.session_state.get('run') else {}))
    except Exception as ex:
        st.error(f'Subscriber API unavailable: {ex}. Start python -m src.subscriber; the dashboard does not open the database.'); return
    st.caption(('MQTT connected - subscription ready' if health['ready'] else 'MQTT disconnected / waiting for SUBACK') + (f" | {health['error']}" if health.get('error') else ''))
    runs=initial['runs']; options=[r['run_id'] for r in runs]
    if not options:
        st.info('Subscriber ready; no run has arrived. Start the bounded publisher.'); return
    if st.session_state.get('run') not in options: st.session_state['run']=initial['run_id']
    run=st.selectbox('Replay run (metrics never combine reruns)',options,key='run')
    if st.session_state.get('station_selection_run')!=run:
        st.session_state['station_selection_run']=run
        st.session_state['station_selected_by_user']=False
        for key in ['map_view_command','session','last_map_click']:
            st.session_state.pop(key,None)
    data=initial if run==initial['run_id'] else get('/snapshot',run_id=run)
    metadata=next(r for r in runs if r['run_id']==run)
    if metadata['transport']!='mqtt': st.warning('OFFLINE validation run. These events did not pass through MQTT. Select a live MQTT run for the assessed demonstration.')
    generation=settings.generated_dir/'generation_manifest.json'
    if generation.exists() and 'SYNTHETIC' in json.loads(generation.read_text()).get('wholesale_source',''):
        st.warning('Packaged fixture uses synthetic wholesale inputs. Real AEMO retrieval must be completed before claiming Task 1 compliance.')
    elif generation.exists() and 'origin not independently verified' in json.loads(generation.read_text()).get('wholesale_source',''):
        st.caption('Wholesale input: teammate-supplied AEMO-format cache. Interval coverage is verified; independent source verification remains outstanding.')
    metrics=data['metrics']; cols=st.columns(5)
    for col,title,value in zip(cols,['Active sessions','Completed sessions','Completed energy (kWh)','Simulated revenue (AUD)','Unique application events'],[
        metrics['active_sessions'],metrics['completed_sessions'],f"{metrics['completed_energy_kwh']:.2f}",f"${metrics['simulated_revenue_aud']:.2f}",metrics['unique_events']]): col.metric(title,value)
    current=st.columns(4)
    current[0].metric('Average current tariff (AUD/kWh)','--' if metrics.get('average_current_price') is None else f"${metrics['average_current_price']:.2f}")
    current[1].metric('Occupied / reporting connectors',f"{metrics.get('occupied_connectors',0)} / {metrics.get('reporting_connectors',0)}")
    current[2].metric('Locations reporting',metrics.get('reporting_stations',0))
    current[3].metric('Energy in progress (kWh)',f"{metrics.get('in_progress_energy_kwh',0):.2f}")
    st.caption(f"Simulated event time: {label_time(metrics['last_event_ts'])} | Last receipt: {label_time(metrics['last_receipt_ts'])}")
    st.caption(f"All history for selected run; completed energy excludes active progress. Charging mean {metrics['mean_charging_minutes']:.1f} min; connected mean {metrics['mean_connected_minutes']:.1f} min. Deliveries {metrics['deliveries']}; invalid {metrics['invalid_deliveries']}.")
    stations=data['stations']
    for station in stations:
        station['station_name']=station_label(station)
    byid={r['station_id']:r for r in stations}; ids=list(byid)
    for session in data['recent']:
        session['station_name']=byid.get(session['station_id'],{}).get('station_name',station_label(session))
    st.session_state['station']=preferred_station(stations,data['active'],data['recent'],
        st.session_state.get('station'),st.session_state.get('station_selected_by_user',False))
    def station_changed():st.session_state['station_selected_by_user']=True
    selected=st.selectbox('Station (also select a marker)',ids,format_func=lambda sid:byid[sid]['station_name'],key='station',on_change=station_changed)
    received=[s for s in stations if s['received_event']]
    st.caption(f'{len(received)} of {len(stations)} locations have received events. Map state reflects this replay only.')
    red=sum(s['occupied']>=s['number_of_plugs'] for s in received)
    yellow=sum(0<s['occupied']<s['number_of_plugs'] for s in received)
    green=len(received)-red-yellow
    st.markdown(f'<div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:10px;font:14px sans-serif">'
        f'<span style="background:#047857;color:white;padding:7px 10px;border-radius:6px">Green - free: {green}</span>'
        f'<span style="background:#facc15;color:#172b3a;padding:7px 10px;border-radius:6px">Yellow - partly occupied: {yellow}</span>'
        f'<span style="background:#b91c1c;color:white;padding:7px 10px;border-radius:6px">Red - fully occupied: {red}</span></div>',unsafe_allow_html=True)
    if not metrics['active_sessions']:
        st.caption('No active sessions in this replay state, so all received station markers are green. Prices are simulated charging tariffs.')
    if run=='paused-colour-demo' and metrics['active_sessions']:
        st.info('Colour demonstration: showing received simulated state. Readings remain unchanged while the publisher is paused.')
    all_center={'lat':(min(s['latitude'] for s in stations)+max(s['latitude'] for s in stations))/2,
                'lng':(min(s['longitude'] for s in stations)+max(s['longitude'] for s in stations))/2}
    if st.button('Show all stations on map',key='all-stations'):
        sequence=st.session_state.get('map_view_sequence',0)+1
        st.session_state['map_view_sequence']=sequence
        st.session_state['map_view_command']=(sequence,all_center,5)
    if st.button('Focus selected station on map',key='focus-station'):
        st.session_state['station_selected_by_user']=True
        sequence=st.session_state.get('map_view_sequence',0)+1
        st.session_state['map_view_sequence']=sequence
        st.session_state['map_view_command']=(sequence,{'lat':byid[selected]['latitude'],'lng':byid[selected]['longitude']},14)
    m=base_map(all_center)
    markers=folium.FeatureGroup(name='Received station state')
    PruneReplacedLayers().add_to(markers)
    if st.session_state.get('map_view_command'):
        ViewCommand(*st.session_state['map_view_command']).add_to(markers)
    for r in stations:
        if not r['received_event']:
            continue
        price='--' if r['price_per_kwh'] is None else f"${r['price_per_kwh']:.2f}"
        text=f"{price} | {r['occupied']}/{r['number_of_plugs']}"
        details=popup_html(r,data['active'],data['active_curves'])
        colour=marker_colour(r['occupied'],r['number_of_plugs'])
        ink='#172b3a' if 0<r['occupied']<r['number_of_plugs'] else 'white'
        icon=folium.DivIcon(html=f'<div style="background:{colour};color:{ink};font:600 10px sans-serif;white-space:nowrap;border:1px solid white;border-radius:5px;padding:4px;width:max-content">{text}</div>',icon_size=(100,23))
        marker=folium.Marker([r['latitude'],r['longitude']],icon=icon,tooltip=html.escape(r['station_name']),
            popup=folium.Popup(details,max_width=380),
            z_index_offset=2000 if r['occupied']>=r['number_of_plugs'] else 1000 if r['occupied'] else 0).add_to(markers)
        TrackPopup(r['station_id'],run).add_to(marker)
    stable_map_ids(markers,'stations')
    left,right=st.columns([3,2])
    with left:
        st.subheader('Current map - price AUD/kWh | occupied/capacity')
        result=st_folium(m,key='charger-map-'+run,height=500,use_container_width=True,feature_group_to_add=markers,
                         returned_objects=['last_object_clicked'])
        click=result.get('last_object_clicked')
        if click and click!=st.session_state.get('last_map_click'):
            st.session_state['last_map_click']=click
            station=min(stations,key=lambda r:(r['latitude']-click['lat'])**2+(r['longitude']-click['lng'])**2)
            # Apply on next fragment cycle before widget creation.
            st.session_state['pending_station']=station['station_id']
            st.session_state['popup_station']=station['station_id']
            st.session_state['popup_run']=run
    with right:
        r=byid[selected]; st.subheader('Session progress')
        st.write(r['station_name']); st.caption(r['station_address'])
        sessions=[{**a,'state':'active'} for a in data['active'] if a['station_id']==selected]
        sessions += [{**a,'state':'completed'} for a in get('/station-sessions',run_id=run,station_id=selected)]
        choices={r['session_id']:r for r in sessions}
        if choices:
            if st.session_state.get('session') not in choices: st.session_state['session']=next(iter(choices))
            sid=st.selectbox('Session / connector',list(choices),key='session',on_change=station_changed,format_func=lambda x:f"Connector {choices[x]['connector_id']} | {choices[x].get('vehicle_model') or 'Vehicle model unavailable'} | {choices[x]['state']} | {x[-12:]}")
            session=choices[sid]
            if session['state']=='completed':
                st.caption(f"Completed: {session['energy_kwh']:.2f} kWh | charging {session['charge_minutes']:.1f} min | connected {session['connected_minutes']:.1f} min | AUD {session['cost_aud']:.2f}")
            else: st.caption('Active session: readings update as MQTT meter messages arrive.')
            curve=pd.DataFrame(get('/curve',run_id=run,session_id=sid))
            if not curve.empty:
                x=pd.to_datetime(curve['measured_at'],utc=True).dt.tz_convert("Australia/Sydney").dt.tz_localize(None); figure=go.Figure()
                figure.add_trace(go.Scatter(x=x,y=curve['power_kw'],name='Power (kW)',mode='lines+markers'))
                figure.add_trace(go.Scatter(x=x,y=curve['energy_kwh'],name='Cumulative energy (kWh)',mode='lines+markers',yaxis='y2'))
                figure.update_layout(xaxis_title='Simulated time (NSW)',yaxis_title='Power (kW)',yaxis2={'title':'Energy (kWh)','overlaying':'y','side':'right'},height=350,margin={'l':40,'r':45,'t':25,'b':45},legend={'orientation':'h','y':1.15},uirevision=sid)
                st.plotly_chart(figure,use_container_width=True,key='live-curve'); st.caption(f'{len(curve)} received meter points; latest SoC {curve.iloc[-1]["soc_pct"]:.1f}%')
                with st.expander('Battery state of charge (%)'):
                    battery=go.Figure(go.Scatter(x=x,y=curve['soc_pct'],mode='lines+markers',name='State of charge (%)'))
                    battery.update_layout(height=220,yaxis={'title':'State of charge (%)','range':[0,100]},xaxis_title='Simulated time (NSW)',margin={'l':40,'r':15,'t':20,'b':40},uirevision=sid)
                    st.plotly_chart(battery,use_container_width=True,key='battery-curve')
            else: st.info('Session started; waiting for received meter messages.')
        else: st.info('No received charging sessions at this station in this run. Price updates can still appear below.')
    st.subheader('Selected station - received price history')
    price_points=pd.DataFrame(byid[selected].get('price_history',[]))
    if not price_points.empty:
        times=pd.to_datetime(price_points['effective_ts'],utc=True).dt.tz_convert("Australia/Sydney").dt.tz_localize(None)
        prices=go.Figure()
        prices.add_trace(go.Scatter(x=times,y=price_points['price_per_kwh'],name='Simulated charging tariff',mode='lines+markers',line={'shape':'hv'}))
        prices.add_trace(go.Scatter(x=times,y=price_points['wholesale_per_kwh'],name='AEMO wholesale at price updates',mode='markers'))
        prices.update_layout(height=280,yaxis_title='AUD/kWh',xaxis_title='Received event time (NSW)',legend={'orientation':'h','y':1.2},margin={'l':45,'r':20,'t':55,'b':45},uirevision=run+selected)
        st.plotly_chart(prices,use_container_width=True,key='station-price-history')
        s=byid[selected]
        st.caption(f"Received tariff range AUD {s['min_price']:.2f}-{s['max_price']:.2f}/kWh across {s['price_event_count']} price events. Up to 60 points shown. Wholesale markers show the source value carried in each received price update, not a complete wholesale time series.")
    else: st.info('No price update received for this station in this run.')
    st.subheader('Historical analytics - selected replay run')
    history=get('/analytics',run_id=run)
    hourly_tab,region_tab,top_tab,session_tab,delivery_tab=st.tabs(['Hourly activity and tariffs','Usage by SA4','Top stations','Latest completed sessions','Delivery log'])
    with hourly_tab:
        hourly=pd.DataFrame(history['hourly'])
        if not hourly.empty:
            time_axis=pd.to_datetime(hourly['hour'],utc=True).dt.tz_convert("Australia/Sydney").dt.tz_localize(None)
            chart=go.Figure(go.Bar(x=time_axis,y=hourly['session_starts'],name='Received session starts'))
            chart.add_trace(go.Scatter(x=time_axis,y=hourly['avg_price'],name='Mean current tariff at hour start',mode='lines+markers',yaxis='y2'))
            chart.update_layout(height=340,xaxis_title='Simulated hour (NSW)',yaxis_title='Received session starts',yaxis2={'title':'Tariff (AUD/kWh)','overlaying':'y','side':'right','tickformat':'.4f'},legend={'orientation':'h','y':1.2},margin={'l':45,'r':60,'t':55,'b':45},uirevision=run)
            st.plotly_chart(chart,use_container_width=True,key='hourly-analytics')
            st.caption('Hourly mean carries each received station tariff forward to the start of the hour. Stations without a received price are excluded. No future or unpublished CSV rows are used.')
    with region_tab: st.dataframe(pd.DataFrame(data['sa4']),use_container_width=True,hide_index=True)
    with top_tab: st.dataframe(pd.DataFrame(history['top_stations']),use_container_width=True,hide_index=True)
    with session_tab: st.dataframe(display_rows(data['recent']),use_container_width=True,hide_index=True)
    with delivery_tab: st.dataframe(display_rows(history['deliveries']),use_container_width=True,hide_index=True)

# Fragment reruns skip this outer scope; apply pending selection at top of live function instead.
live()
