from pathlib import Path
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
scale=float(np.linalg.norm(coef[0]))
header_angle=math.degrees(math.atan2(coef[0,1],coef[0,0]))
holes=np.array([centers[n] for n in ['H1','H2','H3','H4']])
signs=np.array([[-1,-1],[1,-1],[-1,1],[1,1]])
def fit_rectangle(points):
    center=points.mean(axis=0)
    u,v=signs.T@(points-center)/4
    # Least-squares rectangle: fit angle, width, height, and center together.
    theta=0.5*math.atan2(2*(u[0]*u[1]-v[0]*v[1]),u[0]**2-u[1]**2+v[1]**2-v[0]**2)
    right=np.array([math.cos(theta),math.sin(theta)])
    down=np.array([-right[1],right[0]])
    fitted=center+np.outer(signs[:,0],(u@right)*right)+np.outer(signs[:,1],(v@down)*down)
    return fitted,right,-down
fitted,ex,ey=fit_rectangle(holes)
residuals=np.linalg.norm(holes-fitted,axis=1)/scale
fitted_centers=dict(zip(['H1','H2','H3','H4'],fitted))
origin=centers['GND']
def convert(p):
    d=np.asarray(p)-origin
    return [float(d@ex/scale),float(d@ey/scale)]
rows=[]
for i,(name,px) in enumerate(centers.items()):
    measured=convert(px)
    xy=[i*2.54,0.] if i<4 else convert(fitted_centers[name])
    rows.append(dict(id=name,x_mm=round(xy[0],3),y_mm=round(xy[1],3),pixel_x=round(float(px[0]),3),pixel_y=round(float(px[1]),3),image_x_mm=round(measured[0],3),image_y_mm=round(measured[1],3),correction_mm=round(float(np.linalg.norm(np.asarray(xy)-measured)),4),basis='2.54 mm header pitch; horizontal design assumption' if i<4 else 'least-squares rectangle; photo estimate; verify physically'))
corners=np.array([convert(p) for p in [(167,774),(686,774),(686,1300),(167,1300)]])
# Axis-aligned approximate outline; do not imply the photo border is a drill template.
left,right=corners[:,0].min(),corners[:,0].max();bottom,top=corners[:,1].min(),corners[:,1].max()
board=[(left,top),(right,top),(right,bottom),(left,bottom)]
result=dict(unit='mm',view='Front, header on top; +X right along fitted hole rows, +Y up',origin='GND pin center',pixel_coordinate_origin='uncropped source image top-left',pixels_per_mm=scale,rotation_deg=math.degrees(math.atan2(ex[1],ex[0])),header_image_angle_deg=header_angle,rectangle_fit_residual_mm=residuals.tolist(),rectangle_fit_rms_mm=float(np.sqrt(np.mean(residuals**2))),rectangle_fit_max_mm=float(residuals.max()),seller_outline_mm=[27.6,27.3],image_outline_mm=[519/scale,526/scale],planning_allowance_mm=0.3,allowance_note='Engineering planning allowance only; not a measured confidence interval or guaranteed tolerance.',method='White-hole contour centroids at grayscale threshold 235; scale fitted to four 2.54-mm-spaced pins; rotation and rectangular constraints fitted to four mounting holes. Header row projected horizontal as a nominal design assumption. No perspective rectification or accuracy guarantee.',coordinates=rows)
# Sensitivity to replacing the header-derived scale by the seller's outline.
# Scale image X/Y by seller dimensions, then fit mounting-hole rows.
sx,sy=27.6/519,27.3/526
seller_fitted,seller_ex,seller_ey=fit_rectangle(holes*np.array([sx,sy]))
comparison=[]
for i,name in enumerate(['H1','H2','H3','H4']):
    original=np.array(convert(fitted_centers[name]))
    delta_px=seller_fitted[i]-origin*np.array([sx,sy])
    alternative=np.array([delta_px@seller_ex,delta_px@seller_ey])
    delta=alternative-original
    comparison.append(dict(id=name,header_x_mm=round(original[0],3),header_y_mm=round(original[1],3),outline_x_mm=round(alternative[0],3),outline_y_mm=round(alternative[1],3),delta_x_mm=round(delta[0],3),delta_y_mm=round(delta[1],3),distance_mm=round(float(np.linalg.norm(delta)),3)))
# Current design basis: seller outline (user priority, approximately confirmed by ruler).
# Preserve nominal 2.54 mm connector geometry separately from photo estimates.
header_scaled=header*np.array([sx,sy])
pitch_vector=np.linalg.lstsq(np.column_stack([np.arange(4),np.ones(4)]),header_scaled,rcond=None)[0][0]
photo_pitch=float(np.linalg.norm(pitch_vector))
adjacent=np.linalg.norm(np.diff(header_scaled,axis=0),axis=1)
span=float(np.linalg.norm(header_scaled[-1]-header_scaled[0]))
result['header_calibration_pixels_per_mm']=result.pop('pixels_per_mm')
result['primary_calibration']='seller outline 27.6 x 27.3 mm'
result['mm_per_image_pixel_xy']=[sx,sy]
result['photo_header_pitch_mm']=photo_pitch
result['photo_adjacent_header_pitches_mm']=adjacent.tolist()
result['photo_header_end_span_mm']=span
result['nominal_header_pitch_mm']=2.54
result['photo_pitch_difference_mm']=photo_pitch-2.54
result['photo_pitch_difference_percent']=(photo_pitch/2.54-1)*100
result['photo_end_span_difference_mm']=span-7.62
result['header_scale_inferred_outline_mm']=result.pop('image_outline_mm')
ex,ey=seller_ex,seller_ey
residuals=np.linalg.norm(holes*np.array([sx,sy])-seller_fitted,axis=1)
result.update(rotation_deg=math.degrees(math.atan2(ex[1],ex[0])),rectangle_fit_residual_mm=residuals.tolist(),rectangle_fit_rms_mm=float(np.sqrt(np.mean(residuals**2))),rectangle_fit_max_mm=float(residuals.max()))
for i,(name,px) in enumerate(centers.items()):
    d=(px-origin)*np.array([sx,sy])
    measured=np.array([d@ex,d@ey])
    if i<4:
        nominal=np.array([i*2.54,0.])
    else:
        d=seller_fitted[i-4]-origin*np.array([sx,sy])
        nominal=np.array([d@ex,d@ey])
    rows[i].update(x_mm=round(float(nominal[0]),3),y_mm=round(float(nominal[1]),3),image_x_mm=round(float(measured[0]),3),image_y_mm=round(float(measured[1]),3),correction_mm=round(float(np.linalg.norm(nominal-measured)),4),basis='nominal 2.54 mm header; photo estimate stored separately' if i<4 else 'seller outline scale + rectangle fit; photo estimate')
# Nominal outer rectangle, anchored at the image-derived left/top edge.
d=(np.array([167,774])-origin)*np.array([sx,sy])
left,top=float(d@ex),float(d@ey)
right,bottom=left+27.6,top-27.3
board=[(left,top),(right,top),(right,bottom),(left,bottom)]
result['method']='White-hole contour centroids; independent image X/Y scales from seller outline 27.6 x 27.3 mm and selected 519 x 526 px board edges; rotation and rectangle fit from four mounting holes. Nominal connector pitch stays 2.54 mm; photo-derived pitches stored separately. No perspective rectification or accuracy guarantee.'
result['scale_comparison']=comparison
with (base/'oled_scale_comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.DictWriter(f,fieldnames=list(comparison[0]));writer.writeheader();writer.writerows(comparison)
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
text(35,70,'FRONT VIEW / ROTATION CORRECTED + RECTANGLE FIT / millimetres / PHOTO ESTIMATE',15,'#a94b16')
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
text(770,145,'Point',17);text(865,145,'X (mm)',17);text(1000,145,'Y (mm)',17)
for i,r in enumerate(rows):
    precision=2
    text(770,180+i*34,r['id'],16);text(865,180+i*34,f"{r['x_mm']:.{precision}f}",16);text(1000,180+i*34,f"{r['y_mm']:.{precision}f}",16)
text(770,490,'H1/H2: top left / top right',14)
text(770,515,'H3/H4: bottom left / bottom right',14)
text(770,555,'Header pitch: 2.54 mm (confirmed)',14)
text(770,580,f'Photo pitch estimate: {photo_pitch:.3f} mm',14)
text(770,605,'Mounting hardware: M2 (confirmed)',14)
text(770,630,'Drawn hole circles are schematic.',14)
text(770,655,'Drill diameters are NOT specified.',14)
text(770,680,'Dashed outline = bounding box only.',14)
text(770,705,f'Fit residual: {residuals.max():.3f} mm max (not accuracy)',13)
line((50,755),(250,755),'#233347',3);line((50,750),(50,760),'#233347',2);line((250,750),(250,760),'#233347',2);text(100,780,'10 mm scale bar',13)
text(330,750,'Hole estimates: allow at least +/-0.3 mm while planning; verify before drilling.',13,'#a94b16')
text(330,777,'Primary scale: seller outline 27.6 x 27.3 mm; header CAD pitch: 2.54 mm.',13)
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
draw.line((o[0],o[1],o[0]+70*ey[0],o[1]+70*ey[1]),fill='#00ffff',width=2);draw.text((o[0]+10,o[1]-80),'+Y',font=font,fill='#00ffff')
draw.text((12,940),'PHOTO ESTIMATE - NOT A DRILL TEMPLATE',font=font,fill='white',stroke_width=2,stroke_fill='black')
photo.save(base/'oled_photo_measurement_overlay.png')
print(json.dumps(result,ensure_ascii=False,indent=2))
