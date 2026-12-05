from pathlib import Path
import shutil, json, csv, hashlib, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

root=Path(__file__).resolve().parents[1]
refs=root/'hardware/references'
for folder in ['oled','buzzer','project_history']:
    (refs/folder).mkdir(parents=True,exist_ok=True)
sources=[
 ('buzzer/12085_16ohm_order.jpg',r'C:/Users/YE/Documents/Tencent Files/1956240261/nt_qq/nt_data/Pic/2026-11/Ori/84ce81b7b3f47fd06e685b58618e81f7.jpg','2026-12-01 P1: buzzer order'),
 ('oled/oled_dimension_reference.jpg',r'C:/Users/YE/Documents/Tencent Files/1956240261/nt_qq/nt_data/Pic/2026-11/Ori/06dc50624c2e12a30c04875ae93ccebb.jpg','2026-12-01 P2: seller dimension image'),
 ('oled/oled_actual_front.jpg',r'C:/Users/YE/Documents/Tencent Files/1956240261/nt_qq/nt_data/Pic/2026-11/Ori/4a95e5be00ea192d080d93f02fd6f89c.jpg','Earlier user photo: actual OLED front and pin labels'),
 ('project_history/hardware_before_fliptick_rename.png',r'C:/Users/YE/AppData/Local/Temp/codex-clipboard-42aba68f-a0b1-4b56-9aa3-fdfd7c492eca.png','2026-12-01 P3: hardware folder before organization'),
]
manifest=[]
for rel,src,description in sources:
    dest=refs/rel
    shutil.copyfile(src,dest)
    manifest.append(dict(file=rel,source_path=src,description=description,sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
(refs/'sources.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
# Keep the reproducible coordinate-analysis script beside its inputs.
script=refs/'oled/derive_coordinates.py'
script.write_text('''from pathlib import Path
import json, csv, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

base=Path(__file__).resolve().parent
im=cv2.imread(str(base/'oled_dimension_reference.jpg'))
seeds=[('GND',352,802,18),('VCC',401,802,18),('SCL',450,802,18),('SDA',499,802,18),('H1',203,810,29),('H2',648,810,29),('H3',203,1264,29),('H4',648,1264,29)]
centers={}
for name,x,y,r in seeds:
    roi=im[y-r:y+r+1,x-r:x+r+1]
    gray=cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY)
    _,mask=cv2.threshold(gray,235,255,cv2.THRESH_BINARY)
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    contour=max(contours,key=cv2.contourArea)
    m=cv2.moments(contour)
    centers[name]=np.array([x-r+m['m10']/m['m00'],y-r+m['m01']/m['m00']])
header=np.array([centers[n] for n in ['GND','VCC','SCL','SDA']])
t=np.arange(4)*2.54
coef=np.linalg.lstsq(np.column_stack([t,np.ones(4)]),header,rcond=None)[0]
scale=float(np.linalg.norm(coef[0]));ex=coef[0]/scale;ey=np.array([ex[1],-ex[0]])
origin=centers['GND']
def convert(p):
    d=np.asarray(p)-origin
    return [float(d@ex/scale),float(d@ey/scale)]
rows=[]
for i,(name,px) in enumerate(centers.items()):
    measured=convert(px)
    xy=[i*2.54,0.] if i<4 else measured
    rows.append(dict(id=name,x_mm=round(xy[0],3),y_mm=round(xy[1],3),pixel_x=round(float(px[0]),3),pixel_y=round(float(px[1]),3),image_x_mm=round(measured[0],3),image_y_mm=round(measured[1],3),basis='2.54 mm header pitch; snapped' if i<4 else 'photo estimate; verify physically'))
board=[convert(p) for p in [(167,774),(686,774),(686,1300),(167,1300)]]
result=dict(unit='mm',view='Front, header on top; +X right, +Y up',origin='GND pin center',pixel_coordinate_origin='uncropped source image top-left',pixels_per_mm=scale,rotation_deg=math.degrees(math.atan2(ex[1],ex[0])),seller_outline_mm=[27.6,27.3],image_outline_mm=[519/scale,526/scale],planning_allowance_mm=0.3,allowance_note='Engineering planning allowance only; not a measured confidence interval or guaranteed tolerance.',method='White-hole contour centroids at grayscale threshold 235; isotropic scale and rotation fitted to four 2.54-mm-spaced pins; no perspective correction from collinear points.',coordinates=rows)
(base/'oled_coordinates.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
with (base/'oled_coordinates.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

# Editable engineering drawing, independent of the original image.
elements=[]
def add(s):elements.append(s)
def xy(x,y):return (350+x*20,180-y*20)
def line(a,b,color='#bdc7d0',width=1,dash=''):
    add(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>')
def text(x,y,s,size=14,color='#233347'):
    add(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}">{s}</text>')
add('<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="820" viewBox="0 0 1180 820"><rect width="1180" height="820" fill="white"/><g font-family="Arial, sans-serif">')
text(35,40,'FlipTick | OLED module coordinate reference',25)
text(35,70,'FRONT VIEW / HEADER AT TOP / millimetres / PHOTO ESTIMATE',15,'#a94b16')
for x in range(-10,19):line(xy(x,3),xy(x,-27),'#edf0f3')
for y in range(-27,4):line(xy(-10,y),xy(18,y),'#edf0f3')
bp=[xy(*p) for p in board]
add('<polygon points="'+' '.join(f'{x},{y}' for x,y in bp)+'" fill="#eef5fa" fill-opacity="0.65" stroke="#75899c" stroke-dasharray="7 5"/>')
line(xy(-11,0),xy(19,0),'#2991ba',1.5);line(xy(0,-27),xy(0,4),'#2991ba',1.5)
text(*xy(18.3,0.5),'+X');text(*xy(0.4,3.5),'+Y');text(*xy(0.4,-1.5),'O = GND (0, 0)',13)
for r in rows:
    x,y=xy(r['x_mm'],r['y_mm']);hole=r['id'].startswith('H');radius=20 if hole else 8
    add(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="white" stroke="{('#b66524' if hole else '#157b99')}" stroke-width="2"/>')
    line((x-25,y),(x+25,y),'#b66524' if hole else '#157b99');line((x,y-25),(x,y+25),'#b66524' if hole else '#157b99')
    if hole:text(x-25,y+(42 if r['y_mm']>-2 else -32),r['id'],15)
    else:text(x-13,y-30,r['id'],12)
text(770,145,'Point       X (mm)      Y (mm)',17)
for i,r in enumerate(rows):
    precision=2 if i<4 else 1
    text(770,180+i*34,r['id'],16);text(865,180+i*34,f"{r['x_mm']:.{precision}f}",16);text(1000,180+i*34,f"{r['y_mm']:.{precision}f}",16)
text(770,490,'H1/H2: top left / top right',14)
text(770,515,'H3/H4: bottom left / bottom right',14)
text(770,555,'Header pitch: 2.54 mm (confirmed)',14)
text(770,580,f'Image scale: {scale:.3f} px/mm',14)
text(770,605,'Mounting hardware: M2 (confirmed)',14)
text(770,630,'Drawn hole circles are schematic.',14)
text(770,655,'Drill diameters are NOT specified.',14)
line((50,755),(250,755),'#233347',3);line((50,750),(50,760),'#233347',2);line((250,750),(250,760),'#233347',2);text(100,780,'10 mm scale bar',13)
text(330,750,'Hole estimates: allow at least +/-0.3 mm while planning; verify before drilling.',13,'#a94b16')
text(330,777,'Seller outline: 27.6 x 27.3 mm; image-derived outline differs slightly.',13)
add('</g></svg>');(base/'oled_coordinate_drawing.svg').write_text(''.join(elements),encoding='utf8')

# Photo measurement overlay; original file remains byte-for-byte preserved.
photo=Image.open(base/'oled_dimension_reference.jpg').convert('RGB').crop((120,730,730,1340)).resize((976,976))
draw=ImageDraw.Draw(photo);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',20)
def photo_xy(p):return ((p[0]-120)*1.6,(p[1]-730)*1.6)
for name,p in centers.items():
    x,y=photo_xy(p);col='#ff9933' if name.startswith('H') else '#ff3864'
    draw.line((x-15,y,x+15,y),fill=col,width=2);draw.line((x,y-15,x,y+15),fill=col,width=2)
    draw.text((x-15,y+24 if name.startswith('H') else y-40),name,font=font,fill=col,stroke_width=1,stroke_fill='black')
o=photo_xy(origin);draw.line((o[0],o[1],o[0]+210*ex[0],o[1]+210*ex[1]),fill='#00ffff',width=2);draw.text((o[0]+185,o[1]-30),'+X',font=font,fill='#00ffff')
draw.text((12,940),'PHOTO ESTIMATE - NOT A DRILL TEMPLATE',font=font,fill='white',stroke_width=2,stroke_fill='black')
photo.save(base/'oled_photo_measurement_overlay.png')
print(json.dumps(result,ensure_ascii=False,indent=2))
''',encoding='utf8')
print('Archived',len(manifest),'original images; wrote',script)
