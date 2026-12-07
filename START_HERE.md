# Open the NSW Charge live dashboard

Extract the ZIP completely, then double-click **Start_Dashboard.command** on macOS.
Alternatively, run `python3 website/serve_dashboard.py` from the extracted folder
(or `py website/serve_dashboard.py` on Windows). Keep the terminal open and use the printed URL.

The NSW Charge interface offers **Saved evidence** and **Live MQTT replay**.
Saved examples work without a broker. For the assessed live demonstration, run the
notebook, `python -m src.demo_runtime`, or `start_four_terminals.command`; these start
the MQTT pipeline and open the same NSW Charge interface in live mode on their printed URL.

Click **Focus selected charger** for streets, then the marker for current details,
connector/car readings, energy curves and stored history. Live mode checks every
five seconds. Street tiles require internet; an offline regional map remains available.

See README.md for pipeline setup and website/README.md for interface details.
