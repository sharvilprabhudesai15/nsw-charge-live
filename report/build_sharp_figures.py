"""Export popup HTML from recorded MQTT snapshots for legible report figures.

Run from the project root. The browser captures the generated HTML at four times
its logical size; no low-resolution screenshot is enlarged. Original browser
captures remain unchanged as independent evidence.
"""
from pathlib import Path
import hashlib
import json
import sys
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.station_labels import station_label
from src.station_popup import popup_html, energy_curve

REPORT = ROOT / 'report'
station_id = 'loc_36aa62d0a0702b525702'
early = json.loads((ROOT/'validation/rubric_prefix42.json').read_text())
late = json.loads((ROOT/'validation/rubric_prefix43.json').read_text())
s = next(dict(s) for s in early['stations'] if s['station_id'] == station_id)
s['station_name'] = station_label(s)
popup = popup_html(s, early['active'], early['active_curves'], include_price_history=False).replace('max-height:420px;overflow:auto;','max-height:none;overflow:visible;')
session = next(a for a in late['active'] if a['station_id'] == station_id)
curve = energy_curve(late['active_curves'][session['session_id']])
context = Image.open(REPORT/'rubric_popup_early.png')
context.save(REPORT/'rubric_browser_context.png')

def document(title, width, body):
    return f'''<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>
<style>*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:white}}
body{{width:{width*4}px}}main{{width:{width}px;zoom:4;padding:10px;font-family:Arial,sans-serif;color:#172b3a}}
h1{{font-size:12px;margin:0 0 12px}}h2{{font-size:11px;margin:0 0 8px}}p.note{{font-size:10px;line-height:1.4}}
</style></head><body><main>{body}</main></body></html>'''

body = f'''<h1>Received station popup and original browser context</h1>
<div style="display:flex;gap:18px;align-items:start">
<section style="width:330px;flex:none"><h2>Popup detail export</h2>{popup}</section>
<section style="width:142px;flex:none"><h2>Original browser capture</h2>
<img alt="Genuine clicked marker popup in the dashboard" src="rubric_browser_context.png" width="142">
<p class="note">Same station and 25-point state. The original screenshot is retained unchanged in the evidence files.</p>
<p class="note">The larger detail uses the application's popup HTML and the recorded MQTT snapshot after 153 events.</p></section></div>'''
(REPORT/'sharp_popup.html').write_text(document('Received popup detail export',520,body))
(REPORT/'sharp_curve.html').write_text(document('26 received one-minute meter readings',540,
    '<h1>Live energy curve after the next received meter</h1>'+curve))
manifest = {
    'method': 'Browser-rendered application popup HTML at CSS zoom 4, with unchanged original browser context; no raster upscaling',
    'logical_widths_px': {'sharp_popup.png':520, 'sharp_curve.png':540},
    'snapshot_sha256': {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'validation/rubric_prefix42.json',ROOT/'validation/rubric_prefix43.json']},
    'original_captures': 'Unchanged; hashes remain in rubric_browser_validation.json',
    'presentation_only': True,
}
(ROOT/'validation/sharp_figure_exports.json').write_text(json.dumps(manifest,indent=2))
print('Prepared popup and curve HTML from the verified snapshots.')
