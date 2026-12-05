import sys,json,math,pathlib,collections
p=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(p/'python_deps'))
from shapely.geometry import Point,LineString,box
from shapely.affinity import rotate,translate
from gerbonara import GerberFile
rows=[]
for l in (p/'lower_source.txt').read_text(encoding='utf-8').splitlines():
    h,v=l.split('||',1);rows.append((json.loads(h),json.loads(v.removesuffix('|'))))
pads=json.loads((p/'pads.json').read_text(encoding='utf-8'))
# Connectivity check on SDA only, including copper widths and inter-layer vias.
nodes=[]
for h,v in rows:
    if v.get('netName')!='I2C_SDA':continue
    if h['type']=='LINE':nodes.append((h['id'],{v['layerId']},LineString([(v['startX'],v['startY']),(v['endX'],v['endY'])]).buffer(v['width']/2)))
    if h['type']=='VIA':nodes.append((h['id'],{1,2},Point(v['centerX'],v['centerY']).buffer(v['viaDiameter']/2)))
for c in pads:
    for v in c['pads']:
        if v['net']=='I2C_SDA':
            # A small centre disc suffices here: each actual pad is reached at its centre.
            nodes.append((c['ref']+'.'+v['padNumber'],{1,2} if v['hole'] else {v['layer']},Point(v['x'],v['y']).buffer(2)))
parents=list(range(len(nodes)))
def root(i):
    while parents[i]!=i:i=parents[i]
    return i
for i,(name,layers,shape) in enumerate(nodes):
    for j,(_,lj,sj) in enumerate(nodes[:i]):
        if layers&lj and shape.distance(sj)<.1:parents[root(i)]=root(j)
groups=collections.defaultdict(list)
for i,n in enumerate(nodes):groups[root(i)].append(n[0])
result={'sda_groups':list(groups.values())}
print(json.dumps(result,indent=2))
# Clearance of the two reported routes to ground pads, using full pad geometry.
for lineid,ref in [('96a920e4af9abd8b','C7'),('4e0da40be62599dd','C8')]:
    v=next(v for h,v in rows if h.get('id')==lineid)
    q=next(q for c in pads if c['ref']==ref for q in c['pads'] if q['padNumber']=='1')
    pad=translate(rotate(box(-q['pad'][1]/2,-q['pad'][2]/2,q['pad'][1]/2,q['pad'][2]/2),q['rotation']),q['x'],q['y'])
    track=LineString([(v['startX'],v['startY']),(v['endX'],v['endY'])]).buffer(v['width']/2)
    print(ref,'clearance_mm',pad.distance(track)*.0254)
for side,filename in [('top','Gerber_TopLayer.GTL'),('bottom','Gerber_BottomLayer.GBL')]:
    g=GerberFile.open(p/'gerber'/filename)
    (p/f'{side}_copper.svg').write_text(str(g.to_svg(force_bounds=((0,-65),(65,0)),fg='#c76d32',bg='#101820')),encoding='utf-8')
    for label,bounds in [('usb',((43,-40),(65,-10))),('power',((38,-54),(62,-37))),('rtc',((11,-45),(24,-21))),('decap',((17,-21),(27,-6)))]:
        (p/f'{side}_{label}.svg').write_text(str(g.to_svg(force_bounds=bounds,fg='#c76d32',bg='#101820')),encoding='utf-8')
(p/'connectivity_check.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
