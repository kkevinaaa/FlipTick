import serial,time,sys
from datetime import datetime
from pathlib import Path
root=Path('experiments/03_sc7a20h_axes/logs/oled_native_gray_20261202');root.mkdir(parents=True,exist_ok=True)
p=root/(datetime.now().strftime('%H%M%S')+'_'+sys.argv[1]+'.log')
s=serial.Serial();s.port='COM7';s.baudrate=115200;s.timeout=.2;s.dtr=False;s.rts=False
with s:
    s.reset_input_buffer();s.write(sys.argv[1].encode());s.flush()
    end=time.monotonic()+4;data=b''
    while time.monotonic()<end:data+=s.read(s.in_waiting or 1)
p.write_bytes(data)
print(data.decode(errors='replace'));print('LOG',p)
