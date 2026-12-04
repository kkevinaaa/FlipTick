"""Verify and summarize MPU6050 static runs. Raw logs are not changed."""
import argparse
import csv
import json
import math
import statistics
from collections import Counter
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('folder',type=Path)
args=p.parse_args()
results=[]
for path in sorted(args.folder.glob('*.log')):
    rows=[];means=None;end=None;stats={};hist={};config=[];timing=None;bus=None
    for line in path.read_text(encoding='utf-8').splitlines():
        v=line.split(',')
        if v[0]=='S':rows.append(v)
        elif v[0]=='TIMING':timing=list(map(int,v[2:]))
        elif v[0]=='CLOCK':
            assert v[1]==v[2],path
            bus=int(v[2])
        elif v[0]=='MEAN_G':means=list(map(float,v[2:]))
        elif v[0]=='END':end=v
        elif v[0]=='STAT':stats[int(v[2])]=list(map(int,v[3:]))
        elif v[0]=='HIST':hist[int(v[2])]=int(v[3])
        elif v[0]=='REG':config.append(v)
        elif v[0]=='ABORT':raise ValueError('Aborted run: '+str(path))
    if end is None:continue
    assert all(v[-1]=='1' for v in config),path
    assert means is not None
    cmd=end[1];duration,n,gap,write_sum,write_max,nf,dropped=map(int,end[2:])
    assert nf==sum(v[1] for v in stats.values())
    d=dict(file=path.name,condition=cmd,bus_hz=bus,poll_us=timing[1] if timing else 1000,
        duration_s=duration/1e6,samples=n,sample_hz=n*1e6/duration,
        transactions=sum(v[0] for v in stats.values()),errors=nf,
        status_attempts=stats[0][0],xyz_attempts=stats[1][0],
        status_errors=stats[0][1],xyz_errors=stats[1][1],max_gap_ms=gap/1000,
        mean_x_g=means[0],mean_y_g=means[1],mean_z_g=means[2],mean_norm_g=means[3],
        norm_std_g=None,norm_min_g=None,norm_max_g=None,near_clip_samples=None,
        int_high_before_fraction=None,int_low_after_fraction=None,
        max_write_ms=write_max/1000,status_histogram=json.dumps(hist),
        error_records_dropped=dropped,gaps_over_7p5ms=None)
    if cmd in 'BDEFGH':
        assert len(rows)==n
        seq=[int(v[2]) for v in rows];t=[int(v[3]) for v in rows]
        assert seq==list(range(1,n+1)) and all(b>a for a,b in zip(t,t[1:]))
        d['gaps_over_7p5ms']=sum(b-a>7500 for a,b in zip(t,t[1:]))
        xyz=[[int(v[i])/4096 for i in (5,6,7)] for v in rows]
        norms=[math.sqrt(sum(x*x for x in v)) for v in xyz]
        assert abs(statistics.mean(norms)-means[3])<1e-6
        d.update(norm_std_g=statistics.pstdev(norms),norm_min_g=min(norms),norm_max_g=max(norms),
            near_clip_samples=sum(max(abs(x) for x in v)>=32700/4096 for v in xyz),
            int_high_before_fraction=sum(int(v[9])==1 for v in rows)/n,
            int_low_after_fraction=sum(int(v[10])==0 for v in rows)/n)
    results.append(d)
assert results,'No completed MPU runs'
with (args.folder/'mpu_static_checks.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
print(json.dumps(results,indent=2))
