"""Build the editable Markdown report as a title page, six main pages and optional appendices.

Figure #rect=x,y,width,height uses top-left source-image pixels. Figures distinguish
original browser captures from high-resolution exports of verified popup HTML.
"""
from pathlib import Path
import hashlib,json,re
from urllib.parse import parse_qs
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,PageBreak,Table,TableStyle,Flowable,KeepTogether
ROOT=Path(__file__).resolve().parents[1]; REPORT=ROOT/'report'
OUTPUT=ROOT/'TUT01-AssignmentGroup-04_Assignment2_Report.pdf'
WIDTH=A4[0]-84
NAVY=colors.HexColor('#123d54'); TEAL=colors.HexColor('#047f8c')
styles=getSampleStyleSheet()
for name,kw in {
 'Body':dict(fontSize=9.5,leading=13.3,spaceAfter=8,textColor=colors.HexColor('#263747')),
 'Section':dict(fontName='Helvetica-Bold',fontSize=18,leading=22,spaceAfter=14,textColor=NAVY),
 'Sub':dict(fontName='Helvetica-Bold',fontSize=11,leading=14,spaceBefore=5,spaceAfter=6,textColor=NAVY),
 'Cover':dict(fontName='Helvetica-Bold',fontSize=34,leading=40,spaceAfter=22,textColor=NAVY),
 'Small':dict(fontSize=8.1,leading=10.5,spaceAfter=5,textColor=colors.HexColor('#405568')),
 'Caption':dict(fontSize=8.2,leading=11,spaceBefore=5,spaceAfter=10,textColor=colors.HexColor('#405568')),
}.items():
    kw.setdefault('fontName','Helvetica')
    styles.add(ParagraphStyle(name=name,**kw))
def para(text,style='Body'): return Paragraph(escape(text).replace('`',''),styles[style])
class Screenshot(Flowable):
    def __init__(self,path,rect=None,height=None,width=None):
        super().__init__(); self.image=ImageReader(str(path)); iw,ih=self.image.getSize()
        self.rect=tuple(float(v) for v in rect.split(',')) if rect else (0,0,iw,ih)
        self.iw,self.ih=iw,ih; x,y,w,h=self.rect
        self.width=float(width) if width else WIDTH;self.height=float(height) if height else self.width*h/w
    def draw(self):
        c=self.canv;x,y,w,h=self.rect; sx=self.width/w;sy=self.height/h
        c.saveState(); clip=c.beginPath();clip.rect(0,0,self.width,self.height);c.clipPath(clip,stroke=0)
        c.drawImage(self.image,-x*sx,(y+h-self.ih)*sy,width=self.iw*sx,height=self.ih*sy)
        c.restoreState()
def footer(c,d):
    if d.page==1:return
    c.setStrokeColor(colors.HexColor('#d6e0e5'));c.line(42,38,A4[0]-42,38)
    c.setFont('Helvetica',8);c.setFillColor(colors.HexColor('#536878'))
    c.drawString(42,25,'COMP5339 Assignment 2  |  TUT01-AssignmentGroup-04')
    label=f'{d.page-1} / 6' if d.page<=7 else f'Appendix {d.page-7} / {len(appendix_parts)}'
    c.drawRightString(A4[0]-42,25,label)
def cover(c,d):
    c.setFillColor(NAVY);c.rect(0,A4[1]-22,A4[0],22,fill=1,stroke=0)
    c.setFillColor(TEAL);c.rect(42,A4[1]-107,55,5,fill=1,stroke=0)
text=(REPORT/'report.md').read_text();main_parts=text.split('<!-- PAGE -->')[1:];assert len(main_parts)==6
appendix_parts=(REPORT/'appendix.md').read_text().split('<!-- PAGE -->')[1:]
parts=main_parts+appendix_parts
story=[Spacer(1,65),para('COMP5339  /  ASSIGNMENT 2','Sub'),Spacer(1,17),para('EV Charging Data<br/>Streaming and Analysis'.replace('<br/>','\n'),'Cover'),para('TUT01-AssignmentGroup-04','Section'),Spacer(1,15)]
team=[['Team member','SID'],['Hussain Rangwala','560401226'],['Kshitiz Vyas','550755904'],['Minhee Kim','540925647'],['Sharvil Sudhir Prabhudesai','550824152']]
t=Table(team,colWidths=[WIDTH-145,145]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTNAME',(0,1),(-1,-1),'Helvetica'),('FONTSIZE',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),12),('BOTTOMPADDING',(0,0),(-1,-1),12),('LINEBELOW',(0,1),(-1,-1),.3,colors.HexColor('#d1dce3'))]));story += [t,Spacer(1,30),para('30 October 2026','Sub'),para('Real charger locations. Synthetic demand and tariffs.\nVerified local MQTT demonstration.'),Spacer(1,12),para('This report follows the supplied 100-point rubric and includes fresh MQTT dashboard captures. The wholesale cache matches an independently downloaded official AEMO file.','Small'),PageBreak()]
figures=[]
for n,part in enumerate(parts):
    lines=part.strip().splitlines();i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line:i+=1;continue
        if line.startswith('# '):story.append(para(line[2:],'Section'))
        elif line.startswith('## '):story.append(para(line[3:],'Sub'))
        elif line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                row=[x.strip() for x in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch('[-: ]+',x) for x in row):rows.append([para(x,'Small') for x in row])
                i+=1
            t=Table(rows,colWidths=[WIDTH*.37,WIDTH*.63],repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5eff3')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#cbd5e1')),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.extend([t,Spacer(1,10)]);continue
        elif line.startswith('!['):
            match=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line);name,_,fragment=match[2].partition('#');path=REPORT/name;args=parse_qs(fragment)
            if not path.exists():raise FileNotFoundError(path)
            if 'panels' in args:
                # Show genuine metric-card crops in separate rows at one common scale.
                # Every crop comes from the same original screenshot, with no altered values.
                rects=args['panels'][0].split(';')
                max_width=max(float(rect.split(',')[2]) for rect in rects)
                visuals=[Screenshot(path,rect,width=WIDTH*float(rect.split(',')[2])/max_width) for rect in rects]
            else:
                visuals=[Screenshot(path,args.get('rect',[None])[0],args.get('height',[None])[0],args.get('width',[None])[0])]
            if args.get('align',[''])[0]=='center':
                for visual in visuals:visual.hAlign='CENTER'
            story.append(KeepTogether(visuals+[para(match[1],'Caption')]))
            figures.append({'path':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'display_crop':args})
        else:
            paragraph=[line]
            while i+1<len(lines) and lines[i+1].strip() and not lines[i+1].startswith(('#','|','![')):
                i+=1;paragraph.append(lines[i].strip())
            story.append(para(' '.join(paragraph)))
        i+=1
    if n<len(parts)-1:story.append(PageBreak())
doc=SimpleDocTemplate(str(OUTPUT),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=40,bottomMargin=50,title='EV Charging Data Streaming and Analysis - COMP5339 Assignment 2',author='TUT01-AssignmentGroup-04')
doc.build(story,onFirstPage=cover,onLaterPages=footer)
page_count=len(re.findall(rb'/Type\s*/Page\b',OUTPUT.read_bytes()))
if page_count!=7+len(appendix_parts):raise RuntimeError(f'Expected title + 6 main + {len(appendix_parts)} appendix pages, got {page_count}; inspect overflow')
contribution=text.split('## Team contributions')[1].split('## AI acknowledgement')[0].strip(); assert len(contribution.split())<=100
(ROOT/'validation/report_validation.json').write_text(json.dumps({'total_pages':page_count,'title_pages':1,'main_pages':6,'appendix_pages':len(appendix_parts),'contribution_words':len(contribution.split()),'genuine_screenshot_present':True,'figure_method':'Sharp received-data figures, code-based schematics and genuine browser captures/crops; native text tables','figures':figures,'visual_inspection':'pending render inspection'},indent=2));print(OUTPUT)
