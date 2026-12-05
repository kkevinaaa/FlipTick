import json, copy, math, uuid
from pathlib import Path
D=json.loads(Path('tmp/templates_parsed.json').read_text(encoding='utf8'))
P=D['481c93e95898b23b']
def uid(): return uuid.uuid4().hex[:16]
def attrs(rows,p): return {d['key']:d for h,d in rows if h['type']=='ATTR' and d.get('parentId')==p}
T={}
for h,d in P:
    if h['type']=='COMPONENT':
        a=attrs(P,h['id'])
        if 'Designator' in a:T[a['Designator']['value']]=(h,d,a)
out=[copy.deepcopy(P[0]),copy.deepcopy(P[1])]
ticket=1000
def add(typ,d,id=None):
    global ticket
    ticket+=1; ident=id or uid();out.append((dict(type=typ,ticket=ticket,id=ident),d));return ident
def attr(parent,key,value,x=None,y=None,show=False):
    a=copy.deepcopy(T['R1'][2]['Name']);a.update(parentId=parent,key=key,value=value,x=x,y=y,valueVisible=show,keyVisible=False,fontSize=8,rotation=0,align='LEFT_BOTTOM');add('ATTR',a)
def transform(x,y,r):
    c=round(math.cos(math.radians(r)));s=round(math.sin(math.radians(r)));return (x*c+y*s,-x*s+y*c)
parts={}; expected={}
def comp(template,ref,x,y,name=None,r=0,generic=False):
    h,d,a=T[template];ident=uid();q=copy.deepcopy(d);q.update(x=x,y=y,rotation=r);add('COMPONENT',q,ident)
    for key,old in a.items():
        v=copy.deepcopy(old);v['parentId']=ident
        if v.get('x') is not None:
            dx,dy=transform(v['x']-d['x'],v['y']-d['y'],r);v['x']=x+dx;v['y']=y+dy
        if key=='Designator':v.update(value=ref,x=x-15,y=y-30 if r else y+min(-25,(old.get('y') or d['y'])-d['y']),fontSize=8,rotation=0)
        if key=='Name' and name is not None:v.update(value=name,x=x+10 if r else x-15,y=y+6 if r else y+max(35,(old.get('y') or d['y'])-d['y']),fontSize=8,rotation=0,align='LEFT_BOTTOM')
        if key=='Unique ID':v['value']=''
        add('ATTR',v)
    if generic:
        for key,value in [('Value',name),('Supplier Part',''),('Manufacturer Part',''),('Description','DRAFT: value shown on schematic; exact orderable part TBD')]:attr(ident,key,value)
    sy=D[a['Symbol']['value']];pa={}
    for sh,sd in sy:
        if sh['type']=='ATTR':pa.setdefault(sd.get('parentId'),{})[sd['key']]=sd['value']
    pins={}
    for sh,sd in sy:
        if sh['type']=='PIN':
            dx,dy=transform(sd['x'],sd['y'],r);num=pa[sh['id']]['Pin Number'];pins[num]=(x+dx,y+dy)
    parts[ref]=pins;return pins
def wire(points,net=None):
    w=add('WIRE',{'zIndex':20})
    for a,b in zip(points,points[1:]):
        if a==b:continue
        add('LINE',dict(fillColor=None,fillStyle=None,strokeColor=None,strokeStyle=None,strokeWidth=None,startX=a[0],startY=a[1],endX=b[0],endY=b[1],lineGroup=w))
    attr(w,'Relevance','[]')
    if net:attr(w,'NET',net,*points[-1],True)
    return w
def pin(ref,n):return parts[ref][str(n)]
def stub(ref,n,net,dx=40,dy=0):
    p=pin(ref,n);wire([p,(p[0]+dx,p[1]+dy)],net);expected.setdefault(net,[]).append([ref,str(n)])
def link(a,an,b,bn,via=(),net=None):
    wire([pin(a,an),*via,pin(b,bn)],net)
    if net:expected.setdefault(net,[]).extend([[a,str(an)],[b,str(bn)]])
def text(x,y,s,size=11):
    add('TEXT',dict(x=x,y=y,rotation=0,color='#303030',fontFamily=None,fontSize=size,fontWeight=False,italic=False,underline=False,align='LEFT_BOTTOM',value=s,fillColor=None,zIndex=100))
def box(x1,y1,x2,y2,title):
    rect=copy.deepcopy(next(d for h,d in P if h['type']=='RECT'));rect.update(dotX1=x1,dotY1=y1,dotX2=x2,dotY2=y2,strokeColor='#708090',strokeWidth=1,zIndex=0);add('RECT',rect);text(x1+15,y1+28,title,16)
def passive(template,ref,x,y,value,top,bottom):
    comp(template,ref,x,y,value,r=90,generic=True);stub(ref,2,top,0,-25);stub(ref,1,bottom,0,25)

# Existing native border, resized to A2. Library/device definitions remain in project.
border=next((h,d) for h,d in P if h['type']=='COMPONENT' and h['id']=='55eed45dfee50240')
for h,d in P:
    if h['type']=='ATTR' and d.get('parentId')=='55eed45dfee50240':
        q=copy.deepcopy(d)
        if q['key'] in ('Size','Page Size'):q['value']='A2'
        if q['key']=='Width':q['value']='2338'
        if q['key']=='Height':q['value']='1654'
        if q['key']=='Title Block':q['value']='0'
        pass
text(60,-1620,'TRAIL-1 / 双层番茄钟 / V0.1 电路初稿 / 2026-12-01',22)

# Charging and load sharing: local passive networks around U2 and Q1.
box(50,-1590,730,-1120,'01  单节锂电充电 500 mA + USB / 电池切换')
comp('U2','U2',340,-1430,'TP4054 (UMW)')
comp('R1','R1',455,-1440,'2k 1%',generic=True)
link('U2',5,'R1',1);stub('R1',2,'GND',30)
stub('U2',4,'VBUS',65)
stub('U2',2,'GND',-40)
stub('U2',3,'VBAT',-80)
comp('C1','C1',180,-1390,'10uF / 10V',90,True)
link('U2',3,'C1',2,[(180,-1420)]);stub('C1',1,'GND',0,25)
comp('C1','C2',560,-1390,'4.7uF / 10V',90,True)
wire([pin('U2',4),(560,-1420),pin('C2',2)],'VBUS');stub('C2',1,'GND',0,25)
stub('U2',1,'CHRG_N',-75)
passive('R1','R2',240,-1510,'10k','3V3','CHRG_N')
comp('H2','J1',130,-1480,'BATTERY 1S / 插座待定',generic=True)
stub('J1',1,'VBAT',-35);stub('J1',2,'GND',-35)
comp('Q1','Q1',340,-1250,'AO3401A / AOS')
stub('Q1',3,'VBAT',0,-40);stub('Q1',2,'SYS',0,40)
comp('R1','R3',230,-1210,'100k',90,True)
wire([pin('Q1',1),(230,-1250),pin('R3',2)],'VBUS');stub('R3',1,'GND',0,25)
comp('D2','D1',490,-1210,'SS34-E')
wire([pin('Q1',2),(350,-1210),pin('D1',1)],'SYS');stub('D1',2,'VBUS',50)
text(70,-1165,'RPROG = 2k → 500mA；Q1：D(3)→电池，S(2)→SYS，G(1)→VBUS',10)
text(70,-1145,'电池：带保护板 1000mAh / 50×35×5mm；500mA 为设定值，需验证温升。',10)

# Native USB connector, separate CC resistors, protected data to C3.
box(50,-1100,730,-600,'02  USB-C / USB Serial-JTAG / ESD')
comp('USB1','USB1',225,-930,'ZX-TYPEC-WTM1648')
for n,net in [('B1A12','GND'),('B4A9','VBUS'),('B6','USB_DP'),('A7','USB_DM'),('A6','USB_DP'),('B7','USB_DM'),('A4B9','VBUS'),('A1B12','GND')]:stub('USB1',n,net,-65)
for n in ['17','18','19','20']:stub('USB1',n,'GND',35)
comp('R1','R4',105,-965,'5.1k',generic=True);link('R4',2,'USB1','B5');stub('R4',1,'GND',-25)
comp('R1','R5',105,-905,'5.1k',generic=True);link('R5',2,'USB1','A5');stub('R5',1,'GND',-25)
text(160,-955,'NC',7);text(160,-895,'NC',7)
comp('D3','U5',480,-930,'USBLC6-2SC6 / UMW')
stub('U5',1,'USB_DP',-55);stub('U5',3,'USB_DM',-55);stub('U5',2,'GND',-25)
stub('U5',5,'VBUS',50)
comp('R1','R6',610,-940,'22R',generic=True);link('U5',6,'R6',1);stub('R6',2,'MCU_DP',30)
comp('R1','R7',610,-860,'22R',generic=True);link('U5',4,'R7',1,[(550,-920),(550,-860)]);stub('R7',2,'MCU_DM',30)
passive('C1','C3',480,-790,'100nF','VBUS','GND')
text(75,-710,'D+ → GPIO19；D− → GPIO18。22Ω 靠近主控；ESD 靠近 USB 插座。',11)
text(75,-685,'CC1、CC2 分别 5.1k 下拉。SBU1、SBU2 不连接；外壳接 GND。',11)
text(75,-660,'500mA 充电 + 系统负载：使用足够电流的 5V 电源；USB 主机供电策略待验证。',10)

box(50,-580,730,-170,'03  3.3V 电源 / 低电压工作范围待实测')
comp('U3','U3',365,-420,'AP2112K-3.3')
comp('C1','C4',190,-390,'10uF / 10V',90,True)
wire([pin('U3',1),(190,-430),pin('C4',2)],'SYS')
wire([pin('U3',3),(250,-410),(250,-430),pin('U3',1)])
stub('U3',2,'GND',-35);stub('C4',1,'GND',0,30)
comp('C1','C5',520,-390,'10uF / 10V',90,True)
wire([pin('U3',5),(520,-430),pin('C5',2)],'3V3');stub('C5',1,'GND',0,30)
text(420,-410,'NC',8)
text(75,-280,'输入输出陶瓷电容 X5R/X7R，按直流偏压后的有效容量检查。',11)
text(75,-255,'电池低于 3.3V + 压差后进入掉压区；应结合 Wi-Fi 瞬态确定低电关机阈值。',10)
text(75,-230,'底板常供电，固件休眠；本稿未加入总电源开关。LDO 功耗/温升仍需验证。',10)

# MCU grouping with shared local power decoupling and reset/boot.
box(750,-1590,1480,-1050,'04  ESP32-C3 / 启动、复位、下载')
comp('U1','U1',1110,-1390,'ESP32-C3-WROOM-02-H4')
mapping={1:'3V3',2:'EN',3:'I2C_SDA',4:'I2C_SCL',5:'BUZZ_PWM',6:'CHRG_N',7:'STRAP_IO8',8:'BOOT_N',9:'GND',10:'IO10_SPARE',11:'UART_RX',12:'UART_TX',13:'MCU_DM',14:'MCU_DP',15:'BAT_ADC',16:'STRAP_IO2',17:'ACC_INT',18:'RTC_INT_N',19:'GND'}
for n,net in mapping.items():stub('U1',n,net,-80 if n<=10 else 45)
passive('C1','C6',870,-1450,'100nF','3V3','GND')
passive('C1','C7',960,-1450,'10uF','3V3','GND')
passive('R1','R8',870,-1280,'10k','3V3','EN')
passive('C1','C8',970,-1190,'1uF','EN','GND')
comp('U5','SW1',870,-1190,'RESET');stub('SW1',1,'EN',-35);stub('SW1',2,'GND',30)
passive('R1','R9',1090,-1210,'10k','3V3','BOOT_N')
comp('U5','SW2',1220,-1190,'BOOT');stub('SW2',1,'BOOT_N',-35);stub('SW2',2,'GND',30)
passive('R1','R10',1300,-1450,'10k','3V3','STRAP_IO8')
passive('R1','R11',1400,-1450,'10k','3V3','STRAP_IO2')
comp('H1','J2',1400,-1200,'UART / DEBUG',generic=True)
for n,net in enumerate(['GND','UART_TX','UART_RX','3V3'],1):stub('J2',n,net,-45)
text(770,-1100,'GPIO0: RTC 唤醒；GPIO1: 运动中断；GPIO3: ADC；GPIO4/5: SDA/SCL（初稿分配）',10)
text(770,-1075,'保留 GPIO2/8/9 启动电平；按住 BOOT 再 RESET 可手动进入下载模式。',10)

box(750,-1030,1480,-600,'05  PCF8523T RTC / 32.768kHz')
comp('U4','U4',1120,-860,'PCF8523T/1,118')
comp('X1','X1',940,-900,'32.768k / CL12.5pF')
link('X1',1,'U4',1,[(890,-900),(890,-875)])
link('X1',2,'U4',2,[(990,-900),(990,-865)])
stub('U4',4,'GND',-35);stub('U4',8,'3V3',45)
stub('U4',7,'RTC_INT_N',45);stub('U4',6,'I2C_SCL',45);stub('U4',5,'I2C_SDA',45)
comp('R1','R12',980,-805,'0R / FIT',generic=True)
link('U4',3,'R12',2,[(1020,-855),(1020,-805)]);stub('R12',1,'3V3',-40)
passive('C1','C9',1330,-850,'100nF','3V3','GND')
passive('R1','R13',1400,-850,'10k','3V3','RTC_INT_N')
comp('H2','J3',900,-700,'RTC BACKUP / DNP',generic=True)
stub('J3',2,'GND',-40);stub('J3',1,'RTC_BACKUP',-55)
comp('R1','R14',1070,-730,'0R / DNP',generic=True)
stub('R14',1,'RTC_BACKUP',-50);wire([pin('R14',2),(1100,-730),(1100,-785),(1020,-785),(1020,-805)])
text(770,-655,'首版无备用电池：R12 装、R14 不装。加备用电池时先移除 R12，禁止同时装配。',10)
text(770,-630,'晶体候选 206 封装；CAP_SEL=1（12.5pF），PM=111；INT 作为低电平唤醒。',10)

box(750,-580,1480,-170,'06  无源蜂鸣器 / PWM 低边驱动')
comp('Q2','Q2',1120,-360,'Si2302CDS')
comp('R1','R15',1000,-360,'100R',generic=True);link('R15',2,'Q2',1);stub('R15',1,'BUZZ_PWM',-60)
passive('R1','R16',1050,-280,'100k','BUZZ_GATE','GND')
wire([pin('R15',2),(1050,-360),(1050,-325)],'BUZZ_GATE')
stub('Q2',2,'GND',0,35)
comp('H2','J4',1240,-450,'BUZZER 12085 / 16R',generic=True)
wire([pin('J4',2),(1130,-445),pin('Q2',3)],'BUZZ_LOW')
comp('D2','D2',1340,-400,'SS34-E',90)
stub('D2',1,'VBUZZ',0,25);stub('D2',2,'BUZZ_LOW',0,-25)
stub('J4',1,'VBUZZ',-55)
comp('R1','R17',1010,-470,'0R / DNP',generic=True);stub('R17',1,'3V3',-50);stub('R17',2,'VBUZZ',45)
text(770,-220,'额定电压/谐振频率待确认；R17 先不装。固件初始输出低，禁止长时间直流导通。',10)
text(770,-195,'J4 为连接逻辑占位；实物两脚孔距、正负标记及最终焊盘待核对。',10)

box(1500,-1590,2250,-1030,'07  板间 I²C / 上板 OLED / 模块接口')
comp('H1','J5',1750,-1460,'LOWER LINK / 备用',generic=True)
comp('H1','J6',2050,-1460,'UPPER OLED',generic=True)
for n,net in enumerate(['GND','3V3','I2C_SCL','I2C_SDA'],1):
    stub('J5',n,net,-80);stub('J6',n,net,-80)
passive('R1','R18',1600,-1320,'4.7k / DNP','3V3','I2C_SCL')
passive('R1','R19',1750,-1320,'4.7k / DNP','3V3','I2C_SDA')
passive('C1','C10',2020,-1320,'100nF','3V3','GND')
passive('C1','C11',2140,-1320,'10uF','3V3','GND')
text(1520,-1225,'OLED：排针朝上、正面看从左到右 GND / VCC / SCL / SDA。安装螺丝 M2。',11)
text(1520,-1200,'排针按照片接线，模块供电暂按 3.3V；2.54mm 间距、孔距和高度仍需实测。',10)
text(1520,-1175,'四根 M3 铜柱分别传 GND / 3V3 / SCL / SDA；角位未分配，不能据本稿钻孔。',10)
text(1520,-1150,'I²C 上拉先检查 OLED/SC7A20H 模块已有阻值；R18/R19 作为不装预留。',10)
text(1520,-1125,'SC7A20H：3V3、GND、SCL、SDA、ACC_INT 为逻辑接口，排针顺序待模块照片。',10)
text(1520,-1100,'本页表达上下板连接关系；PCB 前应拆为上板/底板两块独立设计并复核物理接口。',10)
text(1520,-1075,'屏幕驱动沿用 SSD1327 原记录；分辨率、地址和初始化仍须实验验证。',10)

box(1500,-1010,2250,-650,'08  电池电压采样 / ADC1 GPIO3')
comp('R1','R20',1700,-850,'470k 1%',generic=True);stub('R20',1,'VBAT',-55)
comp('R1','R21',1830,-800,'470k 1%',90,True)
wire([pin('R20',2),(1830,-850),pin('R21',2)],'BAT_ADC');stub('R21',1,'GND',0,30)
comp('C1','C12',2000,-800,'100nF',90,True)
wire([(1830,-850),(2000,-850),pin('C12',2)]);stub('C12',1,'GND',0,30)
text(1520,-710,'4.2V 电池 → 2.1V ADC；采用合适衰减档并校准。高阻分压需留稳定时间。',11)
text(1520,-680,'采样不能代替保护板；阈值按整机压降实测。若增设总开关，需重新处理 ADC 反向供电。',10)

box(1500,-630,2250,-170,'09  SC7A20H 模块 / 逻辑接口占位（物理针序待定）')
comp('H1','J7',1750,-460,'SC7 I2C / 逻辑占位',generic=True)
for n,net in enumerate(['GND','3V3','I2C_SCL','I2C_SDA'],1):stub('J7',n,net,-70)
comp('H2','J8',2070,-460,'SC7 INT / 逻辑占位',generic=True)
stub('J8',1,'ACC_INT',-65);stub('J8',2,'GND',-65)
passive('C1','C13',1860,-450,'100nF','3V3','GND')
passive('R1','R22',2170,-450,'10k / DNP','3V3','ACC_INT')
text(1520,-330,'J7/J8 只表达需要的信号，不代表实物是 4+2 针，也不代表实物针号。',11)
text(1520,-305,'模块照片确认后替换为真实排母符号/封装；INT 极性、电气类型和唤醒配置待确认。',10)
text(1520,-280,'未提供 INT 时保留轮询方案；低功耗运动唤醒需按模块实际能力决定。',10)
text(1520,-235,'全图通用阻容按图示数值选型；连接器封装占位。未进行硬件验证，不用于直接下单。',10)
text(1520,-210,'其余待定项与验证记录见 hardware/Trail1_DualPCB_V0.1_review.md。',10)
# Local peripheral wiring: keep decoupling and reset components visibly connected
# around their parent circuit rather than isolated by a label on every terminal.
wire([pin('C6',2),(870,-1470),(960,-1470),(1030,-1470),(1030,-1435),pin('U1',1)])
wire([pin('C6',1),(870,-1405),(960,-1405),pin('C7',1)])
wire([pin('C6',2),(800,-1470),(800,-1300),pin('R8',2)])
wire([pin('U1',2),(980,-1425),(980,-1230),(820,-1230),(820,-1190),pin('SW1',1)])
wire([pin('R8',1),(870,-1230)])
wire([pin('C8',2),(970,-1230)])
wire([pin('SW1',2),(930,-1190),(930,-1145),(970,-1145)])
wire([pin('R9',1),pin('SW2',1)])
wire([pin('U4',8),(1300,-875),(1300,-895),(1400,-895),pin('R13',2)])
wire([pin('C9',2),(1330,-895)])
wire([pin('U4',7),(1270,-865),(1270,-785),(1400,-785),pin('R13',1)])
wire([pin('J6',2),(1900,-1465),(1900,-1365),(2140,-1365)])
wire([pin('C10',2),(2020,-1365)])
wire([pin('J6',1),(1870,-1475),(1870,-1275),(2140,-1275)])
wire([(1600,-1365),(1900,-1365)])
wire([pin('D2',1),(1380,-380),(1380,-490),(1170,-490),(1170,-455),pin('J4',1)])
wire([(1130,-400),(1280,-400),(1280,-440),(1340,-440)])

# JLCEDA stores one electrically continuous wire in one lineGroup. Merge touching
# local branches explicitly; mere coincident coordinates in separate groups do not
# establish connectivity after File Source import (verified with native netlist).
ww={h['id']:[] for h,d in out if h['type']=='WIRE'}
for h,d in out:
    if h['type']=='LINE':ww[d['lineGroup']].append(((d['startX'],d['startY']),(d['endX'],d['endY'])))
roots={w:w for w in ww}
def find(w):
    if roots[w]!=w:roots[w]=find(roots[w])
    return roots[w]
def on(p,a,b):return (p[0]-a[0])*(b[1]-a[1])==(p[1]-a[1])*(b[0]-a[0]) and min(a[0],b[0])<=p[0]<=max(a[0],b[0]) and min(a[1],b[1])<=p[1]<=max(a[1],b[1])
ks=list(ww)
for i,w in enumerate(ks):
    for v in ks[i+1:]:
        if any(on(p,c,d) for a,b in ww[w] for p in [a,b] for c,d in ww[v]) or any(on(p,a,b) for c,d in ww[v] for p in [c,d] for a,b in ww[w]):roots[find(v)]=find(w)
merged=[];seenattrs=set()
for h,d in out:
    if h['type']=='WIRE' and find(h['id'])!=h['id']:continue
    if h['type']=='LINE':d['lineGroup']=find(d['lineGroup'])
    if h['type']=='ATTR' and d.get('parentId') in ww:
        d['parentId']=find(d['parentId']);k=(d['parentId'],d['key'],d['value'])
        if k in seenattrs:continue
        seenattrs.add(k)
    merged.append((h,d))
out=merged
Path('hardware/Trail1_DualPCB_V0.1_source.txt').write_text('\n'.join(json.dumps(h,separators=(',',':'))+'||'+json.dumps(d,ensure_ascii=False,separators=(',',':'))+'|' for h,d in out)+'\n',encoding='utf8')
Path('tmp/draft_expected_nets.json').write_text(json.dumps(expected,indent=2),encoding='utf8')
Path('tmp/draft_pin_positions.json').write_text(json.dumps(parts),encoding='utf8')
print('Native page records',len(out),'components',len(parts),'source bytes',Path('hardware/Trail1_DualPCB_V0.1_source.txt').stat().st_size)
