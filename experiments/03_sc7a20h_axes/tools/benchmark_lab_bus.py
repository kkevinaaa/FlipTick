"""Shared-bus hardware comparison using firmware's lab_bus_bench environment.

No wiring changes. Sensor is physically sampled while simulated poses drive OLED
animations. Trace timestamps describe actual physical reads, not HTTP polling.
"""
import argparse
import json
import statistics
import threading
import time
import urllib.request
from pathlib import Path
import serial


class Link:
    def __init__(self, port, output):
        self.device = serial.Serial(port=None, baudrate=115200, timeout=.1, write_timeout=1)
        self.device.dtr = self.device.rts = False
        self.device.port = port
        self.device.open()
        self.records = []
        self.ident = 0
        self.running = True
        self.stream = (output / 'wire.jsonl').open('a', encoding='utf-8')
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        while self.running:
            line = self.device.readline()
            try:
                packet = json.loads(line)
            except (ValueError, UnicodeDecodeError):
                continue
            packet['_host'] = time.monotonic()
            self.records.append(packet)
            self.stream.write(json.dumps(packet, separators=(',', ':')) + '\n')

    def command(self, **values):
        self.ident += 1
        values['id'] = self.ident
        start = time.monotonic()
        self.device.write((json.dumps(values, separators=(',', ':')) + '\n').encode())
        while time.monotonic() - start < 3:
            for packet in reversed(self.records[-100:]):
                if packet.get('type') == 'ack' and packet.get('id') == self.ident:
                    if not packet['ok']:
                        raise RuntimeError(packet)
                    return packet, time.monotonic() - start
            time.sleep(.003)
        raise TimeoutError(values)

    def state(self, predicate=lambda s: True, timeout=8):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for packet in reversed(self.records[-100:]):
                if packet.get('type') == 'state':
                    if time.monotonic() - packet['_host'] < .5 and predicate(packet):
                        return packet
                    break
            time.sleep(.02)
        raise TimeoutError('state')

    def close(self):
        self.running = False
        self.thread.join(2)
        self.device.close()
        self.stream.close()


def phase(link, label, bus, hz, partial, vector, seconds=14):
    ack, _ = link.command(cmd='bench', bus_hz=bus, partial=partial)
    assert ack['bus_hz'] == bus, ack
    link.command(cmd='rates', oled=hz, mirror=2, screen_off_seconds=60)
    link.command(cmd='mode', value='sim')
    link.state(lambda s: s['state'] == 'Clock')
    link.command(cmd='vector', value=vector)
    link.state(lambda s: s['state'] == 'Countdown')
    time.sleep(1.1)
    first = link.state()
    start = time.monotonic()
    acks = []
    while time.monotonic() - start < seconds:
        _, latency = link.command(cmd='hello')
        acks.append(latency)
        time.sleep(.47)
    last = link.state()
    assert last['state'] == 'Countdown' and last['display_on'], last
    packets = [p for p in link.records if first['_host'] <= p['_host'] <= last['_host']]
    motion = [p for p in packets if p['type'] == 'motion']
    states = [p for p in packets if p['type'] == 'state']
    times = sorted(set(t for p in motion for t in p.get('sample_times', [])))
    assert len(times) > 50, 'bad trace'
    listed = sum(t > motion[0]['sample_times'][-1] for t in times)
    assert listed == motion[-1]['physical_seq']-motion[0]['physical_seq'], 'trace lost/coalesced'
    times = [t for t in times if t > motion[0]['sample_times'][-1]]
    gaps = [b-a for a,b in zip(times,times[1:])]
    elapsed = (last['ms'] - first['ms']) / 1000
    frames = last['oled_frames_total'] - first['oled_frames_total']
    write_ms = last['oled_write_total_ms'] - first['oled_write_total_ms']
    byte_count = last['oled_payload_total_bytes'] - first['oled_payload_total_bytes']
    result = dict(label=label, bus_hz=bus, requested_hz=hz, partial=partial,
                  rotation=last['rotation'], seconds=elapsed, frames_hz=frames/elapsed,
                  sensor_hz=1000/statistics.mean(gaps), gap_median_ms=statistics.median(gaps),
                  gap_p95_ms=sorted(gaps)[int(.95*(len(gaps)-1))], gap_max_ms=max(gaps),
                  gaps_over_30ms=sum(g>30 for g in gaps), sample_times=times,
                  write_ms_per_frame=write_ms/frames, display_busy_pct=write_ms/(elapsed*10),
                  payload_bytes_per_frame=byte_count/frames,
                  i2c_errors=last['i2c_errors']-first['i2c_errors'],
                  max_ack_ms=max(acks)*1000, max_queue=max(p['tx_pending_bytes'] for p in states),
                  motion_hz=(len(motion)-1)*1000/(motion[-1]['ms']-motion[0]['ms']),
                  coalesced_delta=last['tx_dropped']-first['tx_dropped'])
    assert result['i2c_errors']==0 and max(acks)<1, result
    print(json.dumps({k:v for k,v in result.items() if k!='sample_times'}), flush=True)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',default='COM7')
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--snapshot',action='store_true')
    parser.add_argument('--selected',action='store_true',help='Repeat partial 12/15 Hz in portrait and landscape')
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    try:
        req=urllib.request.Request('http://localhost:8767/api/disconnect',data=b'{}',headers={'Content-Type':'application/json'})
        urllib.request.urlopen(req,timeout=3).close()
    except OSError:
        pass
    link=Link(args.port,args.out)
    results=[]
    try:
        initial=link.state()
        if args.snapshot:
            (args.out/'initial.json').write_text(json.dumps(initial,indent=2),encoding='utf-8')
            print(json.dumps(initial));return
        original=json.loads((args.out/'initial.json').read_text(encoding='utf-8'))
        try:
            if args.selected:
                conditions=[(400000,12,True,[0,-1,0]),(400000,15,True,[-1,0,0]),(400000,15,True,[1,0,0])]
            else:
                conditions=[(100000,5,False,[1,0,0])]+[(400000,h,False,[1,0,0]) for h in (5,10,12,15)]+[(400000,h,True,[1,0,0]) for h in (12,15)]
            for bus,hz,partial,vector in conditions:
                label=f'{bus}_{hz}_{"partial" if partial else "full"}_{vector}'
                results.append(phase(link,label,bus,hz,partial,vector,11 if vector==[-1,0,0] else 14))
                (args.out/('repeat.json' if args.selected else 'results.json')).write_text(json.dumps(results,indent=2),encoding='utf-8')
        finally:
            link.command(cmd='rates',oled=original['oled_hz'],mirror=original['mirror_hz'],
                         screen_off_seconds=original['screen_off_seconds'],tap_threshold_mg=original['tap_threshold_mg'],
                         activity_sensitivity=original['activity_sensitivity'])
            link.command(cmd='mode',value=original['mode'])
            link.command(cmd='clock',epoch=int(time.time()))
    finally:
        link.close()


if __name__=='__main__':main()
