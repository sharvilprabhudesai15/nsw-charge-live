from pathlib import Path
import re,io,json
from urllib.parse import parse_qs
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'report'
OUTPUT=ROOT/'TUT01-AssignmentGroup-04_Assignment2_Report.docx'
WIDTH=511.28
D=Document()
# Keep the supplied high-resolution figures when this editable copy is saved in Word.
D.settings.element.append(OxmlElement('w:doNotAutoCompressPictures'))
sec=D.sections[0]
sec.page_width=Pt(595.28);sec.page_height=Pt(841.89)
sec.left_margin=sec.right_margin=Pt(42)
sec.top_margin=Pt(40);sec.bottom_margin=Pt(50)
sec.header_distance=Pt(15);sec.footer_distance=Pt(22)
for name,size,leading,after in [('Normal',9.5,13.0,7),('Title',34,40,22),('Subtitle',18,22,14),('Heading 1',18,22,13),('Heading 2',11,14,6),('Caption',8.2,11,9)]:
 s=D.styles[name];s.font.name='Arial';s.font.size=Pt(size);s.font.color.rgb=RGBColor(0,0,0)
 s.paragraph_format.line_spacing=Pt(leading);s.paragraph_format.space_after=Pt(after);s.paragraph_format.space_before=Pt(0)
 s.paragraph_format.widow_control=True
 if name in ['Title','Heading 1','Heading 2']:s.font.bold=True
 if name=='Heading 2':s.paragraph_format.space_before=Pt(4)
 if name=='Caption':s.font.italic=False
for style in D.styles:
 for border in list(style.element.xpath('.//w:pBdr')):border.getparent().remove(border)
D.styles['Caption'].font.bold=False
D.styles['Subtitle'].font.italic=False
D.styles['Normal'].font.color.rgb=RGBColor.from_string('263747')
D.core_properties.title='EV Charging Data Streaming and Analysis'
D.core_properties.subject='COMP5339 Assignment 2 updated report'
D.core_properties.author='TUT01-AssignmentGroup-04'
D.core_properties.keywords='Editable report, EV charging, MQTT, DuckDB'

def p(text,style=None):
 para=D.add_paragraph(text,style)
 return para

def cell_shade(cell,fill):
 pr=cell._tc.get_or_add_tcPr();el=OxmlElement('w:shd');el.set(qn('w:fill'),fill);pr.append(el)

def table(rows,cover=False):
 t=D.add_table(rows=0,cols=2);t.alignment=WD_TABLE_ALIGNMENT.LEFT;t.autofit=False
 widths=[WIDTH-145,145] if cover else [WIDTH*.37,WIDTH*.63]
 for col,w in zip(t.columns,widths):col.width=Pt(w)
 borders=OxmlElement('w:tblBorders')
 for edge in ['top','left','bottom','right','insideH','insideV']:
  e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
 t._tbl.tblPr.append(borders)
 for ri,row in enumerate(rows):
  cells=t.add_row().cells
  trpr=t.rows[-1]._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
  if ri==0:trpr.append(OxmlElement('w:tblHeader'))
  for ci,(cell,text) in enumerate(zip(cells,row)):
   cell.width=Pt(widths[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
   pr=cell._tc.get_or_add_tcPr();margins=OxmlElement('w:tcMar')
   for side,v in [('top',160 if cover else 75),('bottom',160 if cover else 75),('left',140),('right',140)]:
    e=OxmlElement('w:'+side);e.set(qn('w:w'),str(v));e.set(qn('w:type'),'dxa');margins.append(e)
   pr.append(margins)
   pa=cell.paragraphs[0];pa.paragraph_format.space_before=Pt(0);pa.paragraph_format.space_after=Pt(0);pa.paragraph_format.line_spacing=Pt(13 if cover else 10.5)
   if cover and ci==1:pa.alignment=WD_ALIGN_PARAGRAPH.CENTER
   run=pa.add_run(text);run.font.size=Pt(10 if cover else 8.1)
   if ri==0:
    run.bold=True;cell_shade(cell,'123D54');run.font.color.rgb=RGBColor(255,255,255)
   elif ri%2==0:cell_shade(cell,'F2F6F8')
 spacer=p('');spacer.paragraph_format.space_after=Pt(0);spacer.paragraph_format.line_spacing=Pt(5);spacer.paragraph_format.space_before=Pt(0)
 return t

pa=p('COMP5339  /  ASSIGNMENT 2','Heading 2');pa.paragraph_format.space_before=Pt(65);pa.paragraph_format.space_after=Pt(28)
p('EV Charging Data Streaming\nand Analysis','Title')
p('TUT01-AssignmentGroup-04','Subtitle')
table([['Team member','SID'],['Hussain Rangwala','560401226'],['Kshitiz Vyas','550755904'],['Minhee Kim','540925647'],['Sharvil Sudhir Prabhudesai','550824152']],True)
pa=p('30 October 2026','Heading 2');pa.paragraph_format.space_before=Pt(24)
p('Real charger locations. Synthetic demand and tariffs.\nVerified local MQTT demonstration.')
pa=p('This report follows the supplied 100-point rubric and includes fresh MQTT dashboard captures. The wholesale cache matches an independently downloaded official AEMO file.');pa.paragraph_format.space_before=Pt(6)
for r in pa.runs:r.font.size=Pt(8.1)

main=D.add_section(WD_SECTION_START.NEW_PAGE)
main.footer.is_linked_to_previous=False
num=OxmlElement('w:pgNumType');num.set(qn('w:start'),'1');main._sectPr.append(num)
foot=main.footer.paragraphs[0];foot.paragraph_format.space_after=Pt(0);foot.paragraph_format.line_spacing=Pt(10);foot.paragraph_format.keep_with_next=False;foot.paragraph_format.keep_together=False
foot.paragraph_format.left_indent=Pt(0);foot.paragraph_format.right_indent=Pt(0)
foot.paragraph_format.tab_stops.add_tab_stop(Pt(WIDTH-30))
r=foot.add_run('COMP5339 Assignment 2  |  TUT01-AssignmentGroup-04\t');r.font.size=Pt(8);r.font.color.rgb=RGBColor.from_string('536878')
r=foot.add_run();fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');r._r.addnext(fld)
r=foot.add_run(' / 6');r.font.size=Pt(8)

source=(REPORT/'report.md').read_text()
appendix_parts=(REPORT/'appendix.md').read_text().split('<!-- PAGE -->')[1:]
parts=source.split('<!-- PAGE -->')[1:]+appendix_parts
figures=[]
for section_index,part in enumerate(parts):
 if section_index==6:
  appendix=D.add_section(WD_SECTION_START.NEW_PAGE)
  appendix.footer.is_linked_to_previous=False
  number=OxmlElement('w:pgNumType');number.set(qn('w:start'),'1');appendix._sectPr.append(number)
  ap=appendix.footer.paragraphs[0];ap.paragraph_format.space_after=Pt(0);ap.paragraph_format.line_spacing=Pt(10)
  ar=ap.add_run('COMP5339 Assignment 2  |  TUT01-AssignmentGroup-04   |   Appendix ');ar.font.size=Pt(8);ar.font.color.rgb=RGBColor.from_string('536878')
  field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');ap._p.append(field)
  ar=ap.add_run(f' / {len(appendix_parts)}');ar.font.size=Pt(8)
 lines=part.strip().splitlines();i=0
 while i<len(lines):
  line=lines[i].strip()
  if not line:i+=1;continue
  if line.startswith('# '):
   pa=p(line[2:],'Heading 1')
   if section_index>0 and section_index!=6:pa.paragraph_format.page_break_before=True
  elif line.startswith('## '):p(line[3:],'Heading 2')
  elif line.startswith('|'):
   rows=[]
   while i<len(lines) and lines[i].strip().startswith('|'):
    row=[x.strip() for x in lines[i].strip().strip('|').split('|')]
    if not all(re.fullmatch('[-: ]+',x) for x in row):rows.append(row)
    i+=1
   table(rows);continue
  elif line.startswith('!['):
   match=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line);caption,ref=match.groups()
   name,_,fragment=ref.partition('#');args=parse_qs(fragment);original=Image.open(REPORT/name).convert('RGB')
   rects=args.get('panels',[None])[0]
   rects=rects.split(';') if rects else [args.get('rect',[None])[0]]
   max_width=max(float(r.split(',')[2]) for r in rects) if 'panels' in args else None
   for rect in rects:
    if rect:
     x,y,w,h=map(float,rect.split(','));im=original.crop((int(x),int(y),int(x+w),int(y+h)))
    else:im=original.copy();w,h=im.size
    width=WIDTH*w/max_width if max_width else float(args.get('width',[WIDTH])[0])
    buf=io.BytesIO();im.save(buf,format='PNG');buf.seek(0)
    pa=p('');pa.paragraph_format.space_after=Pt(0);pa.paragraph_format.space_before=Pt(0);pa.paragraph_format.line_spacing=1;pa.paragraph_format.keep_with_next=True
    if args.get('align',[''])[0]=='center':pa.alignment=WD_ALIGN_PARAGRAPH.CENTER
    shape=pa.add_run().add_picture(buf,width=Pt(width))
    shape._inline.docPr.set('descr',caption)
   pa=p(caption,'Caption');pa.paragraph_format.space_before=Pt(4)
   figures.append(caption)
  else:
   text=[line]
   while i+1<len(lines) and lines[i+1].strip() and not lines[i+1].startswith(('#','|','![')):
    i+=1;text.append(lines[i].strip())
   p(' '.join(text))
  i+=1
D.save(OUTPUT)
# All paragraphs and table cells remain native text; high-resolution figure exports are embedded.
actual='\n'.join(pa.text for pa in D.paragraphs)+'\n'+'\n'.join(c.text for t in D.tables for row in t.rows for c in row.cells)
for part in parts:
 lines=part.strip().splitlines();i=0
 while i<len(lines):
  line=lines[i].strip()
  if not line:i+=1;continue
  if line.startswith('!['):assert re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line).group(1) in actual
  elif line.startswith('|'):
   vals=[x.strip() for x in line.strip('|').split('|')]
   if not all(re.fullmatch('[-: ]+',x) for x in vals):
    for value in vals:assert value in actual,value
  elif line.startswith('#'):assert line.lstrip('# ') in actual
  else:
   text=[line]
   while i+1<len(lines) and lines[i+1].strip() and not lines[i+1].startswith(('#','|','![')):
    i+=1;text.append(lines[i].strip())
   assert ' '.join(text) in actual,' '.join(text)
  i+=1
print(OUTPUT)
print(f'All source text, {len(D.tables)} tables and {len(figures)} figure captions preserved as editable Word content.')
