# One minute validation evidence

This directory contains evidence for the regenerated one-minute release. Historical five-minute replay logs are outside the new submission.

- `data_validation.json`: full CSV integrity, one-minute sampling, event IDs/order, mapping, physics and offline SQL reconciliation.
- `one_minute_unit_tests.txt` and `clean_environment_unit_tests.txt`: fresh 54-test passing runs. Two new tests cover clock/ACK/early-wake pacing and labelled NSW connector axes.
- `clean_install_and_sql_validation.json`: clean requirements installation, pinned DuckDB compatibility, and executed analytics.sql examples. Empty active-session and invalid-message queries are expected for a completed valid run.
- `network_demo_live_validation.json`: real-broker 1,257-event network replay, 24 complete sessions and all 430 priced locations. `network_publication_log.jsonl` records high-resolution publication calls.
- `rubric_live_validation.json`: real-broker 464-event detail replay, with 929 deliveries after overlapping resume and duplicate publication. Completed totals remain 14 sessions, 467.81 kWh and AUD 339.82. `rubric_publication_log.jsonl` records all publication calls.
- `rubric_prefix42.json` and `rubric_prefix43.json`: compatible snapshot filenames retained by the figure builder. In this revision they contain the actual new prefixes of 153 and 154 events, with 25 and 26 one-minute meters. Counts and timestamps inside each file are authoritative.
- `rubric_browser_validation.json`: the same open live popup advances from 14:15 to 14:16 AEST without another marker click.
- `connector_demo_snapshot.json`: paused network state after 687 events, with 17 and five received meters on the Albury connectors.
- `report_capture_validation.json`: genuine browser captures of Saved evidence mode for Figure G1 and browser-rendered application popup exports. Saved and live captures are labelled separately.
- `combined_snapshot.json`, `combined_analytics.json` and `combined_selected_station.json`: completed network API responses behind the received price/activity figure.
- `website_data_provenance.json`: hashes and scopes of the four saved website datasets.
- `appendix_assets_provenance.json`, `additional_figures_provenance.json`, `price_figure_provenance.json` and `sharp_figure_exports.json`: figure sources, sampling scopes, NSW display time and hashes.
- `report_validation.json` and `word_report_validation.json`: page counts, figure/native-content checks, output hashes and rendered visual review.
- `aemo_official_verification.json`, the official-download capture and verification checks: retained original wholesale-cache provenance. The five-minute wholesale input is unchanged.

All visible dashboard/report time labels use Australia/Sydney. Raw payload and database timestamps remain UTC. Publication intervals use perf_counter_ns(), not a wall clock. Windows behaviour is regression-tested with simulated clock/ACK conditions; a native Windows execution is not claimed.

Full replay evidence is generated only after every new event has passed through the real local Mosquitto broker: `full_mqtt_live_validation.json`, `full_mqtt_publication_log.jsonl`, and `full_mqtt_reconciliation.json`. The integrated database and final ZIP are assembled only after that validation passes.

Completed full replay: 137,031 unique events, 137,031 deliveries, zero invalid, zero event-ID differences from offline, 242.7 minutes, minimum logged interval 0.100126 seconds. The full_mqtt_reconciliation.json file records these measured results.

31 October assessment fixes: the validator waits for both unique-event and raw-delivery targets and reports observed/required counts on timeout. A rapid publisher resume also enforces the previous publication interval. All 54 tests and a fresh 464-event/929-delivery real-MQTT duplicate replay passed. Historical 52-test and full-replay logs retain their original execution scope.
