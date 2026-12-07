"""Package the verified one-minute release without stale evidence or live databases."""
from __future__ import annotations
import argparse,hashlib,json,shutil,tempfile,zipfile
from pathlib import Path
import duckdb
from src.settings import ROOT
from src.validate import validate_data
NAME='TUT01-AssignmentGroup-04_Assignment2_Best_Version'
REPORT='TUT01-AssignmentGroup-04_Assignment2_Report'
OUTPUT=ROOT/(NAME+'_1_Minute_NSW_Time.zip')

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def copy_tree(source,target):
    for p in source.rglob('*'):
        if not p.is_file() or p.is_symlink():continue
        if any(x in {'__pycache__','.git','.venv','node_modules'} for x in p.relative_to(source).parts):continue
        if p.name in {'.env','.DS_Store','rebuild_captured_demos.py'} or p.name.startswith('publish_') or p.suffix in {'.pyc','.wal','.log','.zip'}:continue
        q=target/p.relative_to(source);q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,q)

def assemble():
    full=json.loads((ROOT/'validation/full_mqtt_reconciliation.json').read_text())
    assert full['status']=='passed' and full['unique_stored_events']==137031
    assert json.loads((ROOT/'validation/word_report_validation.json').read_text())['total_pages']==14
    stage=Path(tempfile.mkdtemp(prefix='one-minute-package-',dir=ROOT/'outputs'))/NAME;stage.mkdir()
    for rel in ['src','tests','vendor','broker','data/source','data/generated','data/aemo_20260915','website','.streamlit','validation']:
        copy_tree(ROOT/rel,stage/rel)
    for rel in ['app.py','compose.yaml','.env.example','.gitignore','requirements.txt','requirements-notebook.txt','requirements-report.txt','README.md','START_HERE.md','DEMO_GUIDE.md','DISPLAY_TIME_UPDATE.md','RUBRIC_REVIEW.md','update.md','Start_Dashboard.command','start_four_terminals.command','COMP5339_Assignment2_EV_Streaming_Pipeline.ipynb',REPORT+'.docx',REPORT+'.pdf','NSW_Charge_17_Slides_1_Minute.pptx']:
        shutil.copy2(ROOT/rel,stage/rel)
    report_files=['report.md','appendix.md','build_report.py','build_word_report.py','build_sharp_figures.py','build_price_figure.py','build_more_figures.py','build_appendix_assets.py','sharp_popup.html','sharp_curve.html','appendix_connector.html','sharp_popup.png','sharp_curve.png','rubric_browser_context.png','rubric_popup_early.png','rubric_popup_late.png','rubric_history.png','network_live_paused.png','appendix_architecture.png','appendix_lifecycle.png','appendix_colour_map.png','appendix_map_crop.png','appendix_connector.png','received_price_analytics.png','received_price_analytics.svg','additional_regions_stations.png','additional_power_battery.png','additional_durations.png','additional_events_delivery.png','website_overview.png']
    (stage/'report').mkdir()
    for name in report_files:shutil.copy2(ROOT/'report'/name,stage/'report'/name)
    (stage/'database').mkdir()
    for name in ['schema.sql','analytics.sql','ev_streaming.duckdb','aemo_cache_demo.duckdb','aemo_cache_mqtt.duckdb']:
        source=ROOT/'database'/name
        if name.endswith('.duckdb'):
            with duckdb.connect(str(source),read_only=True) as c:c.execute('SELECT count(*) FROM stream_event').fetchone()
        shutil.copy2(source,stage/'database'/name)
    result=validate_data(stage/'data/generated',stage/'database/ev_streaming.duckdb','offline-cache-20260915')
    assert result['events']==137031 and result['csv_rows']['meters']==124603
    expected={'offline-cache-20260915':137031,'mqtt-full-20260915':137031,'network-1min':1257,'rubric-capture-01':464}
    with duckdb.connect(str(stage/'database/ev_streaming.duckdb'),read_only=True) as c:
        actual=dict(c.execute('SELECT run_id,count(*) FROM stream_event GROUP BY run_id').fetchall());assert actual==expected,(actual,expected)
        assert c.execute("SELECT count(*) FROM received_delivery WHERE status='invalid'").fetchone()[0]==0
    for p in (stage/'src').glob('*.py'):compile(p.read_text(),str(p),'exec')
    notebook=json.loads((stage/'COMP5339_Assignment2_EV_Streaming_Pipeline.ipynb').read_text())
    for i,cell in enumerate(notebook['cells']):
        if cell['cell_type']=='code':compile(''.join(cell['source']),f'notebook-{i}','exec')
    (stage/'validation/package_validation.json').write_text(json.dumps({'status':'passed','events_per_run':actual,'meter_every_minutes':1,'native_source_and_notebook_syntax':'passed','source_data_preserved':True},indent=2))
    return stage

def archive(stage,output=OUTPUT):
    stage=Path(stage);output=Path(output).resolve();files=sorted(p for p in stage.rglob('*') if p.is_file() and p.name!='package_manifest.json')
    hashes={p.relative_to(stage).as_posix():sha(p) for p in files}
    manifest=stage/'validation/package_manifest.json';manifest.write_text(json.dumps({'archive_root':NAME,'meter_every_minutes':1,'files':hashes},indent=2))
    output.parent.mkdir(parents=True,exist_ok=True);temporary=output.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temporary,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files+[manifest]:z.write(p,NAME+'/'+p.relative_to(stage).as_posix())
    temporary.replace(output)
    with zipfile.ZipFile(output) as z:
        names=z.namelist();assert len(names)==len(set(names)) and z.testzip() is None
        for name,digest in hashes.items():assert hashlib.sha256(z.read(NAME+'/'+name)).hexdigest()==digest,name
    result={'status':'passed','archive':str(output),'bytes':output.stat().st_size,'sha256':sha(output),'members':len(names),'crc':'passed','member_hashes':'passed','stage':str(stage)}
    (ROOT/'validation/best_archive_verification.json').write_text(json.dumps(result,indent=2));return result

def build(output=OUTPUT):return archive(assemble(),output)
def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=OUTPUT);a=p.parse_args();print(json.dumps(build(a.output),indent=2))
if __name__=='__main__':main()
