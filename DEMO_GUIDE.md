# One minute demonstration guide

## Start the complete live pipeline

Install `requirements.txt` and local Mosquitto, then run `python -m src.demo_runtime` from the extracted folder. It starts an isolated broker, subscriber/API and NSW Charge live dashboard, opens the printed browser URL, and publishes a 1,257-event network demonstration. All 430 locations receive prices and 24 complete sessions run across 12 spread sites. Publication takes at least 125.6 seconds at the required delay of 0.1 seconds.

Select Live MQTT replay, choose a station with activity, click Focus selected charger and its marker, then watch received power, energy and battery readings. EV meters represent one-minute simulated intervals. The browser refreshes every five seconds. Energy curves label NSW event time on x and kWh on y. NSW display time includes the AEST/AEDT offset appropriate to the timestamp.

The subscriber owns DuckDB. The browser reads its query API. Close with Ctrl+C to stop only this demo's services and retain its database, exact event source, timing log and validation under `outputs/runs/`.

## Report detail and duplicates

Run `python -m src.demo_runtime --mode station --delay 0.1` for the 464-event Cabarita Beach replay. It completes 14 sessions and receives 426 one-minute meters. The submitted capture pauses after 153 events, receives the next genuine meter, then resumes from index 153 to deliberately repeat one delivery. A complete duplicate replay produces 929 deliveries and 464 unique events, with completed energy and revenue unchanged.

Zero-based offsets matter: publishing prefix indices 0–152, then index 153 separately, then resuming again from 153 adds one overlap. Replaying all 464 events adds 464 more duplicates. The evidence logs record exactly these operations. The routine CLI demonstration itself performs a single clean replay; the duplicate test is retained separately in `validation/rubric_live_validation.json`.

## Full dataset

The full one-minute source has 137,031 events. A complete real-MQTT replay at delay 0.1 takes at least 3 hours 48 minutes 23 seconds, plus setup and overhead. `python -m src.rebuild_one_minute full` performs it in an isolated database and validates the result through the subscriber API.

## Saved evidence

`Start_Dashboard.command` opens saved results. This mode has no live connection. It offers the 687-event paused network snapshot, completed 1,257-event network replay, full offline SQL validation and 464-event duplicate test as separate datasets. Figure G1 explicitly shows this saved mode. Switching to live requires the correct subscriber API for that run.

The optional Streamlit app is another live API client. NSW Charge live mode is also live. MQTT ingestion remains in the subscriber in both cases.
