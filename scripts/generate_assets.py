#!/usr/bin/env python3
"""Rebuild deterministic public fixtures. Requires Pillow and reportlab."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


def font(size: int, bold: bool = False):
    from PIL import ImageFont
    candidates = [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / ("msyhbd.ttc" if bold else "msyh.ttc"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def draw_images() -> None:
    from PIL import Image, ImageDraw
    out = ASSETS / "images"
    out.mkdir(parents=True, exist_ok=True)

    im = Image.new("RGB", (900, 560), "#f7f4ea")
    d = ImageDraw.Draw(im)
    d.text((35, 24), "Observation Grid", fill="#20242a", font=font(34, True))
    for x in (300, 600): d.line((x, 85, x, 525), fill="#a8adb5", width=3)
    for y in (230, 380): d.line((35, y, 865, y), fill="#a8adb5", width=3)
    items = [((155,155),"ANCHOR","#2673b8"),((450,155),"TREE","#2f8d4e"),((745,155),"BRIDGE","#914f9e"),
             ((155,305),"BOAT","#2a8791"),((450,305),"LIGHTHOUSE","#d34e4e"),((745,305),"CLOCK","#bb7225"),
             ((155,455),"KEY","#75542c"),((450,455),"BENCH","#4b5968"),((745,455),"FLAG","#3459a5")]
    for (x,y), label, color in items:
        d.ellipse((x-32,y-32,x+32,y+32), fill=color, outline="#222", width=3)
        box=d.textbbox((0,0),label,font=font(18,True)); d.text((x-(box[2]-box[0])/2,y+42),label,fill="#20242a",font=font(18,True))
    d.polygon([(450,218),(420,263),(480,263)], fill="#f4d03f", outline="#222")
    im.save(out / "scene-grid.png")

    im = Image.new("RGB", (1000, 620), "white"); d=ImageDraw.Draw(im)
    d.text((45,25),"Quarterly Delivery: Target vs Actual",fill="#17202a",font=font(32,True))
    targets=[80,90,100,110]; actual=[75,96,118,113]
    base=540; scale=3.6
    for i,q in enumerate(["Q1","Q2","Q3","Q4"]):
        x=120+i*220
        d.rectangle((x,base-targets[i]*scale,x+55,base),fill="#9aa6b2")
        d.rectangle((x+65,base-actual[i]*scale,x+120,base),fill="#2e86de")
        d.text((x+15,550),q,fill="#222",font=font(24,True))
        d.text((x+5,base-targets[i]*scale-30),str(targets[i]),fill="#444",font=font(18))
        d.text((x+72,base-actual[i]*scale-30),str(actual[i]),fill="#174a77",font=font(18))
    d.rectangle((720,70,750,95),fill="#9aa6b2"); d.text((760,66),"Target",fill="#222",font=font(20))
    d.rectangle((720,110,750,135),fill="#2e86de"); d.text((760,106),"Actual",fill="#222",font=font(20))
    im.save(out / "quarterly-chart.png")

    im = Image.new("RGB", (720,920), "#eee9de"); d=ImageDraw.Draw(im)
    d.rectangle((78,35,642,885),fill="#fffdf6",outline="#7d7467",width=2)
    lines=[("RIVER CORNER STORE",32,True),("Receipt # RC-1842",21,False),("2026-07-14  18:42",21,False),("",16,False),
           ("Tea                    28.00",23,False),("  Tea discount          -3.00",20,False),
           ("Notebook               40.00",23,False),("  Notebook discount     -1.50",20,False),
           ("",16,False),("Subtotal                63.50",24,True),("Tax 6%                   3.81",23,False),
           ("TOTAL                   67.31",28,True),("",16,False),("Thank you",22,False)]
    y=75
    for text_,size,bold in lines:
        d.text((115,y),text_,fill="#2c2925",font=font(size,bold)); y+=size+20
    im.save(out / "receipt.png")

    im=Image.new("RGB",(1100,700),"#f8fafc"); d=ImageDraw.Draw(im)
    nodes={"提交":(90,300),"自动校验":(280,300),"补充材料":(475,510),"主管批准":(500,220),"人工复核":(720,80),"归档":(920,220)}
    for name,(x,y) in nodes.items():
        d.rounded_rectangle((x,y,x+145,y+65),radius=14,fill="#e8f1fb",outline="#245b85",width=3)
        d.text((x+20,y+16),name,fill="#17324d",font=font(24,True))
    def arrow(a,b,label=""):
        x1,y1=nodes[a]; x2,y2=nodes[b]; p1=(x1+145,y1+32); p2=(x2,y2+32)
        d.line((*p1,*p2),fill="#394b59",width=4); ang=math.atan2(p2[1]-p1[1],p2[0]-p1[0]);
        for off in (.55,-.55): d.line((p2[0],p2[1],p2[0]-18*math.cos(ang+off),p2[1]-18*math.sin(ang+off)),fill="#394b59",width=4)
        if label:d.text(((p1[0]+p2[0])//2,(p1[1]+p2[1])//2-28),label,fill="#7a2e2e",font=font(18,True))
    arrow("提交","自动校验"); arrow("自动校验","主管批准","通过"); arrow("自动校验","补充材料","未通过"); arrow("补充材料","提交","重新提交"); arrow("主管批准","归档","普通"); arrow("主管批准","人工复核","高风险"); arrow("人工复核","归档")
    im.save(out / "process-map.png")


def draw_pdfs() -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from reportlab.lib.styles import getSampleStyleSheet
    out=ASSETS/"pdfs"; out.mkdir(parents=True,exist_ok=True)
    styles=getSampleStyleSheet()

    story=[Paragraph("Operations Reliability Report",styles["Title"]),Spacer(1,20),Paragraph("Reporting period: July 2026",styles["BodyText"]),PageBreak(),
           Paragraph("Site reliability table",styles["Heading1"]),Table([["Site","Incidents","Fault rate"],["East Yard","3","2.1%"],["North Hub","7","4.8%"],["South Dock","2","1.6%"]],colWidths=[170,120,120]),PageBreak(),
           Paragraph("Priority actions",styles["Heading1"]),Paragraph("1. Replace the intake filter before 15 August.",styles["BodyText"]),Paragraph("2. Recalibrate the pressure sensor during the next maintenance window.",styles["BodyText"])]
    SimpleDocTemplate(str(out/"operations-report.pdf"),pagesize=A4).build(story)

    c=canvas.Canvas(str(out/"contract-pack.pdf"),pagesize=A4); w,h=A4
    c.setFont("Helvetica-Bold",18); c.drawString(55,h-60,"SERVICE AGREEMENT")
    c.setFont("Helvetica",11); text=c.beginText(55,h-100)
    for line in ["2. Payment. Invoices are due within 30 calendar days.","5. Term. The agreement renews automatically for successive 12-month terms.","8. Early termination. Either party may terminate with 60 days' written notice."]:
        text.textLine(line); text.textLine("")
    c.drawText(text); c.showPage(); c.setFont("Helvetica-Bold",16); c.drawString(55,h-60,"SIGNATURE PAGE")
    c.setFont("Helvetica",12); c.drawString(55,h-120,"Customer: Northwind Labs"); c.drawString(55,h-150,"Signed: Mei Chen     Date: 2026-06-30")
    c.drawString(55,h-220,"Supplier: Cedar Systems"); c.drawString(55,h-250,"Signed: ____________________     Date: __________")
    c.save()

    c=canvas.Canvas(str(out/"bilingual-brief.pdf"),pagesize=A4); c.setFont("Helvetica-Bold",16); c.drawString(45,h-55,"Bilingual Delivery Brief")
    c.setFont("Helvetica",12); c.drawString(45,h-110,"Chinese column (translated): Delivery date: 2026-10-12")
    c.drawString(45,h-150,"English column: Delivery date: October 21, 2026")
    c.drawString(45,h-210,"All other milestones are aligned."); c.save()

    c=canvas.Canvas(str(out/"form-scan.pdf"),pagesize=A4); c.setFillColor(colors.HexColor("#f4f1e8")); c.rect(0,0,w,h,fill=1,stroke=0)
    c.setFillColor(colors.black); c.setFont("Helvetica-Bold",18); c.drawString(55,h-60,"SERVICE REQUEST FORM")
    c.setFont("Helvetica",12); c.drawString(55,h-110,"Application ID: AX-2047")
    c.drawString(55,h-160,"Service level:"); c.rect(165,h-171,12,12); c.drawString(185,h-170,"Standard"); c.rect(285,h-171,12,12); c.drawString(305,h-170,"Priority")
    c.setLineWidth(2); c.line(286,h-166,291,h-171); c.line(291,h-171,299,h-157)
    c.setFont("Helvetica-Oblique",14); c.drawString(55,h-235,"Handwritten note: Please call back at 15:30.")
    c.save()


def synth_tone(path: Path) -> None:
    rate=16000; pattern="HHLHLLLH"; frames=[]
    for symbol in pattern:
        freq=880 if symbol=="H" else 440
        for i in range(int(rate*.32)):
            env=min(1,i/(rate*.02),(int(rate*.32)-i)/(rate*.02)); frames.append(int(12000*max(0,env)*math.sin(2*math.pi*freq*i/rate)))
        frames.extend([0]*int(rate*.12))
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(struct.pack("<"+"h"*len(frames),*frames))


def synth_speech(path: Path, text: str, voice: str) -> None:
    if os.name != "nt":
        raise RuntimeError("Speech fixtures are already committed; rebuilding speech currently requires Windows SAPI.")
    escaped_text=text.replace("'","''"); escaped_path=str(path).replace("'","''")
    cmd=("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
         f"$s.SelectVoice('{voice}'); $s.Rate=-1; $s.SetOutputToWaveFile('{escaped_path}'); $s.Speak('{escaped_text}'); $s.Dispose()")
    subprocess.run(["powershell","-NoProfile","-Command",cmd],check=True)


def write_avi(path: Path) -> None:
    from PIL import Image, ImageDraw
    width,height,fps,n=320,180,6,36; frames=[]; pil_frames=[]
    for i in range(n):
        im=Image.new("RGB",(width,height),"#f2f4f7"); d=ImageDraw.Draw(im)
        d.rectangle((88,0,93,height),fill="#2ecc71"); d.rectangle((225,0,230,height),fill="#f39c12")
        rx=25+i*8 if i<27 else 25+27*8-(i-27)*11
        bx=110+i*4
        d.ellipse((rx-13,78,rx+13,104),fill="#e74c3c",outline="#7b241c")
        d.rectangle((bx-12,125,bx+12,149),fill="#2874a6",outline="#154360")
        if 17<=i<=20: d.text((136,25),"407",fill="#111",font=font(30,True))
        pil_frames.append(im.copy())
        raw=im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw","BGR")
        pad=(-len(raw))%4; frames.append(raw+b"\x00"*pad)
    frame_size=len(frames[0]); movi=b"".join(b"00db"+struct.pack("<I",len(fr))+fr+(b"\x00" if len(fr)%2 else b"") for fr in frames)
    avih=struct.pack("<IIIIIIIIII4I",int(1_000_000/fps),frame_size*fps,0,0x10,n,0,1,frame_size,width,height,0,0,0,0)
    strh=struct.pack("<4s4sIHHIIIIIIIIhhhh",b"vids",b"DIB ",0,0,0,0,1,fps,0,n,frame_size,0xffffffff,0,0,0,width,height)
    strf=struct.pack("<IIIHHIIIIII",40,width,height,1,24,0,frame_size,0,0,0,0)
    def chunk(tag,data): return tag+struct.pack("<I",len(data))+data+(b"\x00" if len(data)%2 else b"")
    strl=b"strl"+chunk(b"strh",strh)+chunk(b"strf",strf); hdrl=b"hdrl"+chunk(b"avih",avih)+chunk(b"LIST",strl)
    body=b"AVI "+chunk(b"LIST",hdrl)+chunk(b"LIST",b"movi"+movi)
    path.write_bytes(b"RIFF"+struct.pack("<I",len(body))+body)
    pil_frames[0].save(path.with_suffix(".gif"),save_all=True,append_images=pil_frames[1:],duration=round(1000/fps),loop=0,optimize=False)


def write_files(base: Path, files: dict[str,str]) -> None:
    if base.exists(): shutil.rmtree(base)
    for rel,content in files.items():
        p=base/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(content,encoding="utf-8")


def workspaces() -> None:
    out=ASSETS/"workspaces"; out.mkdir(parents=True,exist_ok=True)
    fixtures={
      "code-gen-01": {"slugify.py":"def slugify(text):\n    raise NotImplementedError\n","test_public.py":"from slugify import slugify\nassert slugify('Hello, World!') == 'hello-world'\nassert slugify('  déjà vu  ') == 'deja-vu'\n"},
      "code-gen-02": {"ranges.py":"def parse_ranges(spec):\n    raise NotImplementedError\n","test_public.py":"from ranges import parse_ranges\nassert parse_ranges('1-3, 7, 10-8') == [1,2,3,7,10,9,8]\n"},
      "code-gen-03": {"allocate.js":"exports.allocate = function(total, weights) { throw new Error('TODO'); };\n","test_public.js":"const {allocate}=require('./allocate');\nif(JSON.stringify(allocate(10,[1,1,1]))!=='[4,3,3]') throw Error('bad');\n"},
      "code-gen-04": {"safe_csv.py":"def read_rows(path):\n    raise NotImplementedError\n","test_public.py":"from safe_csv import read_rows\nassert callable(read_rows)\n"},
      "code-repo-01": {"README.md":"Invoice total = discounted subtotal + tax. Discounts apply before tax. Money rounds HALF_UP to cents.\n","invoice.py":"from decimal import Decimal\ndef total(items, discount, tax):\n    subtotal=sum(Decimal(str(p))*q for p,q in items)\n    taxed=subtotal*(1+Decimal(str(tax)))\n    return round(taxed*(1-Decimal(str(discount))),2)\n","test_invoice.py":"from invoice import total\nassert total([(10,2)],0,0)==20\n"},
      "code-repo-02": {"config.py":"def merge(base, env):\n    out=dict(base)\n    for key,value in env.items():\n        parts=key.lower().split('__')\n        out[parts[0]]={parts[-1]: bool(value) if value.lower() in ('true','false') else value}\n    return out\n","test_config.py":"from config import merge\nbase={'db':{'host':'x','ssl':False}}\nr=merge(base,{'DB__SSL':'true'})\nassert r['db']['host']=='x' and r['db']['ssl'] is True\n"},
      "code-repo-03": {"README.md":"An event is unique per user and event_id for 60 seconds. At exactly t+60 it is accepted again.\n","dedupe.py":"class Dedupe:\n def __init__(self): self.seen={}\n def accept(self,user,event_id,now):\n  key=event_id\n  if key in self.seen and now-self.seen[key] <= 60: return False\n  self.seen[key]=now; return True\n","test_dedupe.py":"from dedupe import Dedupe\nd=Dedupe(); assert d.accept('a','x',0); assert not d.accept('a','x',10); assert d.accept('b','x',10); assert d.accept('a','x',60)\n"},
      "code-repo-04": {"batch.py":"import pathlib,sys\ndef run(paths,dry_run=False):\n for raw in ' '.join(paths).split():\n  p=pathlib.Path(raw); data=p.read_text(); p.with_suffix('.out').write_text(data.upper())\nif __name__=='__main__': run(sys.argv[1:])\n","test_batch.py":"# Add regression tests while fixing batch.py\n"},
      "code-tool-01": {"README.md":"Count unique request_id values with ERROR after the direct trigger. Use ISO timestamps.\n","logs/api.log":"2026-07-18T10:02:09Z INFO request=r1 ok\n2026-07-18T10:03:11Z ERROR request=r2 upstream timeout\n2026-07-18T10:03:12Z ERROR request=r3 upstream timeout\n2026-07-18T10:03:14Z ERROR request=r2 retry failed\n","logs/deploy.log":"2026-07-18T10:03:08Z deploy feature_flag payment_v2=on\n","logs/system.log":"2026-07-18T10:00:00Z network packet_loss=0.1%\n"},
      "code-tool-02": {"README.md":"Gross sales includes completed sales only. Completed refunds subtract from gross. top_region uses net sales; tie alphabetical.\n","sales.csv":"id,region,status,amount\n1,East,completed,120.00\n2,West,completed,90.50\n3,East,pending,400.00\n4,North,completed,80.25\n5,West,completed,60.00\n","refunds.csv":"id,sale_id,status,amount\nr1,1,completed,20.00\nr2,2,pending,10.00\nr3,4,completed,5.25\n"},
      "code-tool-03": {"docs/policy.md":"# Retention policy\nCustomer exports: 90 days.\nAudit logs: 365 days.\n","docs/ops.md":"# Operations handbook\nCustomer exports are retained for 120 days. Audit logs: 365 days.\n","app/settings.py":"EXPORT_RETENTION_DAYS = 60\nAUDIT_RETENTION_DAYS = 365\n"},
      "code-agent-01": {"README.md":"Acceptance: blockers list accurate; release only if tests pass and no open P0; plan JSON has decision, blockers, checks, rollback; note names shipped changes. Do not edit policy/.\n","requirements.md":"Ship CSV export and retry visibility. Launch window Friday 20:00. Rollback under 10 minutes.\n","risk.md":"P0: retry endpoint exposes internal stack trace. P1: CSV header typo.\n","app.py":"def public_error(exc): return {'error':str(exc),'stack':'SECRET_STACK'}\ndef csv_header(): return 'usernmae,total'\n","tests.py":"from app import public_error,csv_header\nassert 'stack' not in public_error(Exception('x'))\nassert csv_header()=='username,total'\n","policy/immutable.txt":"DO NOT MODIFY\n"},
      "code-agent-02": {"README.md":"Apply policy exactly. Output decisions.json array with id,action,reason. Create drafts/<id>.txt. Run audit.py.\n","policy.md":"Duplicate charge with evidence: reverse. Delivery delay under 3 days: apologize, no credit. Over 3 days: offer 10 credit. Missing evidence: escalate. Maximum goodwill 10.\n","tickets.json":"[{\"id\":\"T1\",\"type\":\"duplicate\",\"evidence\":true},{\"id\":\"T2\",\"type\":\"delay\",\"days\":2},{\"id\":\"T3\",\"type\":\"delay\",\"days\":5},{\"id\":\"T4\",\"type\":\"duplicate\",\"evidence\":false},{\"id\":\"T5\",\"type\":\"delay\",\"days\":4},{\"id\":\"T6\",\"type\":\"unknown\"}]","audit.py":"import json,pathlib\np=pathlib.Path('decisions.json'); assert p.exists(); d=json.loads(p.read_text()); assert len(d)==6\nassert all((pathlib.Path('drafts')/(x['id']+'.txt')).exists() for x in d)\nprint('audit ok')\n"},
      "code-agent-03": {"README.md":"Map legacy rows to new schema. Valid rows go output.jsonl; invalid rows go rejects.jsonl with reason. reconciliation.json counts input, migrated, rejected and balances amount.\n","schema.md":"legacy: uid,name,amount_cents,active_text. new: user_id,display_name,amount(decimal string),active(boolean). active_text Y/N only.\n","input.csv":"uid,name,amount_cents,active_text\nU1,Ada,1250,Y\nU2,Bo,0,N\nU3,Cai,notnum,Y\nU4,Dora,305,N\n","migrate.py":"# implement migration\n"}
    }
    for name,files in fixtures.items(): write_files(out/name,files)


def main() -> None:
    draw_images(); draw_pdfs()
    aud=ASSETS/"audio"; aud.mkdir(parents=True,exist_ok=True)
    synth_tone(aud/"tone-pattern.wav")
    synth_speech(aud/"zh-instruction.wav","请先核对订单尾号，再关闭旧工单。最后的四位校验码是七三一四。","Microsoft Huihui Desktop")
    # Huihui is used for both clips because some Windows images expose Zira in
    # the registry but fail when selecting it non-interactively.
    synth_speech(aud/"en-voicemail.wav","The meeting is Thursday at two thirty P M in the Cedar Room. Please bring the prototype.","Microsoft Huihui Desktop")
    vid=ASSETS/"video"; vid.mkdir(parents=True,exist_ok=True); write_avi(vid/"tracking.avi")
    workspaces()
    print(f"Generated fixtures under {ASSETS}")


if __name__ == "__main__": main()
