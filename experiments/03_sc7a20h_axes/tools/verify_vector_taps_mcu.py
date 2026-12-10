"""Replay every saved raw capture through the actual compiled MCU detectors.

Requires lab_bus_bench and exclusive serial access. Restores no user parameters;
the final lab_debug upload/real-mode reconnect is done by the deployment step.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import serial
from verify_motion_replay import capture,DATA,REPO
from replay_vector_taps import VectorTap,pairs


def main():
    p=argparse.ArgumentParser();p.add_argument('--port',default='COM11');args=p.parse_args()
    out=REPO/'tmp/vector_tap_20261210';out.mkdir(parents=True,exist_ok=True)
    result=[];ident=0;pending=b'';recent=[]
    device=serial.Serial(port=None,baudrate=115200,timeout=.2)
    device.dtr=False;device.rts=False;device.port=args.port;device.open()
    def command(**body):
        nonlocal ident,pending
        ident+=1;body['id']=ident
        device.write((json.dumps(body,separators=(',',':'))+'\n').encode('ascii'))
        end=time.monotonic()+5
        while time.monotonic()<end:
            pending+=device.read_until(b'\n')
            if not pending.endswith(b'\n'):continue
            raw=pending;pending=b''
            recent.append(raw.decode('utf-8',errors='replace')[:200]);recent[:]=recent[-20:]
            try:r=json.loads(raw)
            except (ValueError,UnicodeDecodeError):continue
            if r.get('type')=='ack' and r.get('id')==ident:
                assert r.get('ok'),r
                return r
        (out/'timeout_rx.json').write_text(json.dumps(recent,indent=2),encoding='utf-8')
        raise TimeoutError(body)
    try:
        time.sleep(1);device.write(b'\n');command(cmd='hello');command(cmd='mode',value='sim')
        for path in sorted(DATA.glob('*.csv')):
            meta,rows=capture(path);events=[];shakes=[]
            # Keep each command below the native USB RX buffer's 256 bytes.
            for i in range(0,len(rows),4):
                samples=[[int(r['sample_ms'])]+[int(r['raw_'+a]) for a in 'xyz'] for r in rows[i:i+4]]
                ack=command(cmd='replay',reset=i==0,samples=samples)
                events.extend(ack['tap_events']);shakes.extend(ack['events'])
            prototype=VectorTap()
            for r in rows:prototype.sample([r['cal_'+a] for a in 'xyz'],r['sample_ms'])
            first=rows[0]['sample_ms']
            old=[(r['sample_ms'],r.get('tap_started_ms',r['sample_ms'])) for r in rows if r['tap']]
            old_pairs=pairs(old);new_pairs=pairs(events)
            entry=dict(file=path.name,id=meta['id'],note=meta['note'],
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),samples=len(rows),
                old_taps=len(old),old_pairs=len(old_pairs),new_taps=len(events),new_pairs=len(new_pairs),
                taps=[[(a-first)/1000,(b-first)/1000] for a,b in events],
                shakes=[(t-first)/1000 for t in shakes],
                prototype_matches=events==[list(e) for e in prototype.events])
            result.append(entry)
            print(meta['id'][9:15],'tap',len(old),'->',len(events),'pairs',len(old_pairs),'->',len(new_pairs),
                  'shake',len(shakes),'prototype_match',entry['prototype_matches'],flush=True)
        negative=('201107','201223','201437','201508','201541','201635','212032')
        for r in result:
            short=r['id'][9:15]
            if short in negative:assert r['new_taps']==0,r
            if short in ('200141','200231','200308','200416','200702','200741','201413'):
                assert r['new_pairs']==0,r
            if short in ('210301','210411','210449','210508','212410'):
                assert r['new_pairs']>r['old_pairs'],r
            if short not in ('201541','201635','212410'):assert not r['shakes'],r
            if short=='212410':
                assert all(8.2<=t<=9.3 for t in r['shakes']),r
                assert all(not 8.2<=t<=9.3 for t,_ in r['taps']),r
            if short in ('201541','201635'):assert r['shakes'],r
        print('PASS: vector tap regression gates on actual MCU',flush=True)
    finally:
        device.close()
        artifact=dict(results=result,source_headers={str(path.relative_to(REPO)):hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [REPO/'firmware/src/lab/TapDetector.h',REPO/'firmware/src/lab/ShakeDetector.h']})
        (out/'mcu_replay.json').write_text(json.dumps(artifact,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
