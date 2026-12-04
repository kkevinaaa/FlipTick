"""Run bounded MCU diagnostics and save unmodified serial output + provenance."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import time
import serial

p=argparse.ArgumentParser()
p.add_argument('commands',nargs='+')
p.add_argument('--port',default='COM7')
p.add_argument('--output',type=Path)
p.add_argument('--device',choices=['sc7','mpu6050'],default='sc7')
args=p.parse_args()
assert all(c in ('ABCDEFGH' if args.device=='mpu6050' else 'pqrsABCDEF') and len(c)==1 for c in args.commands)
root=Path(__file__).resolve().parents[1]
stamp=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime('%Y%m%d_%H%M%S')
out=args.output or root/'logs'/(args.device+'_bus_diagnostic_'+stamp)
out.mkdir(parents=True,exist_ok=True)
source,config=('mpu6050_compare.cpp','mpu6050_config.h') if args.device=='mpu6050' else ('bus_diagnostic.cpp','capture_config.h')
manifest={str(x.relative_to(root)):hashlib.sha256(x.read_bytes()).hexdigest()
          for x in [root/'src'/source,root/'include'/config,
                    root/'platformio.ini',Path(__file__).resolve()]}
(out/(stamp+'_manifest.json')).write_text(json.dumps(dict(commands=args.commands,port=args.port,device=args.device,
    sources=manifest),indent=2),encoding='utf-8')
print('OUTPUT',out,flush=True)
with serial.Serial(args.port,115200,timeout=.2) as ser:
    ser.dtr=False;ser.rts=False
    ser.write(b'?')
    deadline=time.monotonic()+8
    while True:
        line=ser.readline()
        expected=b'READY,mpu6050_compare_v1' if args.device=='mpu6050' else b'READY,bus_diagnostic_v1'
        if expected in line:break
        if time.monotonic()>deadline:raise RuntimeError('diagnostic handshake missing')
    for index,cmd in enumerate(args.commands,1):
        path=out/f'{stamp}_{index:02d}_{cmd}.log'
        print('START',cmd,flush=True)
        with path.open('xb') as f:
            ser.write(cmd.encode('ascii'))
            deadline=time.monotonic()+(90 if cmd in 'EFGH' else 45)
            while True:
                line=ser.readline()
                if line:f.write(line)
                if line.startswith((b'STAT,',b'END,',b'ABORT,')):
                    print(line.decode('ascii',errors='replace').strip(),flush=True)
                if line.startswith(b'ABORT,'):raise RuntimeError('MCU configuration failed')
                if line.startswith(('END,'+cmd+',').encode()):break
                if time.monotonic()>deadline:raise TimeoutError(cmd)
print('COMPLETE',flush=True)
