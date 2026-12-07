# NSW Charge live dashboard

On macOS, double-click `Start_Website.command` in this folder. It starts a server
on your own laptop and opens the dashboard in your browser. Keep its terminal open;
press Control+C there to stop it. Python 3 from the assignment environment is enough.
Saved evidence mode needs no broker or extra Python packages. Live mode uses the independent subscriber API.

Alternatively, from the assignment project root run:

```sh
python3 website/serve_dashboard.py
```

The launcher normally uses `http://127.0.0.1:8502/`; if that port is busy, it prints
and opens an available port instead. It binds only to your own computer.

The default **Street map** shows roads, street names, parks and nearby places using
OpenStreetMap tiles. Internet is required for that background. Click **Focus selected
charger** to zoom to its street, or **Show all locations** for the entire network.
The map view selector also offers an **Offline overview** with bundled regional
boundaries and city labels. If multiple street tile requests fail, the map falls back
to that overview. A provider denial returned as an image cannot be detected as a
network error; the offline option remains available manually.

Opening `nsw-ev-dashboard/dist/index.html` directly still works for charts, saved
data and the offline overview, but deliberately disables online street tiles.
Use the launcher for street detail: a normal local web address supplies the browser
Referer required by the map service, unlike a direct file opening. Requests use the
official tile URL, normal browser headers and caching; there is no proxy or bulk download.
See https://operations.osmfoundation.org/policies/tiles/ for the provider policy.

The website is included in this repository and the complete release ZIP. Run the
server locally for live MQTT replay; publishing the source on GitHub does not host
the local broker or subscriber API.

## Data scope

The **Data source** selector offers two modes in the same NSW Charge interface:

- **Live MQTT replay:** reads the configured loopback subscriber API every five seconds.
  The subscriber owns DuckDB and receives MQTT; the browser never opens the database.
  Runs stay isolated. Disconnection is displayed; failed reads do not substitute saved data.
  The map updates existing markers and open popup contents without resetting its viewport.
- **Saved evidence:** explores four isolated retained datasets with no live connection.

The notebook and four-terminal launcher open NSW Charge live mode automatically. For a manual
broker/subscriber setup, start this interface with:

```sh
python3 website/serve_dashboard.py --live --api-url http://127.0.0.1:8765 --port 8501
```

`--api-url` accepts only a loopback HTTP origin. The bridge exposes read-only dashboard
queries and never accepts a browser-supplied proxy target. The default plain launcher
opens saved mode, with Live MQTT replay available in its selector.

Saved evidence choices:

- Paused MQTT demonstration: 687 received events, three active sessions; both
  Albury connector readings are available.
- Completed MQTT network replay: 1,257 received events and 24 completed sessions at
  12 activity sites, with price state at all 430 locations.
- Full dataset validation: 137,031 offline-persisted events and 4,064 completed
  sessions. This is offline SQL evidence, not a full MQTT replay.
- MQTT duplicate delivery test: 464 unique events and 929 deliveries. The 465
  duplicates do not increase the 14 completed sessions or their totals.

Regional energy, station rankings, hourly sessions/tariffs, charging/connected
durations, session filtering, event counts and delivery outcomes use those same
saved records. Prices and usage are synthetic. Source hashes and dataset scopes
are retained in `validation/website_data_provenance.json`.

To refresh the saved evidence from the canonical databases and retained snapshots,
run `python website/build_dashboard_data.py` with the project dependencies. It
opens the evidence databases read-only. Report charts are generated separately
with `python report/build_more_figures.py`.

Third-party libraries: Leaflet 1.9.4 (BSD-2-Clause) and Plotly.js (MIT). Their
copyright/license notices remain in the included library files. The street layer credits OpenStreetMap contributors and requests only the visible tiles through the browser. The optional offline layer credits Natural Earth public-domain geography. Street tiles are not downloaded or bundled.

## Display time

Dashboard charts, status timestamps and delivery logs show NSW local time using
`Australia/Sydney`, including daylight saving. Events, API payloads and database
timestamps remain UTC. Changing the display does not change prices, counts,
session durations or event order. Raw JSON examples intentionally retain UTC.
