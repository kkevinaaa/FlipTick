import serial,time
from pathlib import Path
s=serial.Serial();s.port='COM7';s.baudrate=115200;s.timeout=.2;s.dtr=False;s.rts=False
with s:
    s.reset_input_buffer();s.write(b'0');s.flush();end=time.monotonic()+2;data=b''
    while time.monotonic()<end:data+=s.read(s.in_waiting or 1)
p=Path('experiments/03_sc7a20h_axes/logs/oled_benchmark_20261202/195743.log')
with p.open('a',encoding='utf-8') as f:f.write('\nHOST_COMMAND,0\n'+data.decode(errors='replace'))
print(data.decode(errors='replace'))
for name in ['experiments/03_sc7a20h_axes/OLED_BENCHMARK.md','Logs.md']:
    with Path(name).open('a',encoding='utf-8') as f:
        f.write('\n\n用户确认：静态五档明暗能区分，动态明显闪烁。已发送0停止时间抖动并停留静态灰阶图、释放串口。当前参数下采用静态空间抖动，放弃四相位时间抖动；不把模拟灰阶结果等同于原生灰度支持。\n')
