from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'deliverables' / 'demo'
OUT.mkdir(parents=True, exist_ok=True)
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
DARK = RGBColor(13, 53, 44)
MID = RGBColor(34, 91, 74)
LIME = RGBColor(199, 229, 163)
CREAM = RGBColor(247, 249, 242)
INK = RGBColor(36, 62, 52)
MUTED = RGBColor(105, 125, 108)
WHITE = RGBColor(255, 255, 255)

def box(slide, x, y, w, h, fill, radius=True, border=None):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid(); shape.fill.fore_color.rgb = fill
    shape.line.fill.background() if border is None else None
    if border is not None: shape.line.color.rgb = border
    return shape

def txt(slide, s, x, y, w, h, size=20, color=INK, bold=False, align=None):
    frame = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    frame.clear(); frame.word_wrap = True
    p = frame.paragraphs[0]; p.text = s
    p.font.name = 'DejaVu Sans'; p.font.size = Pt(size); p.font.bold = bold; p.font.color.rgb = color
    if align: p.alignment = align
    return frame

def base(n, section, dark=False):
    slide = prs.slides.add_slide(BLANK)
    box(slide, 0, 0, 13.333, 7.5, DARK if dark else CREAM, False)
    txt(slide, 'CAMPUSOPS', .55, .35, 3.0, .35, 14, LIME if dark else MID, True)
    txt(slide, section.upper(), 9.5, .37, 3.2, .3, 10, LIME if dark else MUTED, True, PP_ALIGN.RIGHT)
    txt(slide, f'{n:02d} / 04', 11.6, 7.08, 1.15, .22, 10, LIME if dark else MUTED, False, PP_ALIGN.RIGHT)
    return slide

s = base(1, 'Purpose', True)
txt(s, 'One report.\nOne accountable repair.', .7, 1.2, 7.8, 1.8, 37, WHITE, True)
txt(s, 'A campus facility service workspace that follows every issue from reporting to verification.', .73, 3.4, 6.5, .9, 19, LIME)
for i, (big, small) in enumerate([('REPORT', 'Easy location-led intake'), ('ACT', 'Scoped staff work'), ('VERIFY', 'Reporter closes the loop')]):
    x=.7+i*4.1
    box(s,x,5.45,3.75,1.15,MID)
    txt(s,big,x+.18,5.6,3.35,.3,15,WHITE,True)
    txt(s,small,x+.18,5.98,3.35,.35,11,LIME)

s = base(2, 'Service journey')
txt(s, 'A clear path from issue to evidence', .63, 1.0, 11.8, .65, 30, INK, True)
steps=[('01','Submit','Building + exact spot'),('02','Triage','Priority + category'),('03','Assign','Coordinator or owner'),('04','Repair','Technician updates'),('05','Verify','Reporter confirms'),('06','Review','Audit + reporting')]
for i,(num,title,desc) in enumerate(steps):
    x=.55+(i%3)*4.2; y=2.0+(i//3)*2.2
    box(s,x,y,3.86,1.72,WHITE,border=RGBColor(223,232,217))
    box(s,x+.2,y+.22,.58,.45,MID)
    txt(s,num,x+.2,y+.29,.58,.26,10,WHITE,True,PP_ALIGN.CENTER)
    txt(s,title,x+.96,y+.22,2.55,.45,19,INK,True)
    txt(s,desc,x+.96,y+.82,2.55,.55,12,MUTED)

s = base(3, 'Working modules')
txt(s, 'One system, five role views', .63, 1.0, 11.7, .65, 30, INK, True)
cards=[('INTAKE & TRIAGE','Campus catalog, optional photo, safety rule, category routing'),
       ('WORK & NOTIFICATIONS','Assignment, revision checks, timeline, email outbox'),
       ('MAINTENANCE','Assets, schedules, checklists, findings, recurrence'),
       ('REPORTING & AUDIT','SLA metrics, duplicate linking, CSV/JSON export')]
for i,(head,desc) in enumerate(cards):
    x=.6+(i%2)*6.28; y=2.05+(i//2)*2.12
    box(s,x,y,5.9,1.72,WHITE,border=RGBColor(223,232,217))
    box(s,x+.2,y+.25,.10,1.14,MID,False)
    txt(s,head,x+.48,y+.24,5.12,.42,15,MID,True)
    txt(s,desc,x+.48,y+.78,5.05,.68,13,INK)

s = base(4, 'Build verification', True)
txt(s, 'Built and tested.\nReady for a campus walkthrough.', .7, 1.1, 11.8, 1.35, 34, WHITE, True)
items=[('69','backend tests run'),('5','roles in browser walkthrough'),('4','connected workflow modules')]
for i,(big,small) in enumerate(items):
    x=.7+i*4.16
    box(s,x,3.48,3.85,1.35,MID)
    txt(s,big,x+.2,3.58,.8,.55,28,LIME,True)
    txt(s,small,x+1.08,3.7,2.5,.7,13,WHITE)
txt(s, 'Next gates: real category owners, approved SLA policy, and staging deployment.', .73, 5.38, 11.7, .9, 18, LIME)
txt(s, 'Current walkthrough uses synthetic demo data.', .73, 6.55, 10.8, .4, 12, WHITE)

assert len(prs.slides) == 4
prs.save(OUT / 'campusops-demo-4-slides.pptx')
print(OUT / 'campusops-demo-4-slides.pptx')
