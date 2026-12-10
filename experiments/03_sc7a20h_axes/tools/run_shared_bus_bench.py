"""Temporary shared_i2c measurement; always restore current lab_debug."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request,urlopen
import serial

ROOT=Path(__file__).resolve().parents[3]
BASE='http://127.0.0.1:8771'
def api(path,body=None):
    req=Request(BASE+path,data=None if body is None else json.dumps(body).encode(),
        headers={} if body is None else {'Content-Type':'application/json'})
    with urlopen(req,timeout=8) as response:return json.load(response)
def upload(project,env,port,out):
    with (out/('upload_'+env+'.log')).open('w',encoding='utf-8') as f:
        result=subprocess.run([sys.executable,'-m','platformio','run','-d',str(ROOT/project),
            '-e',env,'-t','upload','--upload-port',port],stdout=f,stderr=subprocess.STDOUT)
    if result.returncode:raise RuntimeError('Upload failed: '+env)
def open_port(port):
    end=time.monotonic()+12
    while True:
        device=serial.Serial(port=None,baudrate=115200,timeout=.2,write_timeout=2)
        device.dtr=device.rts=False;device.port=port
        try:device.open();return device
        except (OSError,serial.SerialException):
            device.close()
            if time.monotonic()>end:raise
            time.sleep(.2)
def restore(before,out):
    upload('firmware','lab_debug',before['port'],out)
    api('/api/connect',{'port':before['port']})
    api('/api/command',{'cmd':'mode','value':before['state']['mode']})
    api('/api/command',{'cmd':'clock','epoch':int(time.time())})
    keys=['int_threshold_mg','tap_threshold_mg','activity_sensitivity','screen_off_seconds',
        'oled_hz','mirror_hz','bound_up','bound_reading','alarm_enabled','sound_volume']
    end=time.monotonic()+8
    while time.monotonic()<end:
        time.sleep(.2);state=api('/api/state?after=999999999')
        current=state.get('state') or {}
        if (state['connected'] and not state['stale'] and current.get('mode')==before['state']['mode']
                and all(current.get(k)==before['state'][k] for k in keys)):
            (out/'restored.json').write_text(json.dumps(current,indent=2),encoding='utf-8')
            print('RESTORED lab_debug and original mode/parameters; web 8771',flush=True)
            return
    raise RuntimeError('Restored firmware but parameter/state verification failed')
def run(out):
    out.mkdir(parents=True,exist_ok=True)
    before=api('/api/state?after=999999999')
    assert before['connected'] and not before['stale'] and before['port']=='COM11'
    assert before['state']['mode']=='real' and before['state']['state']=='Clock','Run from idle real Clock only'
    assert not api('/api/recordings')['active'],'Preserve ongoing recording'
    (out/'before.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
    device=None;packets=[];api('/api/disconnect',{})
    try:
        upload('experiments/03_sc7a20h_axes','shared_i2c',before['port'],out)
        device=open_port(before['port']);time.sleep(1)
        with (out/'serial.jsonl').open('w',encoding='utf-8') as log:
            for trial,command in enumerate(['b','B','T','T'],1):
                device.write((command+'\n').encode());pending=b'';deadline=time.monotonic()+125
                while time.monotonic()<deadline:
                    pending+=device.read_until(b'\n',size=65536)
                    if not pending.endswith(b'\n'):continue
                    line=pending.decode(errors='replace').strip();pending=b''
                    log.write(json.dumps({'host':time.time(),'trial':trial,'line':line})+'\n');log.flush()
                    if line=='BENCH_SUITE_DONE':break
                    if line.startswith('BENCH_FAILED'):raise RuntimeError(line)
                    if not line.startswith('{'):continue
                    packet=json.loads(line);packet['trial']=trial;packets.append(packet)
                    if packet['type']=='result':
                        print(json.dumps({k:packet[k] for k in ['trial','case','fps','sample_hz','max_gap_us',
                            'oled_errors','sensor_errors','identity_errors','clock_errors','aborted']}),flush=True)
                else:raise RuntimeError('Benchmark suite timed out')
        results=[p for p in packets if p['type']=='result']
        assert len(results)==24,len(results)
        for result in results:
            trace=next(p for p in packets if p['type']=='trace' and p['trial']==result['trial'] and p['case']==result['case'])
            assert len(trace['samples'])==result['samples'] and not result['trace_dropped']
            times=[r[0] for r in trace['samples']]
            if len(times)>1:
                gaps=sorted(b-a for a,b in zip(times,times[1:]))
                assert gaps[-1]==result['max_gap_us']
                result['p50_gap_us']=gaps[len(gaps)//2]
                result['p99_gap_us']=gaps[int((len(gaps)-1)*.99)]
        (out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
        (out/'packets.json').write_text(json.dumps(packets,indent=2),encoding='utf-8')
    finally:
        if device:device.close()
        restore(before,out)
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();run(args.out.resolve())
