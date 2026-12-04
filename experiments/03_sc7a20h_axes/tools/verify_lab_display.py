"""Check integrated firmware transitions/rotation and final persisted rates."""
import argparse
import json
import time
from pathlib import Path
from benchmark_lab_bus import Link


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True)
    p.add_argument('--normal',action='store_true');args=p.parse_args()
    link=Link('COM7',args.out);checks=[]
    original=json.loads((args.out/'initial.json').read_text(encoding='utf-8'))
    try:
        initial=link.state()
        assert initial['bus_hz']==400000 and initial['i2c_errors']==0,initial
        if not args.normal:assert initial['oled_hz']==15,initial
        link.command(cmd='rates',oled=15,mirror=2,screen_off_seconds=60,
                     tap_threshold_mg=original['tap_threshold_mg'],activity_sensitivity=original['activity_sensitivity'])
        vectors=[([1,0,0],1)] if args.normal else [([1,0,0],1),([-1,0,0],3),([0,-1,0],2),([0,1,0],0)]
        for vector,rotation in vectors:
            link.command(cmd='mode',value='sim');link.state(lambda s:s['state']=='Clock')
            link.command(cmd='vector',value=vector)
            ready=link.state(lambda s:s['state']=='Ready' and s['rotation']==rotation and 'pixels' in s)
            assert ready['display_on'] and ready['oled_frame_valid'] and len(ready['pixels'])==2048
            countdown=link.state(lambda s:s['state']=='Countdown' and 'pixels' in s)
            assert countdown['rotation']==rotation and countdown['oled_frame_valid']
            if args.normal:assert countdown['duration_ms']>=300000 and not countdown['short_timers']
            checks.append(dict(rotation=rotation,ready_ms=ready['ms'],countdown_ms=countdown['ms'],duration_ms=countdown['duration_ms']))
            time.sleep(1.2)
        if not args.normal:
            alarm=link.state(lambda s:s['state']=='Alarm' and 'pixels' in s,timeout=12)
            assert alarm['display_on'] and alarm['oled_frame_valid']
            clock=link.state(lambda s:s['state']=='Clock' and 'pixels' in s,timeout=7)
            assert clock['display_on'] and clock['oled_frame_valid']
            checks.append(dict(completion_ms=clock['ms']-alarm['ms'],clock_lit=clock['display_on']))
        else:
            time.sleep(3)
        assert link.state()['i2c_errors']==0
    finally:
        try:
            link.command(cmd='rates',oled=15,mirror=original['mirror_hz'],screen_off_seconds=original['screen_off_seconds'],
                         tap_threshold_mg=original['tap_threshold_mg'],activity_sensitivity=original['activity_sensitivity'])
            link.command(cmd='mode',value='real');link.command(cmd='clock',epoch=int(time.time()))
            time.sleep(2)
            final=link.state()
            checks.append(dict(final={k:final[k] for k in ('mode','oled_hz','mirror_hz','bus_hz','sample_hz','i2c_errors','bound_up','bound_reading','screen_off_seconds','tap_threshold_mg','activity_sensitivity','parameters_saved')}))
        finally:link.close()
    (args.out/('verify_normal.json' if args.normal else 'verify_final.json')).write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps(checks,indent=2),flush=True)


if __name__=='__main__':main()
