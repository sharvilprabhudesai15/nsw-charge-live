"""Run-scoped price and activity summaries from received events only."""
from src.event_store import records


def station_prices(connection, run_id):
    summaries = {r['station_id']: r for r in records(connection, '''
        SELECT station_id, count(*) price_event_count, min(price_per_kwh) min_price,
            max(price_per_kwh) max_price FROM price_history WHERE run_id=? GROUP BY station_id''', [run_id])}
    points = records(connection, '''SELECT * FROM price_history WHERE run_id=?
        QUALIFY row_number() OVER(PARTITION BY station_id ORDER BY effective_ts DESC,event_id DESC)<=60
        ORDER BY station_id,effective_ts,event_id''', [run_id])
    for point in points:
        summaries[point['station_id']].setdefault('price_history', []).append(point)
    return summaries


def history(connection, run_id):
    window = records(connection, '''SELECT date_trunc('hour',min(event_ts)) first_hour,
        date_trunc('hour',max(event_ts)) last_hour FROM stream_event WHERE run_id=?''', [run_id])[0]
    hourly = []
    if window['first_hour'] is not None:
        hourly = records(connection, '''WITH hours AS (
            SELECT unnest(generate_series(?::TIMESTAMPTZ,?::TIMESTAMPTZ,INTERVAL '1 hour')) AS hour_ts),
            prices AS (SELECT * FROM price_history WHERE run_id=?),
            grid AS (SELECT s.station_id,h.hour_ts FROM (SELECT DISTINCT station_id FROM prices) s CROSS JOIN hours h),
            means AS (SELECT g.hour_ts,avg(p.price_per_kwh) avg_price,count(p.price_per_kwh) priced_stations
                FROM grid g ASOF LEFT JOIN prices p ON g.station_id=p.station_id AND g.hour_ts>=p.effective_ts
                GROUP BY g.hour_ts),
            starts AS (SELECT date_trunc('hour',started_at) AS hour_ts,count(*) session_starts
                FROM session_start_state WHERE run_id=? GROUP BY 1)
            SELECT h.hour_ts AS hour,m.avg_price,coalesce(m.priced_stations,0) priced_stations,
                coalesce(s.session_starts,0) session_starts FROM hours h
                LEFT JOIN means m USING(hour_ts) LEFT JOIN starts s USING(hour_ts) ORDER BY h.hour_ts''',
            [window['first_hour'],window['last_hour'],run_id,run_id])
    top = records(connection, '''SELECT m.station_id,m.station_name,m.station_address,
        count(*) completed_sessions,sum(h.energy_kwh) energy_kwh,sum(h.cost_aud) simulated_revenue_aud,
        avg(h.charge_minutes) mean_charging_minutes,avg(h.connected_minutes) mean_connected_minutes
        FROM session_history h JOIN charger_master m USING(station_id)
        WHERE h.run_id=? GROUP BY m.station_id,m.station_name,m.station_address
        ORDER BY energy_kwh DESC,m.station_id LIMIT 10''', [run_id])
    deliveries = records(connection, '''SELECT received_at,topic,status,error FROM received_delivery
        WHERE run_id=? ORDER BY received_at DESC,delivery_id DESC LIMIT 30''', [run_id])
    return {'hourly': hourly, 'top_stations': top, 'deliveries': deliveries}
