# EV Charging Data Streaming and Analysis

COMP5339 Assignment 2 | TUT01-AssignmentGroup-04 | 30 October 2026

<!-- PAGE -->
# 1. From the charger catalogue to synthetic demand

The application extends Assignment 1 into a reproducible streaming pipeline: prepare real charger locations, generate synthetic prices and sessions, export ordered events, publish through MQTT, persist received messages in DuckDB, and visualise received state and history. The NSW Charge live dashboard uses Leaflet and Plotly with Paho and DuckDB. Its Live MQTT replay mode polls the subscriber API every five seconds. Saved evidence mode displays retained replay results. Streamlit remains an optional live interface using the same API. A real Mosquitto replay verifies the full path from publication to stored state and a clicked marker popup. This report follows the supplied seven-category, 100-point rubric; Appendix A illustrates the system and event lifecycle.

## Mapping and modelling scope

Assignment 1 supplies 1,956 charger records at 1,937 physical locations. Assignment 2 works on a database copy and preserves all six original relations and their deterministic keys. The original Assignment 1 files and supplied generator remain unchanged; baseline checksums are retained.

The full workflow uses all 430 eligible operational DC locations, linked to 433 source records. A station is a physical location; a charger record is a catalogue row; a connector is a simulated simultaneous charging position. station_id equals location_id. Original charger_record_id values remain in station_source_record. Real coordinates, address, operator, plug types and SA4 are retained. Missing names, including textual “nan”, fall back to the address. AC and upcoming records are excluded explicitly in excluded_records.csv because the supplied model describes operational DC fast charging.

Several records can describe one location. Their plug counts are not blindly summed: the maximum reported DC plug count becomes the simulated capacity, and the maximum DC rating becomes a per-connector power ceiling. This conservative rule avoids duplicate capacity but cannot establish shared-cabinet limits or actual simultaneous power. station_mapping.csv and station_source_records.csv preserve the assumptions and lineage. SA4 names containing Sydney define an urban modelling proxy; other areas are regional. These classes and capacity assumptions are inferred, rather than observed operating attributes.

## Supplied generator and wholesale provenance

vendor/generate_dataset_original.py preserves the supplied script. The project copy retains its fleet mix, Poisson demand, charging taper and connected-until-unplug model, adding strict wholesale coverage checks, sorted arrivals, a post-noise power clamp and provenance manifests. An initial generator variant released connectors at charge completion; 29 connected-session overlaps were found and corrected by retaining occupancy until unplug.

The latest dataset covers 15 September 2026, seed 5339, with one-minute metering and dynamic tariffs. It uses an unchanged September AEMO cache supplied by a team member. Strict mode requires twelve unique NSW1 five-minute observations per hour, records the source SHA-256 and rejects gaps. The submitted figures show this cache-based dataset received through MQTT.

The added cache has 8,640 unique consecutive five-minute observations for September, including all 288 needed for the chosen day. Generation uses this CSV without synthetic fallback. A fresh September 2026 NSW1 CSV downloaded through AEMO's official historical-data page matches the entire cached file byte for byte and by SHA-256. This independently verifies the wholesale input. Usage and tariffs remain simulated; station-hour tariffs range from AUD 0.40 to 0.92/kWh (mean 0.6654).

Faculty Q1-Q3 permits one day of DC-only generation. The added dataset has 10,320 prices and 4,064 sessions, using rates of 3.2 urban and 2.2 regional sessions per connector-day. The seven generator input fields are retained in stations_input.csv. All 433 eligible source charger records remain linked to their 430 physical locations; this avoids treating colocated catalogue rows as separate physical sites.

AEMO market time is fixed AEST (UTC+10). Period-ending observations shift back five minutes before hourly averaging. CSV generation uses this market clock; exported event and nested session times are UTC. Every dashboard, popup and report time axis displays NSW local time (Australia/Sydney, with AEST/AEDT as appropriate). Demand and peak-pricing rules use Australia/Sydney civil time, including daylight saving. Charging may end after the selected day; session cost uses its start tariff.

<!-- PAGE -->
# 2. Ordered events and reliable MQTT replay

## Dataset preparation

| Output | Latest cache-based dataset |
|---|---|
| stations.csv | 430 mapped physical locations |
| prices_hourly.csv | 10,320 station-hour prices |
| sessions.csv | 4,064 synthetic sessions |
| session_metering.csv | 124,603 meter readings |
| event_stream.jsonl | 137,031 unique application events |

The latest stream contains 4,300 price_update, 4,064 session_start, 4,064 session_end and 124,603 meter messages. Each station emits an initial price and then only changes: 6,020 unchanged price rows are suppressed. Legitimate session and meter events are retained. Events sort globally by UTC event time, followed by price, meter, end and start, with deterministic station, connector and content-hash tie breakers. A final meter therefore precedes unplug, and an equal-time new start follows connector release.

Schema version 2 messages include stable content-derived event IDs, type, timestamp, station identity, and relevant session/connector fields. The replay envelope adds run_id, source-file SHA-256 and publication time. The subscriber records receipt time separately. This separates simulated chronology from wall-clock publication and arrival; an accelerated replay does not imply contemporary charger activity.

## Broker, readiness and delivery

Topics use comp5339/group04/v2/{event_type}. Configurable host, port, credentials, TLS and local bind address are read from the environment; .env.example contains placeholders. Mosquitto can run natively or through the supplied Compose setup. For this local demonstration the broker is accessible on loopback. The subscriber is started before the publisher and exposes subscription readiness only after SUBACK.

The publisher waits for readiness and connection acknowledgement, then publishes with QoS 1, retain=False and a PUBACK wait. Historical retained session or meter deliveries are quarantined. A high-resolution time.perf_counter_ns() clock and a rechecked deadline enforce at least 0.1 seconds between application publication calls, including early wake-ups and variable ACK delays; smaller, negative and non-finite delays are rejected. Fresh real-broker publication logs record performance-counter nanoseconds; the measured minimum interval is reported with each replay validation. This is publication-call timing, rather than packet-capture measurement of network arrival intervals.

The one-minute stream needs at least 13,703.0 seconds (3 hours 48 minutes 23 seconds) at the required delay. The default notebook network replay contains 1,257 events: initial prices at all 430 locations and 24 complete sessions at 12 spread sites, taking at least 125.6 seconds at delay 0.1. Other locations show received price state only. Faculty Q5 permits a bounded replay. A separate 464-event Cabarita Beach replay has 14 sessions and supplies Figure 1 and the report-detail results tables. Its 426 meter messages are sampled every minute.

## Duplicate handling and recovery

The subscriber has a stable client ID, persistent MQTT session and manual acknowledgement after a committed database transaction. received_delivery retains every delivery, including duplicates and invalid payloads; stream_event accepts each (run_id, event_id) only once. Replaying the same source under the same run ID is idempotent. A different run isolates another replay; a conflicting source hash or transport cannot silently reuse an existing run.

Zero-based start offsets allow bounded capture and resume without rewriting the dataset. Reconnection can redeliver QoS 1 messages safely. Broker storage is currently ephemeral: after a broker restart, replay the immutable source with the same run ID to recover. Ordinary application startup preserves history. The local publisher binds explicitly to IPv4 loopback. Notebook startup chooses free broker, API and dashboard ports, preserving other running services.

<!-- PAGE -->
# 3. DuckDB ownership, state and analytics

One subscriber process owns DuckDB. MQTT callbacks and HTTP query handlers share a serialising lock. Both dashboard interfaces query the owner API rather than opening another database connection. This corrects a reproduced lock conflict in the original separate reader/writer design. Ingestion records the raw delivery and applies a unique logical event in one transaction. Manual MQTT acknowledgement follows commit.

| Relation or view | Role and physical design |
|---|---|
| charger_master; station_source_record | A1 location mapping, attributes and original record lineage |
| replay_run | Run ID, source hash, transport and replay provenance |
| received_delivery | Raw payload, topic, receipt time, validity, duplicate flag and diagnostic error |
| stream_event | Accepted logical events; composite primary key (run_id, event_id) |
| price_history; price_state | Complete received price history and latest event-time price |
| meter_reading; active_session | Deduplicated telemetry and open session/connector state |
| session_history; usage_by_sa4 | Completed-session facts and regional historical aggregates |

Primary and foreign keys protect station, source, run and event identities. Indexes support run/station/time, run/session/time and delivery status access. Event-time-ranked views derive current state from accepted events: late prices and meters cannot overwrite newer values, and a delayed start cannot reopen an ended session. Reapplying the additive DDL rebuilds derived views without deleting accepted history. The final database holds the complete offline load, the full 137,031-event MQTT replay, the 1,257-event network demonstration and the 464-event duplicate-test replay. Run IDs and transport labels keep analytical validation separate from broker reception evidence.

Unknown stations, malformed schemas, invalid connectors, non-finite values, inconsistent session identities and retained replays remain visible in delivery diagnostics. They do not crash the owner or silently disappear. The current design favours reconstructible history and clear correctness over materialising every aggregate; longer histories may justify incremental aggregates and ingestion batches.

## Metric definitions and observed results

Every dashboard metric filters one selected run. Active sessions are received starts without a matching end. Occupancy counts distinct active connectors against the explicitly simulated capacity. Completed-session count, energy and simulated revenue use session-end summaries once per session. Active cumulative meter energy is shown in the curve, and is not added to completed energy. Charging duration ends at charge_end_ts; connected duration ends at end_ts and includes post-charge idle time. Station and SA4 comparisons use all completed sessions received for the selected run; no unsupported real-world utilisation percentage is reported.

| Verification scope | Completed sessions; energy; simulated revenue |
|---|---|
| Latest full offline cache-based run | 4,064; 102,641.13 kWh; AUD 69,570.23 |
| Full MQTT replay of all 137,031 events | 4,064; 102,641.13 kWh; AUD 69,570.23 |
| Report-detail MQTT replay | 14; 467.81 kWh; AUD 339.82 |


Direct SQL and the API agree on the latest offline totals. Mean charging/connected time is 30.66/33.66 minutes. A real replay receives all 464 unique demo events. An overlapping resume plus a full duplicate replay gives 929 deliveries and 464 unique events, with completed totals unchanged within numeric precision. All runs end with zero active sessions and invalid deliveries. The full stream was replayed through Mosquitto in 242.7 minutes, with a minimum logged interval of 0.100126 seconds; its 137,031 event IDs and totals match the offline run exactly. Station popup history uses the same completed-session view, restricted to that station and run.

<!-- PAGE -->
# 4. Marker details and a live session

A marker appears only after a station receives an event in the selected run. Clicking it opens the station name, address, network, plug types and rating, together with current price/occupancy, historical session count/energy/revenue and a live energy curve. This puts all three visualisation elements required by the Excellent descriptor inside the popup.

![Figure 1. Readable export of the application's popup HTML from the verified MQTT snapshot, with the original browser capture at right. It shows AUD 0.65/kWh, occupancy 1/4, five completed sessions, 167.14 kWh and AUD 113.37. Connector 2 has 25 received one-minute meters through 14:15 AEST on 15 September 2026. Both chart axes name their quantity and units.](sharp_popup.png#width=450)

Each active connector now has its own card with vehicle model, latest power (kW), cumulative energy (kWh), battery state of charge (%) and a received-meter mini-curve. The popup scrolls to include every active connector; missing telemetry is labelled as waiting. Tariff range and step price history are also shown. Green means free, yellow partly occupied and red full. Five-second updates preserve zoom and popup selection. The side panel provides station-specific history, final cost/durations and separate battery charts. Appendices B-C show these additions; D-F add further analytics. Appendix G explicitly shows saved MQTT replay results in the NSW Charge interface. Fresh live captures in the validation files verify the same interface polling the subscriber API. Streamlit is an optional live client.

<!-- PAGE -->
# 5. Verified updates and historical analytics

One more genuine one-minute meter message advanced the same open popup from 25 to 26 points without another marker click. Event time advanced from 14:15 to 14:16 AEST. The active session reached 26.47 kWh and 82.0% SoC; completed totals stayed at five sessions, 167.14 kWh and AUD 113.37.

![Figure 2. Received price and activity analytics from the separate 1,257-event MQTT network replay. Left: 27 Dalton Street, Parkes, with six tariff events and wholesale values at those update times. Right: 24 received session starts by NSW local hour and the mean carried-forward tariff among priced stations.](received_price_analytics.png#width=450)

In the report-detail replay, after the remaining events the marker showed AUD 0.73/kWh and 0/4 occupied connectors. The popup reported no active session and fourteen completed sessions. A full duplicate replay then increased delivery count without changing any completed totals.

| Report-detail replay state | Verified result |
|---|---|
| Sessions and logical events | 0 active; 14 completed; 464 unique events |
| Completed energy and simulated revenue | 467.81 kWh; AUD 339.82 |
| Raw deliveries after duplicate replay | 929; completed totals unchanged |

| SA4 stored history | Verified completed totals |
|---|---|
| Richmond - Tweed | 14 sessions; 467.81 kWh; simulated revenue AUD 339.82 |

The validator reconciled the source with 10 prices, 14 starts, 14 ends and 426 meters. The deliberate overlapping resume added one repeated delivery; a further full replay produced 929 deliveries in total, while unique events stayed at 464. Invalid deliveries and final active sessions were both zero. Fresh performance-counter timing logs verify the 0.1-second lower bound. Original screenshot hashes, event-prefix snapshots, publication logs and high-resolution export provenance are retained with the validation evidence.

<!-- PAGE -->
# 6. Reproduction, limitations and team record

## Reproduce and restart safely

The recommended notebook now automates a fresh local demo, using isolated runs and automatic available-port selection. From the project folder, use python -m src.demo_runtime or run COMP5339_Assignment2_EV_Streaming_Pipeline.ipynb. Install requirements.txt and local Mosquitto first. The helper copies A1 into a fresh run directory, starts broker, independent subscriber/API and dashboard, waits for SUBACK and validates the network replay. Use --mode station for the report-detail replay. The browser does not control ingestion.

Each run retains its database, exact event file, timing logs and validation. Cleanup stops only subprocesses created by that demo. Previous services, packaged databases and screenshot evidence are preserved. The best-version ZIP includes the canonical cache-based CSVs and event streams, Assignment 1 source copy, integrated database, DDL, code, notebook, reports, provenance and rubric evidence. Earlier synthetic fixtures and audit backups remain outside this package. Manual baseline commands remain documented in README.md.

## Challenges, limitations and improvements

The original implementation had useful A1 coordinate mapping and a functioning stack, but missing generated deliverables, a broken source path, connector-overlap errors, stale state/duplicate risks and competing DuckDB connections prevented a reproducible end-to-end demonstration. Corrections preserve its structure while introducing traceable inputs, idempotent processing and a single database owner. Local setup also exposed missing Mosquitto, an occupied API port, a macOS source-bind failure and misleading missing-run validation errors; the corrected configuration and diagnostics resolve those observed failures.

Initial automated AEMO requests returned HTTP 403. An official browser download subsequently matched the cache exactly; verification evidence is packaged. Strict cache-based generation and full offline reconciliation passed. The fresh suite passes 54 automated tests covering mapping, physical consistency, duplicate/late/invalid events, restart, time conversion, pacing, port selection, cleanup and station/run-specific popup metrics. The 1,257-event network run and new price/history analytics passed validation. The 464-event report run also passed overlapping resume and duplicate replay. Fresh browser captures verify the popup, actual curve growth, selected station and completed history. A fresh requirements.txt installation and the full one-minute replay are checked separately. Exhaustive broker-loss recovery and production load testing are not claimed. Map tiles/component assets need internet access.

Future work includes durable broker storage, replay checkpoints, measured cabinet capacities and incremental aggregates. Appendices D-G show regional rankings, power/battery readings, delivery evidence and the NSW Charge dashboard in saved evidence mode.

## Team contributions

Minhee Kim led data preparation and simulation, including station mapping, AEMO inputs and data checks. Kshitiz Vyas led event export and MQTT publishing, including pacing and resumable replay. Sharvil Sudhir Prabhudesai led the subscriber and DuckDB storage, including validation, deduplication and the query API. Hussain Rangwala led the dashboard and historical analytics, including the map, session curves, regional totals and browser checks.

## AI acknowledgement

OpenAI Codex assisted with audit, corrections, validation, dashboard captures and report preparation. A supplied Claude version informed price/history additions; its separate dataset was not merged. The group remains responsible for the final code, analysis and contribution record.

## Sources

COMP5339_2026s2_Assignment2-2.pdf (three-page brief); faculty Q1-Q6 and the supplied 100-point rubric; Assignment 1 database/schema and report; supplied generator and README, preserved under vendor/. Technical references: DuckDB concurrency documentation; Eclipse Paho Python client API; Streamlit fragment API; AEMO market-time conventions. Exact source URLs and commands are in README.md.
