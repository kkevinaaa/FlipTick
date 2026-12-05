import serial,time,re,json
from pathlib import Path
from datetime import datetime
root=Path('experiments/03_sc7a20h_axes/logs/shared_i2c_20261202')
p=root/(datetime.now().strftime('%H%M%S')+'_continuous.log')
s=serial.Serial(); s.port='COM7';s.baudrate=115200;s.timeout=.25;s.dtr=False;s.rts=False
rows=[]
with s,p.open('w',encoding='utf-8') as f:
    start=time.monotonic(); last=start
    while time.monotonic()-start<300:
        line=s.readline().decode('utf-8',errors='replace').strip()
        if line:
            f.write(line+'\n'); f.flush()
            if line.startswith('STAT,'): rows.append(line)
            else: print(line,flush=True)
        if time.monotonic()-last>=30:
            print(rows[-1] if rows else 'NO_STATS',flush=True);last=time.monotonic()
summary={'log':str(p),'duration_s':round(time.monotonic()-start,1),'reports':len(rows),'first':rows[0] if rows else None,'last':rows[-1] if rows else None}
p.with_suffix('.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary),flush=True)
