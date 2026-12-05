import json, re, zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[2]
tmp = root/'tmp/gpio10_mos_20261202'
out = root/'hardware/fliptick'
def records(path):
    result=[]
    for line in path.read_text(encoding='utf-8').splitlines():
        if '||' not in line: continue
        head,body=line.split('||',1)
        result.append((json.loads(head),json.loads(body.rstrip('|'))))
    return result
def drill(text):
    tools={}; current=None; result=[]
    for line in text.splitlines():
        m=re.fullmatch(r'T(\d+)C([\d.]+)',line)
        if m: tools[m[1]]=float(m[2])
        m=re.fullmatch(r'T(\d+)',line)
        if m: current=m[1]
        m=re.fullmatch(r'X(-?[\d.]+)Y(-?[\d.]+)',line)
        if m: result.append({'x':float(m[1]),'y':-float(m[2]),'diameter':tools[current]})
    return result
expected_mh={(6,6),(59,6),(6,59),(59,59)}
expected_oled={(20.67,20.7205),(44.33,20.7205),(20.67,44.2795),(44.33,44.2795)}
expected_j6={(28.7055,20.2115),(31.2455,20.2115),(33.7855,20.2115),(36.3255,20.2115)}
expected_link={(28.7055,59),(31.2455,59),(33.7855,59),(36.3255,59)}
result={}
for board in ['lower','upper']:
    z=zipfile.ZipFile(tmp/f'{board}_verify_gerber.zip')
    outline=z.read('Gerber_BoardOutlineLayer.GKO').decode()
    xy=[(int(x)/1e5,-int(y)/1e5) for x,y in re.findall(r'G0[12]X(-?\d+)Y(-?\d+)',outline)]
    assert min(x for x,y in xy)==0 and max(x for x,y in xy)==65, (board,xy)
    assert min(y for x,y in xy)==0 and max(y for x,y in xy)==65, (board,xy)
    assert outline.count('G02')==4
    radii=[(int(i)/1e5,int(j)/1e5) for i,j in re.findall(r'I(-?\d+)J(-?\d+)',outline)]
    assert len(radii)==4 and all(abs(i)+abs(j)==4 for i,j in radii)
    pth=drill(z.read('Drill_PTH_Through.DRL').decode())
    npth=drill(z.read('Drill_NPTH_Through.DRL').decode()) if 'Drill_NPTH_Through.DRL' in z.namelist() else []
    assert {(p['x'],p['y']) for p in pth if p['diameter']==3.2}==expected_mh
    if board=='upper':
        assert {(p['x'],p['y']) for p in pth if abs(p['diameter']-1.1)<0.0001}==expected_j6|expected_link
        assert {(p['x'],p['y']) for p in npth if p['diameter']==2.2}==expected_oled
        assert len(pth)==12 and len(npth)==4
    else:
        assert len(pth)==8 and not npth
        assert {(p['x'],p['y']) for p in pth if abs(p['diameter']-1.1)<0.0001}==expected_link
    rec=records(out/f'FlipTick_{board.title()}_source.txt')
    mhs=[body for head,body in rec if head['type']=='PAD' and body.get('num','').startswith('MH')]
    assert len(mhs)==4 and all(p['netName']=='GND' and p['plated'] for p in mhs)
    assert all(abs(p['defaultPad']['width']*0.0254-7)<0.00001 for p in mhs)
    parts=[body for head,body in rec if head['type']=='COMPONENT']
    assert len(parts)==(2 if board=='upper' else 1)
    refs={body['parentId']:body['value'] for head,body in rec if head['type']=='ATTR' and body.get('key')=='Designator'}
    assert set(refs.values())==({'J6','J9'} if board=='upper' else {'J5'})
    headers={}
    for parent,ref in refs.items():
        nets={json.loads(head['id'])[2]:body['padNet'] for head,body in rec if head['type']=='PAD_NET' and json.loads(head['id'])[1]==parent}
        assert nets=={'1':'GND','2':'3V3','3':'I2C_SCL','4':'I2C_SDA'},(ref,nets)
        headers[ref]={'center_mm':[32.5155,20.2115 if ref=='J6' else 59],'pin_x_mm':[28.7055,31.2455,33.7855,36.3255],'pin_nets':nets}
    result[board]={'outline_mm':[65,65],'corner_radius_mm':4,'PTH':pth,'NPTH':npth,'standoff_net':'GND','headers':headers}
result['view']='Both boards: assembled top view, upper-left origin, X right, Y down. mm.'
result['verification']='Checked native Gerber outline/drills and native PCB pad net records; no routing or production approval.'
(out/'FlipTick_mechanical_coordinates.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

# Render engineering preview from the verified drill coordinates, not a screenshot.
im=Image.new('RGB',(1500,870),'#f3f5f7');d=ImageDraw.Draw(im)
font_path='C:/Windows/Fonts/msyh.ttc'
font=ImageFont.truetype(font_path,22);small=ImageFont.truetype(font_path,17);title=ImageFont.truetype(font_path,28)
d.text((45,20),'FlipTick 双板机械底图｜四根铜柱全部接 GND',font=title,fill='#162938')
d.text((45,65),'按导出钻孔坐标绘制的顶视预览；其余器件与走线由用户布置。',font=font,fill='#475968')
scale=8.6
for idx,board in enumerate(['lower','upper']):
    ox=65+idx*745;oy=170
    def pt(x,y): return (ox+x*scale,oy+y*scale)
    d.text((ox,120),'底板 FlipTick_Lower' if board=='lower' else '上板 FlipTick_Upper',font=font,fill='#162938')
    d.rounded_rectangle([pt(0,0),pt(65,65)],radius=4*scale,fill='#143f3b',outline='#122c2a',width=3)
    for p in result[board]['PTH']:
        x,y=pt(p['x'],p['y']);outer=(7 if p['diameter']==3.2 else 1.7)*scale/2;r=p['diameter']*scale/2
        if p['diameter']==1.1 and abs(p['x']-28.7055)<1e-5: d.rectangle((x-outer,y-outer,x+outer,y+outer),fill='#dccb82')
        else:d.ellipse((x-outer,y-outer,x+outer,y+outer),fill='#dccb82')
        d.ellipse((x-r,y-r,x+r,y+r),fill='#f3f5f7')
    for i,(x,y) in enumerate([(6,6),(59,6),(6,59),(59,59)],1):
        tx,ty=pt(x,y+5 if y<32.5 else y-7)
        d.text((tx,ty),f'MH{i} GND',anchor='mt',font=small,fill='white')
    for p in result[board]['NPTH']:
        x,y=pt(p['x'],p['y']);r=p['diameter']*scale/2
        d.ellipse((x-r,y-r,x+r,y+r),fill='#f3f5f7',outline='white',width=1)
    if board=='upper':
        d.rectangle([pt(20.67,20.7205),pt(44.33,44.2795)],outline='#7b9996',width=1)
        d.text(pt(32.5,29),'OLED 四孔中心',anchor='mt',font=small,fill='white')
        d.text(pt(32.5,32.8),'= 板中心',anchor='mt',font=small,fill='white')
        d.text(pt(32.5,15.8),'J6: GND / 3V3 / SCL / SDA',anchor='mt',font=small,fill='white')
        d.text(pt(32.5,47.5),'孔矩形 23.660 × 23.559 mm',anchor='mt',font=small,fill='white')
    else:d.text(pt(32.5,30),'元件区留空',anchor='mt',font=font,fill='#c2d3cf')
    d.text(pt(32.5155,54.5),('J9' if board=='upper' else 'J5')+': GND / 3V3 / SCL / SDA',anchor='mt',font=small,fill='white')
    d.text((ox,oy+65*scale+20),'65 × 65 mm · R4 · 铜柱孔距板边 6 mm',font=small,fill='#223846')
d.text((45,808),'铜柱孔 Ø3.2 / 铜环 Ø7；OLED 孔 Ø2.2；三个排针孔 Ø1.1、间距 2.54 mm。',font=font,fill='#223846')
im.save(out/'FlipTick_mechanical_preview.png')
print('PASS: both outlines, all plated/nonplated drill positions and sizes, GND nets, J6 pin order, restricted component counts.')
