"""Safe marker details and SVG charts built only from received events."""
from src.display_time import nsw_time
from html import escape
from decimal import Decimal, ROUND_HALF_UP


def price_curve(points):
    """Step chart: a received tariff remains effective until its next update."""
    if not points: return '<p>No price update received in this run.</p>'
    times=[nsw_time(p['effective_ts']) for p in points]
    values=[float(p['price_per_kwh']) for p in points]
    lo,hi=min(values)-.02,max(values)+.02
    first,last=times[0].timestamp(),times[-1].timestamp()
    coordinates=[(52+430*(t.timestamp()-first)/max(last-first,1),100-65*(v-lo)/(hi-lo)) for t,v in zip(times,values)]
    path=f'M{coordinates[0][0]:.2f} {coordinates[0][1]:.2f}'
    for x,y in coordinates[1:]: path+=f' H{x:.2f} V{y:.2f}'
    dots=''.join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="#b91c1c"/>' for x,y in coordinates)
    return (f'<svg role="img" aria-label="Received simulated tariff history in AUD per kWh" viewBox="0 0 520 145" '
        f'style="display:block;width:100%;height:auto;background:#f8fafc">'
        f'<g font-family="Arial,sans-serif" font-size="12" fill="#334155">'
        f'<text x="10" y="17">Simulated tariff (AUD/kWh)</text><path d="M52 28 V100 H482" fill="none" stroke="#64748b"/>'
        f'<text x="4" y="37">{hi:.2f}</text><text x="4" y="102">{lo:.2f}</text>'
        f'<path d="{path}" fill="none" stroke="#b91c1c" stroke-width="2.5"/>{dots}'
        f'<text x="52" y="121">{times[0]:%H:%M}</text><text x="482" y="121" text-anchor="end">{times[-1]:%H:%M}</text>'
        f'<text x="260" y="140" text-anchor="middle">{times[-1]:%d %b %Y} - event time (NSW)</text></g></svg>')


def energy_curve(points):
    """Energy versus NSW event time, with explicit units and no interpolated data."""
    if not points:
        return '<p>Waiting for the first received meter reading.</p>'
    times=[nsw_time(p['measured_at']) for p in points]
    seconds=[t.timestamp() for t in times]
    energies=[float(p['energy_kwh']) for p in points]
    first,last=min(seconds),max(seconds)
    maximum=max(max(energies)*1.1,1)
    coords=[(62+420*(t-first)/max(last-first,1),151-112*e/maximum) for t,e in zip(seconds,energies)]
    line=' '.join(f'{x:.2f},{y:.2f}' for x,y in coords)
    circles=''.join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="#0369a1" />' for x,y in coords)
    return (f'<svg role="img" aria-label="Live received energy curve in kWh over NSW event time" '
        f'viewBox="0 0 520 198" style="display:block;width:100%;height:auto;background:#f8fafc">'
        f'<g font-family="Arial,sans-serif" font-size="12" fill="#334155">'
        f'<text x="15" y="95" transform="rotate(-90 15 95)" text-anchor="middle">Energy delivered (kWh)</text>'
        f'<path d="M62 33 V151 H482" fill="none" stroke="#64748b" />'
        f'<text x="28" y="42">{maximum:.1f}</text><text x="43" y="155">0</text>'
        f'<polyline points="{line}" fill="none" stroke="#0369a1" stroke-width="2.5" />{circles}'
        f'<text x="62" y="173">{times[0]:%H:%M}</text>'
        f'<text x="482" y="173" text-anchor="end">{times[-1]:%H:%M}</text>'
        f'<text x="260" y="192" text-anchor="middle">{times[-1]:%d %b %Y} - event time (NSW)</text>'
        f'</g></svg><p style="margin:4px 0">{len(points)} received meter points; '
        f'latest energy {energies[-1]:.2f} kWh; SoC {float(points[-1]["soc_pct"]):.1f}%.</p>')


def connector_card(session, points):
    """One compact live connector card, without inventing missing telemetry."""
    name=escape(str(session.get('vehicle_model') or 'Vehicle model not received'))
    heading=f'<strong>Connector {int(session["connector_id"])}</strong> &middot; {name}'
    points=sorted(points,key=lambda p:str(p['measured_at']))
    if not points:
        return (f'<section style="margin:8px 0;padding:6px 0;border-bottom:1px solid #dbe3ea">{heading}'
            '<br>Waiting for the first received meter reading; power, energy and battery percentage are not yet available.</section>')
    latest=points[-1]
    def number(key,places):
        value=latest.get(key)
        return '--' if value is None else f'{Decimal(str(value)).quantize(Decimal(1).scaleb(-places),rounding=ROUND_HALF_UP):.{places}f}'
    chart=energy_curve(points).split('</svg>')[0]+'</svg>'
    return (f'<section style="margin:8px 0;padding:6px 0;border-bottom:1px solid #dbe3ea">{heading}<br>'
        f'<strong>{number("power_kw",1)} kW</strong>, <strong>{number("energy_kwh",2)} kWh</strong>, '
        f'SoC <strong>{number("soc_pct",1)}%</strong><br>{chart} '
        f'<span style="display:inline-block;max-width:135px;vertical-align:middle">'
        f'{len(points)} received meter points<br>energy (kWh)</span></section>')


def popup_html(station, active, curves, include_price_history=True):
    """Current and historical metrics are station/run scoped in the store snapshot."""
    s=station
    price='Not received' if s['price_per_kwh'] is None else f'AUD {s["price_per_kwh"]:.2f}/kWh'
    details=(f'<div style="font:12px/1.35 Arial,sans-serif;width:330px;max-width:100%;max-height:420px;overflow:auto;overflow-wrap:anywhere;color:#172b3a">'
        f'<strong>{escape(s["station_name"])}</strong><br>{escape(s["station_address"])}<br>'
        f'Operator: {escape(s["operator_name"] or "Unknown")}<br>'
        f'Plugs: {escape(s["connector_types"] or "Unknown")}<br>'
        f'Rating: {s["max_rating_kw"]:g} kW; SA4: {escape(s["sa4_name"] or "Unknown")}<br>'
        f'<strong>Current state</strong>: {price}; occupied connectors {s["occupied"]}/{s["number_of_plugs"]}.<br>'
        f'<strong>Stored history</strong>: {s["station_completed_sessions"]} completed sessions; '
        f'{s["station_completed_energy_kwh"]:.2f} kWh; simulated revenue AUD {s["station_revenue_aud"]:.2f}.')
    sessions=[a for a in active if a['station_id']==s['station_id']]
    if sessions:
        details+='<p style="margin:8px 0 2px"><strong>Active connectors</strong></p>'
        # The popup scrolls, so every active connector can have its own summary.
        for current in sorted(sessions,key=lambda a:a['connector_id']):
            points=curves.get(current['session_id'],[])
            details+=connector_card(current,points)
    else:
        details+='<p>No active charging session at this station in the selected run.</p>'
    if include_price_history and s.get('price_event_count'):
        details+=(f'<p><strong>Received price history</strong>: AUD {s["min_price"]:.2f}-{s["max_price"]:.2f}/kWh; '
            f'{s["price_event_count"]} price events.</p>'+price_curve(s.get('price_history',[])))
    return details+'<small>Received events only. Refreshes every 5 seconds; curves show up to 60 points.</small></div>'
