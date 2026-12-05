import json,copy,uuid,math
from pathlib import Path
D=json.loads(Path('tmp/sc7_parsed.json').read_text(encoding='utf8'));P=next(v for v in D.values() if v[0][1]['docType']=='SCH_PAGE')
P[:]=[(h,d) for h,d in P if d and h['type']!='ELE_PLACEHOLDER']
def attrs(pid):return {d['key']:d for h,d in P if h['type']=='ATTR' and d.get('parentId')==pid}
T={attrs(h['id']).get('Designator',{}).get('value'):(h,d,attrs(h['id'])) for h,d in P if h['type']=='COMPONENT'}
remove={d['lineGroup'] for h,d in P if h['type']=='LINE' and d.get('startX',0)>1490 and d.get('startY',-2000)>-630}
P[:]=[(h,d) for h,d in P if h.get('id') not in remove and d.get('parentId') not in remove and d.get('lineGroup') not in remove]
ticket=max(h.get('ticket',0) for h,d in P)+100
base=copy.deepcopy(T['R22'][2]['Name'])
def add(t,d):
 global ticket
 ticket+=1;i=uuid.uuid4().hex[:16];P.append([dict(type=t,ticket=ticket,id=i),d]);return i
def attr(pid,key,val,x=None,y=None,show=False):
 d=copy.deepcopy(base);d.update(parentId=pid,key=key,value=val,x=x,y=y,valueVisible=show,keyVisible=False,fontSize=8,rotation=0,align='LEFT_BOTTOM');add('ATTR',d)
def wire(a,b,net):
 i=add('WIRE',{'zIndex':20});add('LINE',dict(fillColor=None,fillStyle=None,strokeColor=None,strokeStyle=None,strokeWidth=None,startX=a[0],startY=a[1],endX=b[0],endY=b[1],lineGroup=i));attr(i,'Relevance','[]');attr(i,'NET',net,*a,True)
def text(x,y,s,size=10):add('TEXT',dict(x=x,y=y,rotation=0,color='#303030',fontFamily=None,fontSize=size,fontWeight=False,italic=False,underline=False,align='LEFT_BOTTOM',value=s,fillColor=None,zIndex=100))
def move(ref,x,y,name):
 h,d,a=T[ref];dx=x-d['x'];dy=y-d['y'];d.update(x=x,y=y)
 for v in a.values():
  if v.get('x') is not None:v['x']+=dx;v['y']+=dy
 a['Name']['value']=name
 if 'Value'in a:a['Value']['value']=name
 return h,d,a
move('J7',1800,-485,'SC7A20H / 1x8')
move('J8',2070,-395,'INT SELECT / OPEN')
move('R22',1940,-510,'10k')
move('C13',2150,-510,'100nF')
# Bind R22 to the existing, native 10k part, with explicit valid symbol/footprint.
h,d,a=T['R22'];meta=D['0d6d7d23a64cf9fc'][1][1]['attributes']
for k,v in meta.items():
 if k in ['Designator','Name','Value','SymbolName','FootprintName']:continue
 if k in a:a[k]['value']=v
 else:attr(h['id'],k,v)
a['Device']['value']='0d6d7d23a64cf9fc';d['attrs']['FootprintName']=meta['FootprintName'];d['attrs']['DeviceName']=json.dumps(dict(name='0603WAF1002T5E',uuid='0d6d7d23a64cf9fc',source=''))
for n,net in {1:'3V3',2:'GND',3:'I2C_SCL',4:'I2C_SDA',6:'SC7_CSB',7:'SC7_INT1',8:'SC7_INT2'}.items():
 y=-520+(n-1)*10;wire((1670,y),(1780,y),net)
text(1740,-480,'NC',8)
for n,label in enumerate(['VCC','GND','SCK/SCL','SDO/SDI','SDI (NC)','CSB','INT1','INT2'],1):text(1820,-517+(n-1)*10,label,8)
wire((1940,-555),(1940,-530),'3V3');wire((1940,-465),(1940,-490),'SC7_CSB')
wire((2150,-555),(2150,-530),'3V3');wire((2150,-465),(2150,-490),'GND')
for n,net in enumerate(['SC7_INT1','ACC_INT','SC7_INT2'],1):wire((1980,-405+(n-1)*10),(2050,-405+(n-1)*10),net)
for h,d in P:
 if h['type']!='TEXT':continue
 old=d['value']
 if old.startswith('09  '):d['value']='09  SC7A20H / 已验证 I2C 接线 + 中断选择预留'
 if old.startswith('SC7A20H 实物'):d['value']='SC7A20H：0x18 / WHO_AM_I=0x11 已通过；SDA 接模块 SDO/SDI，见区块 09。'
 if old.startswith('J7/J8 只表达'):d['value']='J7 编号从实物照片右侧 VCC 端起：1 VCC，2 GND，3 SCL，4 SDO/SDI。'
 if old.startswith('模块照片确认后'):d['value']='5 SDI 不接；6 CSB 经 R22 上拉；7 INT1，8 INT2。2.54mm 排母尺寸待实测。'
 if old.startswith('未提供 INT'):d['value']='J8 默认不短接；验证后选 1-2 或 2-3 → GPIO1。中断极性/类型/唤醒待测。'
 if old.startswith('全图通用阻容'):d['value']='已验证身份与三轴读取；精度/六面校准留到装板。其余封装/BOM 仍需逐项复核。'
# Save source page; original library records are preserved by native editor.
Path('tmp/sc7_page_apply.txt').write_text('\n'.join(json.dumps(h,ensure_ascii=False,separators=(',',':'))+'||'+json.dumps(d,ensure_ascii=False,separators=(',',':'))+'|' for h,d in P),encoding='utf8')
print('PAGE',len(P),'removed local wire groups',len(remove))
