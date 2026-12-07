# NSW Charge · Technical guide

[← Back to the project overview](../README.md)

Run all commands below from the repository root.

This revision uses **one-minute EV meter readings** for 15 September 2026. It covers 430 physical locations linked to all 433 eligible Assignment 1 DC records, with 10,320 hourly prices, 4,064 simulated sessions, 124,603 meter readings and 137,031 ordered events. Prices, sessions, final energy and simulated revenue are unchanged from the five-minute version. Usage, tariffs and telemetry are simulated.

## GitHub source and complete package

This repository publishes the latest checked one-minute revision. The complete
submission package, including all three prebuilt evidence databases, is available
from [the latest release](https://github.com/sharvilprabhudesai15/nsw-charge-live/releases/latest).
The release ZIP is the checked original, with SHA-256
`c0c9ce2c08f957fdbb4a6a0ea91c8cddb4859c90ef923338022d8e2d46191f5b`.

GitHub source checkouts include the source Assignment 1 database, generated CSVs,
event streams and saved dashboard data. The live demo creates its own fresh database
and works from a checkout. For SQL queries against the retained full replay runs,
download and extract the release ZIP; the large prebuilt databases are omitted from
regular Git history. The report and presentation are separate submission files.
The MQTT broker, subscriber and live dashboard run locally using the commands below.

## Run the live dashboard

From the extracted project folder, with Python 3.12 or 3.13 and local Mosquitto installed:

```sh
python -m pip install -r requirements.txt
python -m src.demo_runtime
```

The helper starts an isolated broker, subscriber/API and **NSW Charge live dashboard**, opens its printed URL, and publishes the 1,257-event network demonstration at intervals of at least 0.1 seconds. The demo takes at least 125.6 seconds. It provides initial prices at all 430 locations and 24 complete sessions at 12 geographically spread sites. The dashboard remains open after validation. Press Ctrl+C to stop only this demo's services. Ports are selected automatically if the defaults are occupied.

On macOS, install Mosquitto once with `brew install mosquitto`. Alternatively set `MOSQUITTO_BIN` to its executable. Python requirements do not install the broker service. The helper recognises Homebrew's sbin location.

For the separate 464-event report-detail replay, run:

```sh
python -m src.demo_runtime --mode station --delay 0.1
```

It contains 14 complete Cabarita Beach sessions and 426 one-minute meter readings. Each run uses a fresh database under `outputs/runs/`, preserving the included databases.

## Live mode and saved results

NSW Charge has two clearly labelled modes in its Data source selector:

- **Live MQTT replay** polls the configured local subscriber API every five seconds. The subscriber receives MQTT and owns DuckDB. The browser never opens the database. A failed live request reports a disconnected or stale state and never substitutes saved results.
- **Saved evidence** reads retained replay snapshots bundled with the website. It has no live MQTT connection. Figure G1 in the report explicitly shows this mode.

The notebook, `python -m src.demo_runtime` and `start_four_terminals.command` launch **Live MQTT replay**. `Start_Dashboard.command` and the plain website launcher open **Saved evidence**, with live mode available in the selector. `app.py` is an optional Streamlit live client of the same subscriber API. Both interfaces can show live received data. Interface colour does not determine whether its data are live.

Click a marker for source information, current tariff and occupancy, completed history, and all active connector cards. Every meter curve labels **NSW event time on the x-axis** and **energy in kWh on the y-axis**. Power, battery percentage and tariff charts have separate labelled units. Five-second display refresh is independent of the one-minute sampling interval in simulated event time.

Street maps use online OpenStreetMap tiles. A bundled regional overview works offline. The website remains local and has not been published to an external host.

## Time conventions

All dashboard labels, popup curves, receipt displays and report chart axes use **Australia/Sydney**. The display applies AEST or AEDT for the timestamp's actual date. The September simulation displays AEST; October replay receipts display AEDT. The popup meter curve uses NSW event time.

Event JSON and database timestamps remain offset-aware **UTC** for ordering and interchange. Raw JSON examples intentionally retain UTC. Generated CSV timestamps use the documented fixed AEST market clock. The original AEMO wholesale input remains at its official **five-minute** granularity. Only the EV meter sampling changed to one minute. Twelve AEMO period-ending observations form each hourly wholesale average.

## Reproduce the one-minute dataset

The canonical folder is `data/generated/`. `data/aemo_20260915/` contains an identical copy for the notebook defaults. Regenerate with the included unchanged wholesale cache:

```sh
python -m src.generate_dataset --stations data/generated/stations_input.csv --start 2026-09-15 --days 1 --seed 5339 --meter-every 1 --sessions-per-connector-day 3.2 2.2 --out data/generated
python -m src.publisher --export-only --data-dir data/generated
python -m src.prepare_demo --source data/generated/event_stream.jsonl --output data/generated/demo_events.jsonl
```

Synchronise the two data folders after intentional regeneration. Station mapping, source-record lineage and exclusions are retained. Missing station names fall back to the address, unknown plug types remain `Unknown (not inferred)`, and missing postcodes stay blank. The immutable Assignment 1 database and exact supplied generator remain under `data/source/` and `vendor/`.

Generation uses seed 5339, dynamic tariffs, one day, one-minute meters, five-minute AEMO wholesale observations, and urban/regional rates of 3.2/2.2 sessions per connector-day. Sessions that start in the day retain their complete lifecycle even when unplugging occurs later. Billing uses the tariff at session start.

## MQTT and database correctness

The source contains 4,300 price updates, 4,064 starts, 4,064 ends and 124,603 meter messages. It suppresses 6,020 unchanged hourly prices. Events sort by UTC event time, then price, meter, end and start, with deterministic tie-breakers. Topics are `comp5339/group04/v2/{event_type}`. A subscriber topic ending in `+` matches one topic level and receives all four types. Isolated demos add a namespace.

The publisher waits for subscriber SUBACK readiness and its own CONNACK, then uses QoS 1, retain=False and PUBACK waits. Pacing uses **time.perf_counter_ns()**, including a loop that rechecks the deadline after early wake-ups. The next deadline starts after the previous application publish call returns. Nanosecond timestamps and clock identity are recorded in the timing log. Delays below 0.1 seconds, negative values and non-finite values fail. Automated regression tests simulate early wake-ups, a coarse alternate clock and varying ACK delays.

The subscriber validates payloads, station/connector identity and model bounds. A transaction logs every delivery and inserts each accepted `(run_id,event_id)` once. MQTT ACK follows commit. Invalid messages keep diagnostic errors. Event-time views prevent late data from regressing newer state. Replaying the same source under the same run ID safely deduplicates; a new run ID keeps a separate history. Broker persistence is ephemeral, so complete broker-loss recovery is not claimed.

`database/ev_streaming.duckdb` is the integrated database for the one-minute release. It contains the complete offline run `offline-cache-20260915`, the full real-MQTT run `mqtt-full-20260915`, the network run `network-1min`, and the duplicate-tested detail run `rubric-capture-01`. The separate offline and detail evidence copies are `aemo_cache_demo.duckdb` and `aemo_cache_mqtt.duckdb`.

`database/analytics.sql` targets the actual stored run `offline-cache-20260915`. Complete runs correctly have zero active sessions, so empty active-session and occupancy results are expected. The station, completed-total and regional queries return stored data.

## Manual workflow and query API

Use separate terminals after copying `.env.example` to `.env` without overwriting existing configuration:

```sh
# Broker, or use docker compose up -d instead
mosquitto -c broker/mosquitto.conf -v
# Sole database owner and local API
python -m src.subscriber
# NSW Charge live dashboard
python website/serve_dashboard.py --live --api-url http://127.0.0.1:8765 --port 8501
# Publish only after subscriber READY
python -m src.publisher --events data/generated/demo_network.jsonl --run-id my-new-network-run --delay 0.1
python -m src.live_validate --events data/generated/demo_network.jsonl --run-id my-new-network-run
```

The API exposes GET `/health`, `/snapshot?run_id=...`, `/curve?run_id=...&session_id=...`, `/station-sessions?run_id=...&station_id=...`, and `/analytics?run_id=...`. The browser calls the dashboard's `/api/live` bridge, which fetches health, snapshot and analytics from the owner. Database queries and ingestion share one lock. Default ports are MQTT 1883, API 8765 and dashboard 8501; isolated demos can choose others. Do not open the live DuckDB file from a second process. API validation is safe while ingestion runs.

## Validation and reports

```sh
python -m unittest discover -s tests -v
python -m src.validate --data-dir data/generated --database database/ev_streaming.duckdb --run-id offline-cache-20260915 --output validation/data_validation.json
```

The fresh suite passes **54 tests**, including two new regressions for high-resolution pacing and labelled NSW connector axes. A clean Python 3.13 environment installs `requirements.txt`, passes the same suite, and its pinned DuckDB 1.5.5 reads the rebuilt databases. This revision reports the fresh count, rather than retaining conflicting historical 49/50-test statements.

The full offline totals are **4,064 sessions, 102,641.13 kWh and AUD 69,570.23**. The network demo has 1,257 unique events and 24 completed sessions. The detail demo has 464 unique events and 929 deliveries after an overlapping resume plus a duplicate replay, with unchanged completed totals. `validation/README.md` identifies each new evidence file and scope.

At delay 0.1, the entire 137,031-event stream requires at least **13,703 seconds, or 3 hours 48 minutes 23 seconds**, excluding setup and overhead. To repeat that full MQTT verification separately:

```sh
python -m src.rebuild_one_minute full
```

## Technical sources

- [DuckDB concurrency](https://duckdb.org/docs/stable/connect/concurrency)
- [Eclipse Paho Python client](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html)
- [Streamlit fragments](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment)
- [AEMO market time](https://markets-portal-help.docs.public.aemo.com.au/Content/MarketsPortal/UsingMarketsPortal.htm)
- [Cached AEMO NSW1 September 2026 source](https://www.aemo.com.au/aemo/data/nem/priceanddemand/PRICE_AND_DEMAND_202609_NSW1.csv)


Full one-minute MQTT verification completed: 137,031 published and unique stored events, 137,031 deliveries, zero invalid deliveries, and matching offline event IDs and totals. Measured replay duration: 242.7 minutes. Minimum publication-call interval: 0.100126 seconds (performance-counter nanoseconds).

31 October assessment fixes: the validator waits for both unique-event and raw-delivery targets and reports observed/required counts on timeout. A rapid publisher resume also enforces the previous publication interval. All 54 tests and a fresh 464-event/929-delivery real-MQTT duplicate replay passed. Historical 52-test and full-replay logs retain their original execution scope.
