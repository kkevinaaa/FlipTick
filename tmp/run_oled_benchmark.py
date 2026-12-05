import serial,time
from pathlib import Path
from datetime import datetime
root=Path('experiments/03_sc7a20h_axes/logs/oled_benchmark_20261202');root.mkdir(parents=True,exist_ok=True)
p=root/(datetime.now().strftime('%H%M%S')+'.log')
s=serial.Serial();s.port='COM7';s.baudrate=115200;s.timeout=.2;s.dtr=False;s.rts=False
with s,p.open('w',encoding='utf-8') as f:
    def capture(seconds):
        start=time.monotonic();buf=b''
        while time.monotonic()-start<seconds:
            buf+=s.read(s.in_waiting or 1)
            while b'\n' in buf:
                line,buf=buf.split(b'\n',1);line=line.decode(errors='replace').strip()
                print(line,flush=True);f.write(line+'\n');f.flush()
        if buf:f.write(buf.decode(errors='replace'))
    capture(1)
    for cmd,seconds in [('?',1),('r',20),('m',20)]:
        f.write('HOST_COMMAND,'+cmd+'\n');f.flush();s.write(cmd.encode());s.flush();capture(seconds)
print('LOG',p)
