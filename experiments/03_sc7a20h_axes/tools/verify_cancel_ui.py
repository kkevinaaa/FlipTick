"""MCU cancellation visual/behavior check; uses real OLED and real sensor reads.
Run after uploading lab_debug, with the serial bridge disconnected.
Restores saved Lab parameters/mode. No physical gesture qualification.
"""
import argparse,json,time
from pathlib import Path
from benchmark_lab_bus import Link

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--port',required=True);ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    original=json.loads((args.out/'initial.json').read_text(encoding='utf-8'))
    link=Link(args.port,args.out);results=[]
    try:
        first=link.state();errors=first['i2c_errors']
        link.command(cmd='rates',oled=15,mirror=5,screen_off_seconds=5)
        for index,(v,rotation,paused) in enumerate([([0,1,0],0,False),([1,0,0],1,True),([0,-1,0],2,True),([-1,0,0],3,False)]):
            link.command(cmd='mode',value='sim')
            link.state(lambda s:s['state']=='Clock')
            link.command(cmd='vector',value=v)
            link.state(lambda s:s['state']=='Countdown' and s['rotation']==rotation)
            if paused:
                link.command(cmd='vector',value=[0,0,1])
                link.state(lambda s:s['state']=='Paused')
            link.command(cmd='action',value='tap');time.sleep(.5)
            link.state(lambda s:s['armed'] and s['display_on'])
            source=link.state();mark=len(link.records)
            link.command(cmd='action',value='shake')
            cancelled=link.state(lambda s:s['state']=='Cancelled')
            assert cancelled['remaining_ms']==0 and cancelled['cancel_from_pause']==paused,cancelled
            started=cancelled['ms']-cancelled['cancel_elapsed_ms']
            # Repeated tap/shake must not restart the presentation or old timer.
            time.sleep(.7);link.command(cmd='action',value='tap')
            time.sleep(.25);link.command(cmd='action',value='tap')
            time.sleep(.25);link.command(cmd='action',value='shake')
            clock=link.state(lambda s:s['state']=='Clock',timeout=7)
            packets=[s for s in link.records[mark:] if s.get('type')=='state']
            showing=[s for s in packets if s['state']=='Cancelled']
            assert showing and all(s['display_on'] and s['oled_frame_valid'] for s in showing)
            assert all(s['ms']-s['cancel_elapsed_ms']==started for s in showing)
            assert 5000<=clock['ms']-started<5300
            assert clock['display_on'] and clock['remaining_ms']==0
            assert all(s['i2c_errors']==errors for s in packets)
            time.sleep(.65);assert link.state()['state']=='Clock'
            (args.out/f'case_{index}.json').write_text(json.dumps({'source':source,'states':packets}),encoding='utf-8')
            active=[s for s in showing if s['cancel_elapsed_ms']<2100]
            results.append(dict(rotation=rotation,paused=paused,return_ms=clock['ms']-started,
                min_sensor_hz=min(s['sample_hz'] for s in active),max_write_ms=max(s['oled_write_ms'] for s in active),
                max_payload=max(s['oled_payload_bytes'] for s in active),errors=clock['i2c_errors']-errors))
            print(results[-1],flush=True)
        # Ready withdrawal remains immediate; no CANCEL presentation.
        link.command(cmd='mode',value='sim');link.command(cmd='vector',value=[0,1,0])
        link.state(lambda s:s['state']=='Ready');mark=len(link.records)
        link.command(cmd='vector',value=[0,0,-1]);link.state(lambda s:s['state']=='Clock')
        assert not any(s.get('state')=='Cancelled' for s in link.records[mark:])
        # Full natural finish still returns to Clock on the original 5s deadline.
        link.command(cmd='vector',value=[0,1,0]);link.state(lambda s:s['state']=='Countdown')
        alarm=link.state(lambda s:s['state']=='Alarm',timeout=12)
        clock=link.state(lambda s:s['state']=='Clock',timeout=7)
        assert 4800<=clock['ms']-alarm['ms']<=5200
        results.append(dict(ready_withdrawal=True,natural_finish_ms=clock['ms']-alarm['ms']))
    finally:
        try:
            link.command(cmd='rates',oled=original['oled_hz'],mirror=original['mirror_hz'],
                screen_off_seconds=original['screen_off_seconds'],tap_threshold_mg=original['tap_threshold_mg'],activity_sensitivity=original['activity_sensitivity'])
            link.command(cmd='mode',value=original['mode']);link.command(cmd='clock',epoch=int(time.time()))
            results.append(dict(restored=True))
        finally:
            link.close();(args.out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')

if __name__=='__main__':main()
