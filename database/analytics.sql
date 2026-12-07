-- Stop subscriber before using a separate DuckDB client.
-- Examples target the bundled offline-cache-20260915 run.
-- Completed offline runs correctly have zero active sessions and occupancy rows.
-- Live dashboard uses the owner's parameterised API instead.
SELECT * FROM replay_run ORDER BY created_at DESC;
SELECT * FROM active_session WHERE run_id='offline-cache-20260915';
SELECT * FROM connector_occupancy WHERE run_id='offline-cache-20260915';
SELECT * FROM price_state WHERE run_id='offline-cache-20260915';
SELECT count(*) completed_sessions,sum(energy_kwh) completed_energy_kwh,
 sum(cost_aud) simulated_revenue_aud,avg(charge_minutes) charging_minutes,
 avg(connected_minutes) connected_minutes FROM session_history WHERE run_id='offline-cache-20260915';
SELECT * FROM usage_by_sa4 WHERE run_id='offline-cache-20260915';
SELECT c.station_id,c.station_name,count(*) completed_sessions,sum(h.energy_kwh) energy_kwh,
 sum(h.cost_aud) simulated_revenue_aud FROM session_history h JOIN charger_master c USING(station_id)
 WHERE run_id='offline-cache-20260915' GROUP BY ALL ORDER BY energy_kwh DESC;
SELECT status,count(*) FROM received_delivery GROUP BY status;
SELECT received_at,topic,error,raw_payload FROM received_delivery WHERE status='invalid' ORDER BY received_at DESC LIMIT 20;
-- Rebuild projections safely: execute schema.sql again; views reconstruct from stream_event.
