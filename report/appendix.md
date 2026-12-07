# Supporting diagrams and received dashboard evidence

<!-- PAGE -->
# Appendix A. System and event flow

These schematics explain the implemented pipeline and connector lifecycle. They are explanatory diagrams, not captured performance measurements.

![Figure A1. The prepared Assignment 1 stations feed generation and ordered MQTT publication. Mosquitto routes messages to the subscriber, which validates and commits them to DuckDB. Its local HTTP API supplies the dashboard; the browser never opens the database.](appendix_architecture.png#width=490)

The subscriber acknowledges a QoS 1 delivery only after its storage transaction commits. Run/event keys prevent duplicate messages from increasing completed energy or revenue. The same received data supports current-state and historical queries.

![Figure A2. Conceptual event lifecycle, without invented absolute times. A first or changed tariff becomes a price_update. session_start occupies a connector; meter events report progress; session_end represents unplug and releases the connector. Charge completion is a timestamp carried in session_end, not a fifth MQTT event type.](appendix_lifecycle.png#width=490)

Charging duration ends at charge_end_ts; connected duration ends at end_ts and can include idle time. Thus a charged vehicle can still occupy its connector until unplug. Price events can occur independently of session events; the diagram shows their roles rather than prescribing a universal event sequence.

<!-- PAGE -->
# Appendix B. Marker colours and occupancy

The marker background follows received connector occupancy: green means zero occupied connectors, yellow means some occupied with capacity remaining, and red means all simulated connectors occupied. The legend also counts stations in each state.

![Figure B1. Map view of the saved network-1min MQTT snapshot after its first 687 events. The labels show price per kWh and occupied/capacity. Values and colours are unchanged; the full capture is retained with the validation evidence.](appendix_map_crop.png#width=390&align=center)

| Marker state | Stations at the captured pause |
|---|---|
| Green - no connectors occupied | 428 stations |
| Yellow - some connectors occupied | 1 station; Moonee Beach is 1/15 occupied |
| Red - all connectors occupied | 1 station; Albury is 2/2 occupied |

All 430 stations have received price state. Occupied markers render above green markers so their status remains visible in dense areas. Yellow labels use dark text for contrast.

This is received simulated event state, not the physical availability of these sites today. A completed replay correctly returns all connectors to free and all markers to green. The full 1,257-event network replay ends with zero active and 24 completed sessions.

<!-- PAGE -->
# Appendix C. Cars and connector progress

The one-minute network demonstration was paused after 687 genuine MQTT events at 08:36 AEST on 15 September 2026. Both occupied Albury connectors now have received meter data. The exact values below were reconciled with the subscriber API.

![Figure C1. Sharp export of the application's actual popup HTML for 441 Kiewa Street, Albury, at 08:36 AEST on 15 September 2026. Each connector has its own vehicle, power, cumulative energy, battery percentage and energy mini-curve. The connector-focused export removes the scrolling bound and omits the separate price panel. All displayed received values are preserved.](appendix_connector.png#width=270&align=center)

| Active connector | Latest received readings |
|---|---|
| 1 - BYD Dolphin | 45.7 kW; 12.55 kWh; SoC 52.3%; 17 one-minute meter points |
| 2 - Hyundai Ioniq 5 | 50.0 kW; 3.42 kWh; SoC 41.9%; five one-minute meter points |

A single received meter produces one plotted point. An active session without a meter is labelled as waiting; no power, energy or battery percentage is invented. All active connectors appear in the scrollable popup, with up to 60 received points per curve.

<!-- PAGE -->
# Appendix D. Regional usage and station rankings

These charts summarise the full canonical dataset after offline persistence: 430 physical locations and 4,064 completed sessions. They use the same run-scoped SQL views as the dashboard. They are not evidence of a full-dataset MQTT replay.

![Figure D1. Ten SA4 regions and ten stations ranked by completed energy for offline-cache-20260915. Duplicate addresses retain distinct station identities and separate bars. The charts use the project's canonical 15 September dataset, rather than the reference report's different totals.](additional_regions_stations.png#width=490)

The highest-energy region is Sydney - North Sydney and Hornsby, with 360 completed sessions, 9,130.35 kWh and AUD 6,088.58 simulated revenue. Rankings describe generated demand at modelled capacities; they do not measure real-world charger performance.

| Scope | Canonical completed totals |
|---|---|
| All regions and stations | 4,064 sessions; 102,641.13 kWh; AUD 69,570.23 |
| Source and verification | Offline DuckDB views; totals reconcile to generated sessions |

The website's Regions and stations view also provides the full SA4 table, energy rankings, average charging/connected durations and searchable completed sessions. Every dataset choice uses its own run and transport label.

<!-- PAGE -->
# Appendix E. Power energy and battery readings

The 17 one-minute meter readings below belong to Albury Connector 1, BYD Dolphin, in the paused 687-event MQTT demonstration. Power, cumulative energy and battery percentage use their own labelled scales, so unlike units are not combined on a single axis.

![Figure E1. Actual received power, energy and battery readings at one-minute intervals from 08:20 to 08:36 AEST on 15 September 2026. Latest values are 45.65 kW, 12.553 kWh and SoC 52.3%. Lines connect received samples; no additional meter observations are implied.](additional_power_battery.png#width=490)

![Figure E2. Mean charging and connected duration by modelling class for the separate full offline dataset. The gap is time connected after charge completion. Urban/regional labels are modelling proxies derived from the station mapping.](additional_durations.png#width=490)

| Modelling class | Completed sessions and mean durations |
|---|---|
| Regional | 1,737 sessions; charging 28.90 min; connected 31.97 min |
| Urban | 2,327 sessions; charging 31.97 min; connected 34.92 min |

<!-- PAGE -->
# Appendix F. Event types and duplicate deliveries

This evidence uses rubric-capture-01, the separate report-detail MQTT run. Its 464 unique events complete 14 sessions. An overlapping resume and repeated publication produce 929 received copies: 464 accepted events and 465 duplicates, with zero invalid deliveries.

![Figure F1. Unique events by type and raw delivery outcomes from the genuine MQTT report-detail database. Repeated deliveries remain visible for audit but do not become new session facts or increase completed energy/revenue.](additional_events_delivery.png#width=490)

| Stored MQTT result | Reconciled value |
|---|---|
| Unique events and deliveries | 464 logical events; 929 deliveries; 465 duplicates |
| Completed sessions and energy | 14 sessions; 467.81 kWh |
| Simulated revenue | AUD 339.82, unchanged by duplicate replay |

## Message examples and their purpose

All types share schema_version, event_id, event_ts and station_id. The publisher adds run_id, dataset_sha256 and published_at. Full unchanged source examples can be expanded in the website's Events and delivery view and exported in its evidence JSON.

| Event type | Payload fields and resulting state |
|---|---|
| price_update | price_per_kwh and wholesale_per_kwh; updates the station tariff only when it first appears or changes |
| session_start | session_id, connector_id and vehicle_model; occupies the connector |
| meter | power_kw, energy_kwh and soc_pct; adds a received progress observation |
| session_end | energy_kwh, cost_aud and charge_end_ts; event_ts is unplug time and releases the connector |

The latest delivery table retains receipt time, topic, accepted/duplicate/invalid outcome and diagnostic error. The entire raw-delivery history remains in DuckDB; the website shows a saved latest-30 excerpt. Evidence comes from this project's databases, not copied reference logs.

<!-- PAGE -->
# Appendix G. NSW Charge saved replay results

The NSW Charge interface is now the default for notebook and four-terminal demonstrations. These launch it in Live MQTT replay mode. Start_Dashboard.command opens the same interface for saved examples; its Data source selector can connect to the local subscriber API. Keep the server terminal open.

![Figure G1. NSW Charge dashboard in Saved evidence mode, showing retained MQTT replay results after 687 one-minute events. This image has no live MQTT connection. Albury shows both connector readings, tariff and occupancy from the saved API snapshot. Live MQTT replay is a separate mode that polls the subscriber API every five seconds.](website_overview.png#width=420&align=center)

The four views cover network and connectors, prices and activity, regions and stations, and events and delivery. A clicked marker opens source details, current tariff/occupancy, all active connector readings and energy curves, completed history and price history. Refreshes update existing markers and popup contents without resetting zoom; a deliberate marker click can pan once to fit its popup.

Live reads retain one selected run and never substitute saved values during connection failure. The independent subscriber continues to own DuckDB and receive MQTT. Saved evidence mode offers four labelled retained datasets. Street names use online OpenStreetMap tiles with attribution; a bundled regional overview is available offline. The website remains local only. The earlier Streamlit interface and its historical report captures remain available, while the launcher defaults use the NSW Charge interface.
