import json,collections,uuid,copy
from pathlib import Path
p=[(h,d) for h,d in json.loads(Path('tmp/junction_live_rows.json').read_text()) if d and h['type']!='ELE_PLACEHOLDER']
pins=json.loads(Path('tmp/draft_pin_positions.json').read_text());ps={tuple(x) for v in pins.values() for x in v.values()}
groups=collections.defaultdict(list)
for h,d in p:
 if h['type']=='LINE':groups[d['lineGroup']].append(((d['startX'],d['startY']),(d['endX'],d['endY'])))
def on(p,a,b):return (p[0]-a[0])*(b[1]-a[1])==(p[1]-a[1])*(b[0]-a[0]) and min(a[0],b[0])<=p[0]<=max(a[0],b[0]) and min(a[1],b[1])<=p[1]<=max(a[1],b[1])
def adjacent(ed):
 adj=collections.defaultdict(set)
 for a,b in ed:adj[a].add(b);adj[b].add(a)
 return adj
new={};removed=[];moved={}
for w,ss in groups.items():
 assert all(a[0]==b[0] or a[1]==b[1] for a,b in ss)
 points=set(sum(([a,b] for a,b in ss),[]))|{p for p in ps if any(on(p,a,b) for a,b in ss)};ed=set()
 for a,b in ss:
  pp=sorted(p for p in points if on(p,a,b));ed|={tuple(sorted((a,b))) for a,b in zip(pp,pp[1:])}
 adj=adjacent(ed)
 for a,nb in list(adj.items()):
  if len(nb)!=1 or a in ps:continue
  b=next(iter(nb));le=abs(a[0]-b[0])+abs(a[1]-b[1])
  if len(adj[b])+(b in ps)>=3 and le<=25:
   ed.remove(tuple(sorted((a,b))));removed.append((w,a,b));moved[(w,a)]=b
 # merge redundant degree-two straight vertices; keep pins and genuine branches
 changed=True
 while changed:
  changed=False;adj=adjacent(ed)
  for a,nb in adj.items():
   if len(nb)==2 and a not in ps:
    b,c=sorted(nb)
    if b[0]==a[0]==c[0] or b[1]==a[1]==c[1]:
     ed.remove(tuple(sorted((a,b))));ed.remove(tuple(sorted((a,c))));ed.add(tuple(sorted((b,c))));changed=True;break
 before={p for p in ps if any(on(p,a,b) for a,b in ss)};after={p for p in ps if any(on(p,a,b) for a,b in ed)}
 assert before==after,(w,before^after)
 new[w]=ed
out=[(copy.deepcopy(h),copy.deepcopy(d)) for h,d in p if h['type']!='LINE'];ticket=max(h.get('ticket',0) for h,d in out)
for h,d in out:
 if h['type']=='ATTR' and d.get('key')=='NET':
  key=(d['parentId'],(d.get('x'),d.get('y')))
  if key in moved:d['x'],d['y']=moved[key]
for w,ed in new.items():
 for a,b in sorted(ed):
  ticket+=1;out.append((dict(type='LINE',ticket=ticket,id=uuid.uuid4().hex[:16]),dict(fillColor=None,fillStyle=None,strokeColor=None,strokeStyle=None,strokeWidth=None,startX=a[0],startY=a[1],endX=b[0],endY=b[1],lineGroup=w)))
Path('tmp/junction_clean_source.txt').write_text('\n'.join(json.dumps(h,separators=(',',':'))+'||'+json.dumps(d,ensure_ascii=False,separators=(',',':'))+'|' for h,d in out)+'\n',encoding='utf8')
Path('tmp/junction_cleanup_report.json').write_text(json.dumps(dict(before_lines=sum(map(len,groups.values())),after_lines=sum(map(len,new.values())),pruned=removed,pin_groups_unchanged=True),indent=2))
print('lines',sum(map(len,groups.values())),'->',sum(map(len,new.values())),'pruned',len(removed),'all pin-to-wire memberships unchanged');print(removed)
