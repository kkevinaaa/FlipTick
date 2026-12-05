import json,collections
from pathlib import Path
rows=[tuple(json.loads(s) for s in l.rstrip('|').split('||')) for l in Path('hardware/Trail1_DualPCB_V0.1_source.txt').read_text(encoding='utf8').splitlines()]
wires={h['id']:[] for h,d in rows if h['type']=='WIRE'};names={}
for h,d in rows:
 if h['type']=='LINE':wires[d['lineGroup']].append(((d['startX'],d['startY']),(d['endX'],d['endY'])))
 if h['type']=='ATTR' and d['key']=='NET':names.setdefault(d['parentId'],set()).add(d['value'])
root={w:w for w in wires}
def find(w):
 if root[w]!=w:root[w]=find(root[w])
 return root[w]
def union(a,b):root[find(b)]=find(a)
def on(p,a,b):return (p[0]-a[0])*(b[1]-a[1])==(p[1]-a[1])*(b[0]-a[0]) and min(a[0],b[0])<=p[0]<=max(a[0],b[0]) and min(a[1],b[1])<=p[1]<=max(a[1],b[1])
keys=list(wires)
for i,w in enumerate(keys):
 for v in keys[i+1:]:
  if any(on(p,c,d) for a,b in wires[w] for p in [a,b] for c,d in wires[v]) or any(on(p,a,b) for c,d in wires[v] for p in [c,d] for a,b in wires[w]):union(w,v)
groups=collections.defaultdict(set)
for w,ns in names.items():groups[find(w)]|=ns
for rt,ns in groups.items():
 if len(ns)>1:
  print('SHORT',ns)
  for w in keys:
   if find(w)==rt:print(wires[w],names.get(w))
pins=json.loads(Path('tmp/draft_pin_positions.json').read_text())
connected={}
for ref,ps in pins.items():
 for n,p in ps.items():
  hits=[w for w,ss in wires.items() if any(on(p,a,b) for a,b in ss)]
  nets=set().union(*(groups[find(w)] for w in hits)) if hits else set()
  connected[ref+'.'+n]=sorted(nets)
  if not hits:print('OPEN',ref,n)
Path('tmp/draft_calculated_nets.json').write_text(json.dumps(connected,indent=2))
print('wire groups',len(wires),'pins',len(connected))
