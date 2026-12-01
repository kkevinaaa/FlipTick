"""Summarize completed logs without changing raw records."""
import argparse,csv,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('folder',type=Path);args=p.parse_args()
results=[]
for path in sorted(args.folder.glob('*.log')):
    stats={};hist={};end=None;data_rows=0;probes=[];faults=[];device='sc7'
    for line in path.read_text(encoding='utf-8').splitlines():
        v=line.split(',')
        if v[:2]==['META','mpu6050']:device='mpu6050'
        if v[0]=='STAT':stats[int(v[2])]=list(map(int,v[3:]))
        elif v[0]=='HIST':hist[int(v[2])]=int(v[3])
        elif v[0]=='END':end=v
        elif v[0]=='S':data_rows+=1
        elif v[0]=='PROBE':probes.append(list(map(int,v[2:])))
        elif v[0]=='FAULT':faults.append(v)
    if end is None:continue
    cmd=end[1];duration,samples,gap,write_sum,write_max,nf,dropped=map(int,end[2:])
    ready=sum(n for v,n in hist.items() if v&8)
    over=sum(n for v,n in hist.items() if v&8 and v&0xf0)
    result=dict(file=path.name,device=device,condition=cmd,duration_s=duration/1e6,samples=samples,
        sample_hz=samples/(duration/1e6),transactions=sum(s[0] for s in stats.values()),
        errors=sum(s[1] for s in stats.values()),
        status_errors=stats[0][1],xyz_errors=stats[1][1],source_errors=stats[2][1],
        max_gap_ms=gap/1000,max_write_ms=write_max/1000,
        mean_write_us=write_sum/samples if samples else 0,
        overrun_among_ready=over/ready if ready and device=='sc7' else None,
        data_rows=data_rows,error_records_dropped=dropped)
    assert nf==result['errors']
    if cmd in 'BDEF' or (device=='mpu6050' and cmd in 'GH'):assert data_rows==samples
    results.append(result)
with (args.folder/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
print(json.dumps(results,indent=2))
