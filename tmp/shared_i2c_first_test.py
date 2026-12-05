import serial, time
from pathlib import Path
from datetime import datetime
out=Path('experiments/03_sc7a20h_axes/logs/shared_i2c_20261202')
out.mkdir(parents=True,exist_ok=True)
p=out/(datetime.now().strftime('%H%M%S')+'_first_test.log')
s=serial.Serial()
s.port='COM7'; s.baudrate=115200; s.timeout=0.2; s.dtr=False; s.rts=False
with s, p.open('w',encoding='utf-8') as f:
    def capture(seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            line=s.readline().decode('utf-8',errors='replace').strip()
            if line:
                f.write(line+'\n'); f.flush(); print(line,flush=True)
    capture(2)
    for command,seconds in [('s',3),('i',3),('1',15)]:
        f.write('HOST_COMMAND,'+command+'\n'); f.flush()
        s.write(command.encode()); s.flush(); capture(seconds)
print('LOG',p)
