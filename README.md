![NSW Charge — EV data in motion. 430 locations, 137,031 events and 54 automated tests.](docs/assets/banner.png)

<p align="center">
  <strong>An EV charging data pipeline you can replay, inspect and verify.</strong><br>
  One-minute meter readings, MQTT delivery, DuckDB storage and an interactive NSW charging dashboard.
</p>

![Python 3.12 and 3.13 · DuckDB · MQTT QoS 1 · One-minute telemetry · Australia/Sydney](docs/assets/stack.svg)

<p align="center">
  <a href="https://github.com/sharvilprabhudesai15/nsw-charge-live/actions/workflows/tests.yml"><img src="https://github.com/sharvilprabhudesai15/nsw-charge-live/actions/workflows/tests.yml/badge.svg?branch=main" alt="Python test status"></a>
  &nbsp; <a href="#dashboard-tour">Dashboard tour</a>
  &nbsp; · &nbsp; <a href="#quick-start">Quick start</a>
  &nbsp; · &nbsp; <a href="#verified-results">Verified results</a>
  &nbsp; · &nbsp; <a href="https://github.com/sharvilprabhudesai15/nsw-charge-live/releases/latest">Download complete package ↗</a>
</p>

---

Real NSW charging locations. Simulated sessions, tariffs and vehicle telemetry. **NSW Charge** follows each event from publication to a validated database record, then makes the received state visible on a map, connector cards and charging curves.

| Network | Telemetry | Streaming | Validation |
| :--- | :--- | :--- | :--- |
| **430** physical locations | **1-minute** EV meters | **137,031** ordered events | **54** automated tests |
| Linked to 433 eligible source records | 124,603 meter readings | Mosquitto · MQTT QoS 1 | Full MQTT and offline reconciliation |

## Dashboard tour

### One network, every connector

Explore station prices, occupancy, charging energy, battery state and completed-session history. Click a map marker to inspect a station; the live interface refreshes every five seconds while preserving the current view.

[![NSW Charge dashboard showing the network map, station occupancy and connector energy curves at Albury.](report/website_overview.png)](report/website_overview.png)

<sub><strong>Saved evidence capture:</strong> the 687-event checkpoint within <code>network-1min</code>, a 1,257-event MQTT replay. This retained snapshot shows three active sessions and seven completed sessions; it has no live MQTT connection. Click any image to open it at full resolution.</sub>

### From the connector to the whole state

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Charging progress</strong><br>
      <a href="report/additional_power_battery.png"><img src="report/additional_power_battery.png" alt="Albury connector power, cumulative energy and battery state with labelled NSW time axes" width="100%"></a>
      <sub>Albury telemetry at the same 687-event network checkpoint. Power, energy and battery percentage have separate labelled scales.</sub>
    </td>
    <td width="50%" valign="top">
      <strong>Regional energy and station rankings</strong><br>
      <a href="report/additional_regions_stations.png"><img src="report/additional_regions_stations.png" alt="SA4 regions and charging stations ranked by completed energy" width="100%"></a>
      <sub>Full offline dataset: 4,064 completed sessions across 430 locations. Comparisons use completed energy in kWh.</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>See a captured live MQTT session and received-price analytics</strong></summary>

### A live connector in progress

[![Live MQTT dashboard capture at Cabarita Beach showing the received connector readings and an open station popup.](report/rubric_browser_context.png)](report/rubric_browser_context.png)

This capture was taken in **Live MQTT replay** mode at event **153 of 464** in `rubric-capture-01`. Five sessions had finished; the complete Cabarita run finishes 14 sessions. It is a recorded screenshot of a running local dashboard.

### Prices and activity over time

[![Received station tariff events and network sessions by NSW local hour.](report/received_price_analytics.png)](report/received_price_analytics.png)

Analytics from the completed **1,257-event `network-1min` replay**, with 24 completed sessions. Tariffs are simulated; wholesale markers use the retained AEMO input. The x-axes use NSW local time.

</details>

## What the project does

- **Replay a complete charging lifecycle.** Publish price updates, session starts, one-minute meter readings and session ends in deterministic event-time order.
- **Store every delivery, count each event once.** DuckDB retains raw delivery diagnostics and deduplicated events by `(run_id, event_id)`.
- **Keep received state consistent.** Late messages cannot replace newer prices or meters, and replaying duplicates preserves completed totals.
- **Inspect the network.** View station metadata, tariffs, occupancy, connector telemetry, completed sessions and regional comparisons.
- **Check the result.** Reconcile the full real-MQTT replay with the offline dataset using event IDs, session totals and timing evidence.

## Quick start

**Requirements:** Python **3.12 or 3.13** and a local **Mosquitto** broker executable. On macOS, install Mosquitto once with `brew install mosquitto`; other installations can set `MOSQUITTO_BIN` to the executable path.

```sh
git clone https://github.com/sharvilprabhudesai15/nsw-charge-live.git
cd nsw-charge-live
python -m pip install -r requirements.txt
python -m src.demo_runtime
```

The last command starts an isolated broker, subscriber/API and dashboard, opens the browser, then publishes the **1,257-event network demo**. It takes at least **125.6 seconds** at the required 0.1-second publication interval. The dashboard stays open after validation; press **Ctrl+C** to stop this demo's services. Each launch creates a fresh database under `outputs/runs/` and chooses available ports.

| Want to… | Run from the project root |
| :--- | :--- |
| Run the network demo | `python -m src.demo_runtime` |
| Run the 464-event Cabarita demo | `python -m src.demo_runtime --mode station --delay 0.1` |
| Explore bundled saved results | `python website/serve_dashboard.py` |
| Run the automated tests | `python -m unittest discover -s tests -v` |

**Need the prebuilt evidence databases?** [Download the complete checked release](https://github.com/sharvilprabhudesai15/nsw-charge-live/releases/latest). It contains all three databases, including the retained full MQTT replay. Source checkouts include the source database, CSVs, event streams and dashboard assets; the live demo builds its own database. The full package's SHA-256 is published with the release.

## How it works

**Generate → publish → receive → validate → store → visualise.**

[![NSW Charge system architecture showing event generation, MQTT publishing, the subscriber, DuckDB and the local dashboard API.](report/appendix_architecture.png)](report/appendix_architecture.png)

The subscriber is the sole live DuckDB owner. It validates and commits received messages, then acknowledges MQTT delivery. The local HTTP API serves the dashboard's selected run; the browser refreshes that received state every five seconds. MQTT publication pacing uses a high-resolution performance counter and enforces a minimum 0.1-second interval.

| Layer | Implementation |
| :--- | :--- |
| Data preparation | Python · pandas · seeded generation · retained AEMO wholesale cache |
| Message transport | Mosquitto · Paho MQTT · QoS 1 · `retain=False` |
| Storage | DuckDB · raw deliveries · unique events · event-time state views |
| Query interface | Local HTTP API · run-scoped snapshots, curves, history and analytics |
| Dashboard | Leaflet maps · Plotly charts · optional Streamlit live client |

### Live replay and saved evidence

| Mode | Data source | How to open it |
| :--- | :--- | :--- |
| **Live MQTT replay** | Received messages through the running local subscriber API | `python -m src.demo_runtime` |
| **Saved evidence** | Retained replay snapshots bundled with the website | `python website/serve_dashboard.py` |

Both modes belong to the **NSW Charge live dashboard**. Saved mode has no live MQTT connection. Live mode reports failed or stale connections without substituting saved values. The broker, subscriber/API and live dashboard run on your computer.

**Time conventions:** displays use **Australia/Sydney**, with AEST or AEDT for the timestamp's date. Event JSON and database timestamps use UTC for ordering. EV meters are sampled every minute; the original AEMO wholesale observations retain their five-minute granularity.

## Verified results

The full MQTT replay used a real local Mosquitto broker and matched the offline event IDs and completed-session totals.

| Completed run | Unique events | Sessions | Energy | Simulated revenue |
| :--- | ---: | ---: | ---: | ---: |
| Full offline · `offline-cache-20260915` | **137,031** | **4,064** | **102,641.13 kWh** | **AUD 69,570.23** |
| Full MQTT · `mqtt-full-20260915` | **137,031** | **4,064** | **102,641.13 kWh** | **AUD 69,570.23** |
| Network demo · `network-1min` | 1,257 | 24 | 648.81 kWh | AUD 411.47 |
| Cabarita detail · `rubric-capture-01` | 464 | 14 | 467.81 kWh | AUD 339.82 |

<sub>Each row is a separate run; totals are not additive. The 153-event and 687-event screenshots are intermediate checkpoints, not the final totals above.</sub>

- **Full replay:** 137,031 deliveries, zero invalid deliveries and zero event-ID differences from the offline run.
- **Observed timing:** 242.7 minutes; minimum logged publication-call interval **0.100126 seconds**.
- **Duplicate test:** 929 received copies → **464 unique events + 465 duplicates**, with completed totals unchanged.
- **Automated checks:** **54 tests**, also run by [GitHub Actions](https://github.com/sharvilprabhudesai15/nsw-charge-live/actions/workflows/tests.yml).

Inspect the evidence: [full reconciliation](validation/full_mqtt_reconciliation.json) · [Cabarita validation](validation/rubric_live_validation.json) · [validation guide](validation/README.md).

## Find your way around

| Path | What is inside |
| :--- | :--- |
| [`src/`](src/) | Dataset generation, publisher, subscriber, storage, API and demo runtime |
| [`website/`](website/) | NSW Charge dashboard, saved evidence and local server |
| [`database/`](database/) | Schema and example SQL; prebuilt databases are in the release ZIP |
| [`data/`](data/) | Source database, station mapping, generated CSVs and event streams |
| [`tests/`](tests/) | Automated checks for data, delivery, state, timing and visualisation |
| [`validation/`](validation/) | Reconciliation, publication logs and retained evidence |
| [`report/`](report/) | Figure assets and report-generation source |
| [`docs/TECHNICAL_GUIDE.md`](docs/TECHNICAL_GUIDE.md) | Manual setup, endpoints, regeneration, time handling and full replay commands |

For the notebook workflow, see [`COMP5339_Assignment2_EV_Streaming_Pipeline.ipynb`](COMP5339_Assignment2_EV_Streaming_Pipeline.ipynb). For more interface details, see the [dashboard guide](website/README.md).

---

**COMP5339 Data Engineering · TUT01 Assignment Group 04**<br>
Synthetic usage and tariffs at real charger locations. Maps credit OpenStreetMap contributors and Natural Earth; bundled library notices are retained. The report and presentation are separate submission deliverables.
