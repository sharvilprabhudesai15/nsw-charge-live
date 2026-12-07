-- V2 additions to an immutable byte-copy of Assignment 1. Never DROP A1/history.
CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY);
INSERT INTO schema_version VALUES (2) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS charger_master (
 station_id VARCHAR PRIMARY KEY, source_location_id VARCHAR NOT NULL REFERENCES charger_location(location_id),
 station_name VARCHAR NOT NULL,station_address VARCHAR NOT NULL,postcode VARCHAR,
 latitude DOUBLE NOT NULL CHECK(latitude BETWEEN -90 AND 90),longitude DOUBLE NOT NULL CHECK(longitude BETWEEN -180 AND 180),
 sa4_code VARCHAR,sa4_name VARCHAR,operator_name VARCHAR,connector_types VARCHAR,
 number_of_plugs INTEGER NOT NULL CHECK(number_of_plugs>0),max_rating_kw DOUBLE NOT NULL CHECK(max_rating_kw>0),site_type VARCHAR
);
CREATE TABLE IF NOT EXISTS station_source_record (
 station_id VARCHAR REFERENCES charger_master(station_id),charger_record_id VARCHAR REFERENCES charger_characteristic(charger_record_id),
 PRIMARY KEY(station_id,charger_record_id)
);
CREATE TABLE IF NOT EXISTS replay_run (
 run_id VARCHAR PRIMARY KEY,dataset_sha256 VARCHAR NOT NULL,transport VARCHAR NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT current_timestamp, description VARCHAR
);
CREATE TABLE IF NOT EXISTS received_delivery (
 delivery_id VARCHAR PRIMARY KEY,received_at TIMESTAMPTZ NOT NULL,topic VARCHAR NOT NULL,
 raw_payload VARCHAR NOT NULL,run_id VARCHAR,event_id VARCHAR,retained BOOLEAN NOT NULL,
 status VARCHAR NOT NULL,error VARCHAR
);
CREATE TABLE IF NOT EXISTS stream_event (
 run_id VARCHAR NOT NULL REFERENCES replay_run(run_id),event_id VARCHAR NOT NULL,
 event_ts TIMESTAMPTZ NOT NULL,published_at TIMESTAMPTZ,received_at TIMESTAMPTZ NOT NULL,
 event_type VARCHAR NOT NULL CHECK(event_type IN ('price_update','session_start','meter','session_end')),
 station_id VARCHAR NOT NULL REFERENCES charger_master(station_id),connector_id INTEGER,session_id VARCHAR,
 topic VARCHAR NOT NULL,payload JSON NOT NULL, PRIMARY KEY(run_id,event_id)
);
CREATE INDEX IF NOT EXISTS event_station_time ON stream_event(run_id,station_id,event_ts);
CREATE INDEX IF NOT EXISTS event_session_time ON stream_event(run_id,session_id,event_ts);
CREATE INDEX IF NOT EXISTS delivery_run ON received_delivery(run_id,status);
-- Greatest event time wins; event_id resolves ties deterministically. Late input cannot regress state.
CREATE OR REPLACE VIEW price_history AS SELECT run_id,event_id,station_id,event_ts effective_ts,
 json_extract_string(payload,'$.price_per_kwh')::DOUBLE price_per_kwh,
 json_extract_string(payload,'$.wholesale_per_kwh')::DOUBLE wholesale_per_kwh FROM stream_event WHERE event_type='price_update';
CREATE OR REPLACE VIEW price_state AS SELECT * FROM price_history
 QUALIFY row_number() OVER(PARTITION BY run_id,station_id ORDER BY effective_ts DESC,event_id DESC)=1;
CREATE OR REPLACE VIEW meter_reading AS SELECT run_id,event_id,station_id,session_id,connector_id,event_ts measured_at,
 json_extract_string(payload,'$.power_kw')::DOUBLE power_kw,
 json_extract_string(payload,'$.energy_kwh')::DOUBLE energy_kwh,
 json_extract_string(payload,'$.soc_pct')::DOUBLE soc_pct,
 json_extract_string(payload,'$.voltage_v')::DOUBLE voltage_v,
 json_extract_string(payload,'$.current_a')::DOUBLE current_a FROM stream_event WHERE event_type='meter';
CREATE OR REPLACE VIEW session_start_state AS SELECT run_id,session_id,station_id,connector_id,event_ts started_at,
 json_extract_string(payload,'$.vehicle_model') vehicle_model,
 json_extract_string(payload,'$.price_per_kwh')::DOUBLE start_price_per_kwh FROM stream_event WHERE event_type='session_start'
 QUALIFY row_number() OVER(PARTITION BY run_id,session_id ORDER BY event_ts DESC,event_id DESC)=1;
CREATE OR REPLACE VIEW session_history AS SELECT run_id,session_id,station_id,connector_id,
 json_extract_string(payload,'$.vehicle_model') vehicle_model,
 json_extract_string(payload,'$.start_ts')::TIMESTAMPTZ started_at,
 json_extract_string(payload,'$.charge_end_ts')::TIMESTAMPTZ charge_ended_at,event_ts ended_at,
 json_extract_string(payload,'$.charge_minutes')::DOUBLE charge_minutes,
 date_diff('second',json_extract_string(payload,'$.start_ts')::TIMESTAMPTZ,event_ts)/60.0 connected_minutes,
 json_extract_string(payload,'$.energy_kwh')::DOUBLE energy_kwh,
 json_extract_string(payload,'$.cost_aud')::DOUBLE cost_aud FROM stream_event WHERE event_type='session_end'
 QUALIFY row_number() OVER(PARTITION BY run_id,session_id ORDER BY event_ts DESC,event_id DESC)=1;
CREATE OR REPLACE VIEW active_session AS SELECT s.*, m.measured_at latest_meter_ts,m.power_kw latest_power_kw,
 m.energy_kwh latest_energy_kwh,m.soc_pct latest_soc_pct FROM session_start_state s
 LEFT JOIN (SELECT * FROM meter_reading QUALIFY row_number() OVER(PARTITION BY run_id,session_id ORDER BY measured_at DESC,event_id DESC)=1) m
 USING(run_id,session_id,station_id,connector_id)
 WHERE NOT EXISTS(SELECT 1 FROM session_history h WHERE h.run_id=s.run_id AND h.session_id=s.session_id);
CREATE OR REPLACE VIEW connector_occupancy AS SELECT run_id,station_id,connector_id,count(*) active_sessions
 FROM active_session GROUP BY ALL;
CREATE OR REPLACE VIEW usage_by_sa4 AS SELECT h.run_id,c.sa4_code,c.sa4_name,count(*) completed_sessions,
 sum(h.energy_kwh) energy_kwh,sum(h.cost_aud) simulated_revenue_aud,avg(h.charge_minutes) mean_charging_minutes,
 avg(h.connected_minutes) mean_connected_minutes FROM session_history h JOIN charger_master c USING(station_id) GROUP BY ALL;
