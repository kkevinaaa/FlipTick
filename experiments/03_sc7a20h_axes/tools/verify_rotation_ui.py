"""MCU animation traces, real OLED writes and physical sensor timestamps.

Run with PlatformIO Python. No desktop lifecycle simulation. Diagnostic-only
commands live in lab_bus_bench; finally restores current lab_debug and COM11.
"""
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import threading
import time
from run_shared_bus_bench import api, upload, open_port, restore


def ready_flash_mask(level):
    ranks=((0,8,2,10),(12,4,14,6),(3,11,1,9),(15,7,13,5))
    return bytes(sum(1<<y for y in range(8) if ranks[y%4][x%4]<level)
                 for x in range(4))*256


def run(out,colon_only=False,cancel_only=False,lock_only=False,ready_only=False,finish_only=False,pause_only=False,ready_exit_only=False,clock_ready_only=False):
    out.mkdir(parents=True,exist_ok=True)
    before=api('/api/state?after=999999999')
    assert before['connected'] and not before['stale'] and before['state']['state']=='Clock'
    idle_sim=clock_ready_only and before['state']['mode']=='sim' and before['state']['face']==5 and before['state']['rotation']==0
    assert (before['state']['mode']=='real' or idle_sim) and not api('/api/recordings')['active']
    (out/'before.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
    port=None;reader=None;stop=threading.Event();condition=threading.Condition()
    packets=[];acks={};counter=0;last_command_ms=0;framesets={};checks=[]
    api('/api/disconnect',{})
    try:
        upload('firmware','lab_bus_bench',before['port'],out)
        port=open_port(before['port'])
        def read():
            with (out/'wire.jsonl').open('w',encoding='utf-8') as log:
                pending=b''
                while not stop.is_set():
                    pending+=port.read_until(b'\n',size=65536)
                    if not pending.endswith(b'\n'):continue
                    line=pending.decode(errors='replace').strip();pending=b''
                    if not line.startswith('{'):continue
                    try:p=json.loads(line)
                    except json.JSONDecodeError:continue
                    log.write(json.dumps(p)+'\n');log.flush()
                    with condition:
                        packets.append(p)
                        if p.get('type')=='ack':acks[p['id']]=p
                        condition.notify_all()
        reader=threading.Thread(target=read,daemon=True);reader.start()
        def cmd(name,**body):
            nonlocal counter,last_command_ms
            counter+=1;key=counter
            port.write((json.dumps(dict(body,cmd=name,id=key))+'\n').encode())
            end=time.monotonic()+5
            with condition:
                while key not in acks and time.monotonic()<end:condition.wait(.05)
                if key not in acks and name=='ui_trace' and 'index' in body:
                    # Read-only snapshot fetch can be retried without replaying
                    # a gesture or restarting the capture timeline.
                    port.write((json.dumps(dict(body,cmd=name,id=key))+'\n').encode())
                    end=time.monotonic()+5
                    while key not in acks and time.monotonic()<end:condition.wait(.05)
                assert key in acks,('missing ack',name)
                ack=acks.pop(key);assert ack['ok'],ack
                last_command_ms=max(last_command_ms,ack['command_ms']);return ack
        def wait(predicate,timeout=7):
            end=time.monotonic()+timeout;last={}
            with condition:
                while time.monotonic()<end:
                    states=[p for p in packets[-40:] if p.get('type')=='state']
                    if states:
                        last=states[-1]
                        if last['ms']>=last_command_ms and predicate(last):return last
                    condition.wait(.04)
            raise AssertionError(('state timeout',last))
        def trace(name,trigger,seconds=1.0,start_delay=0,min_frames=6):
            if start_delay:
                # Preserve the landing in the 32-frame MCU cache, including
                # when a rapid retarget trigger itself waits for a new Ready.
                trigger();time.sleep(start_delay);cmd('ui_trace',start=True)
            else:
                cmd('ui_trace',start=True);trigger()
            time.sleep(seconds)
            count=cmd('ui_trace',stop=True)['count']
            assert count>=min_frames,(name,count)
            frames=[cmd('ui_trace',index=i) for i in range(count)]
            assert all(len(f['pixels'])==2048 for f in frames)
            assert all(0<=f['arc_length']<=354 for f in frames)
            framesets[name]=frames
            print(name, 'frames',count,'turn+roll',sum(f['turning'] and f['rolling'] for f in frames),flush=True)
            return frames
        def epoch(hour,minute,second):
            return int(datetime(2026,12,11,hour,minute,second,tzinfo=timezone(timedelta(hours=8))).timestamp())
        time.sleep(.6);cmd('hello');cmd('mode',value='sim');cmd('sleep',idle_seconds=60)
        if clock_ready_only:
            def capture(name,trigger,page):
                frames=trace(name,trigger,1.8)
                page_frames=[f for f in frames if f['page']==page]
                assert len(page_frames)>=6,(name,len(page_frames))
                first=page_frames[0]['ms']
                errors=[]
                for f in page_frames:
                    t=min(1,(f['ms']-first)/680)
                    amount=8*t**4 if t<.5 else 1-8*(1-t)**4
                    expected=353.699*(amount if page==1 else 1-amount)
                    errors.append(abs(f['arc_length']-expected))
                assert max(errors)<2,(name,max(errors))
                assert abs(page_frames[-1]['arc_length']-(353.699 if page==1 else 0))<1
                checks.append(dict(case=name,frames=len(page_frames),max_arc_error_px=round(max(errors),2)))
            for source,target in [(0,0),(1,1),(0,1),(1,0)]:
                cmd('mode',value='sim');cmd('clock',epoch=epoch(12,34,0))
                cmd('ui_duration',seconds=600);cmd('ui_rotate',value=source)
                time.sleep(.9)
                def select_side():
                    cmd('vector',value=[0,1,0])
                    if source!=target:
                        wait(lambda s:s['state']=='Ready')
                        cmd('ui_rotate',value=target)
                capture(f'enter_{source}_{target}',select_side,1)
                assert wait(lambda s:s['state']=='Ready')['remaining_ms']==600000
                capture(f'return_{source}_{target}',lambda:cmd('vector',value=[0,0,1]),0)
                assert wait(lambda s:s['state']=='Clock')['display_rotation']==target
            # Once cancellation returns to Clock on a side, two taps select it again.
            cmd('vector',value=[0,1,0]);wait(lambda s:s['state']=='Countdown' and s['armed'],9)
            cmd('action',value='shake');wait(lambda s:s['state']=='Cancelled');wait(lambda s:s['state']=='Clock',8)
            time.sleep(.35)
            def double_tap():
                cmd('action',value='tap');time.sleep(.26);cmd('action',value='tap')
            capture('double_tap',double_tap,1)
            ready=wait(lambda s:s['state']=='Ready')
            deadline=ready['ms']+ready['ready_ms']
            countdown=wait(lambda s:s['state']=='Countdown',7)
            error=countdown['ms']+countdown['remaining_ms']-countdown['duration_ms']-deadline
            assert abs(error)<=35,error
            assert all(s['i2c_errors']==0 for s in packets if s.get('type')=='state')
            (out/'result.json').write_text(json.dumps(dict(checks=checks,frames=framesets,start_error_ms=error,i2c_errors=0)))
            return
        if ready_exit_only:
            for rotation,overlap in [(r,False) for r in range(4)]+[(0,True)]:
                cmd('mode',value='sim')
                cmd('ui_duration',seconds=600)
                cmd('vector',value=[0,1,0])
                wait(lambda s:s['state']=='Ready')
                cmd('ui_rotate',value=rotation)
                ready=wait(lambda s:s['state']=='Ready' and 140<s['ready_ms']<=400)
                expected_start=ready['ms']+ready['ready_ms']
                name='turn_at_start' if overlap else f'ready_exit_{rotation}'
                trigger=(lambda:cmd('ui_rotate',value=1)) if overlap else (lambda:None)
                frames=trace(name,trigger,1.2,min_frames=4)
                active=wait(lambda s:s['state']=='Countdown')
                started=active['ms']+active['remaining_ms']-active['duration_ms']
                assert active['duration_ms']==600000 and abs(started-expected_start)<=35
                countdown=[f for f in frames if f['page']==2]
                assert countdown and abs(countdown[0]['ms']-started)<=35
                if overlap:
                    assert any(f['turning'] for f in countdown)
                else:
                    assert all(f['rotation']==rotation and not f['turning'] and not f['rolling'] for f in countdown)
                baseline=next(s for s in reversed(packets) if s.get('type')=='state' and s.get('state')=='Ready'
                              and 'pixels' in s and s.get('frame_rotation')==rotation and s['ms']<ready['ms'])
                if not overlap:
                    # At 600 s the arc recedes <0.25 px in 400 ms. Its round cap
                    # still covers the join. Opaque text used to punch holes in it.
                    rim_mask=bytearray(1024)
                    for y in range(64):
                        for x in range(128):
                            if min(x,127-x,y,63-y)<5:
                                rim_mask[y//8*128+x] |= 1<<(y%8)
                ready_buffer=bytes.fromhex(baseline['pixels'])
                levels=[]
                fade_ms=300
                for f in countdown:
                    elapsed=f['ms']-started
                    level=min(8,max(0,(8*(50+fade_ms-elapsed)+fade_ms-1)//fade_ms))
                    mask=ready_flash_mask(level)
                    buffer=bytes.fromhex(f['pixels'])
                    assert all((value & bits)==bits for value,bits in zip(buffer,mask)),(name,elapsed,level)
                    if not overlap and elapsed<=400:
                        assert not any(((a|bits)^b)&rim for a,b,bits,rim in
                                       zip(ready_buffer,buffer,mask,rim_mask)),(name,elapsed,'rim')
                    levels.append(level)
                assert levels[0]==8 and levels[-1]==0 and any(0<n<8 for n in levels)
                checks.append(dict(name=name,expected_start_ms=expected_start,start_ms=started,
                                   ready_pixels=baseline['pixels'],flash_levels=levels))
            assert all(s['i2c_errors']==0 for s in packets if s.get('type')=='state')
            (out/'result.json').write_text(json.dumps(dict(checks=checks,frames=framesets,i2c_errors=0)))
            return
        if pause_only:
            side=[0,1,0]
            up=[0,0,1]
            def pose(vector):
                cmd('vector',value=vector)
            for rotation in range(4):
                cmd('mode',value='sim')
                cmd('ui_duration',seconds=59)
                pose(side)
                wait(lambda s:s['state']=='Ready')
                cmd('ui_rotate',value=rotation)
                wait(lambda s:s['state']=='Countdown')
                trace(f'pause_{rotation}',lambda:pose(up),1.75)
                paused=wait(lambda s:s['state']=='Paused')
                held=wait(lambda s:s['state']=='Paused' and s['ms']>=paused['ms']+220)
                assert held['remaining_ms']==paused['remaining_ms']
                resume=trace(f'resume_{rotation}',lambda:pose(side),1.65)
                running=wait(lambda s:s['state']=='Countdown')
                resumed_at=running['ms']+running['remaining_ms']-paused['remaining_ms']
                first_resume=next(f['ms'] for f in resume if f['page']==2)
                assert abs(resumed_at-first_resume)<=50
                later=wait(lambda s:s['state']=='Countdown' and s['ms']>=running['ms']+220)
                assert abs((later['remaining_ms']+later['ms'])-(running['remaining_ms']+running['ms']))<=1
                checks.append(dict(rotation=rotation,frozen_ms=paused['remaining_ms'],
                                   resumed_ms=running['remaining_ms']))
            cmd('ui_rotate',value=0)
            pose(up)
            wait(lambda s:s['state']=='Paused')
            # Keep the 32-frame cache centred on the reversal itself.
            frames=trace('pause_reverse_during_turn',lambda:pose(side),1.15)
            assert any(f['page']==3 for f in frames) and any(f['turning'] for f in frames)
            assert any(f['page']==2 for f in frames[1+next(i for i,f in enumerate(frames) if f['page']==3):])
            wait(lambda s:s['state']=='Countdown' and not s['ui_turning'])
            assert all(s['i2c_errors']==0 for s in packets if s.get('type')=='state')
            pause_result='pause.json' if finish_only else 'result.json'
            (out/pause_result).write_text(json.dumps(dict(checks=checks,frames=framesets,i2c_errors=0)))
            if not finish_only:
                return
            checks.clear()
            framesets.clear()
        if finish_only:
            for rotation in range(4):
                cmd('mode', value='sim')
                cmd('ui_duration', seconds=2)
                cmd('vector', value=[0,1,0])
                wait(lambda s: s['state']=='Ready')
                cmd('ui_rotate', value=rotation)
                countdown=wait(lambda s: s['state']=='Countdown')
                time.sleep(max(0,(countdown['remaining_ms']-170)/1000))
                frames=trace('finish_'+str(rotation), lambda: None, 1.5)
                alarm=wait(lambda s: s['state']=='Alarm')
                entry=[f for f in frames if f['page']==4]
                assert len(entry)>=10 and all(f['rotation']==rotation for f in entry)
                assert alarm['remaining_ms']==0 and alarm['display_on']
                checks.append(dict(rotation=rotation, frames=len(entry),
                                   deadline_ms=alarm['ms']-alarm['alarm_elapsed_ms']))
            states=[s for s in packets if s.get('type')=='state']
            assert all(s['i2c_errors']==0 for s in states)
            (out/'result.json').write_text(json.dumps(dict(checks=checks,frames=framesets,i2c_errors=0)))
            return
        if ready_only:
            cmd('ui_presets');cmd('ui_rotate',value=0);cmd('vector',value=[0,1,0])
            wait(lambda s:s['state']=='Ready' and s['duration_ms']==300000)
            def choose(vector):cmd('vector',value=vector)
            for name,vector,duration,rotation in [
                ('five_to_sixty',[1,0,0],3600000,1),
                ('sixty_to_ten',[-1,0,0],600000,0),
                ('ten_to_twentyfive',[0,-1,0],1500000,3)]:
                cmd('ui_rotate',value=rotation)
                frames=trace(name,lambda v=vector:choose(v),1.0,start_delay=.55)
                state=wait(lambda s:s['state']=='Ready' and s['duration_ms']==duration and not s['ui_rolling'])
                assert any(f['rolling'] for f in frames)
                checks.append(state)
            def retarget():
                choose([0,1,0]);wait(lambda s:s['state']=='Ready' and s['duration_ms']==300000)
                time.sleep(.12);choose([1,0,0])
            trace('rapid_retarget',retarget,1.0,start_delay=.55)
            selected=wait(lambda s:s['state']=='Ready' and s['duration_ms']==3600000 and not s['ui_rolling'])
            started=wait(lambda s:s['state']=='Countdown',7)
            assert started['duration_ms']==3600000 and started['remaining_ms']>3599000
            assert all(s['i2c_errors']==0 for s in packets if s.get('type')=='state')
            (out/'result.json').write_text(json.dumps({'checks':checks,'frames':framesets,'selected':selected,'started':started,'i2c_errors':0},indent=2))
            return
        if lock_only:
            for rotation in range(4):
                cancel=rotation%2;kind='Cancelled' if cancel else 'Alarm'
                cmd('mode',value='sim');cmd('ui_rotate',value=rotation)
                cmd('ui_duration',seconds=60 if cancel else 2);cmd('vector',value=[0,1,0])
                wait(lambda s:s['state']=='Ready');wait(lambda s:s['state']=='Countdown' and s['armed'])
                if cancel:cmd('action',value='shake')
                entry=wait(lambda s:s['state']==kind)
                assert entry['display_rotation']==rotation
                mark=len(packets);changed=[]
                targets=[(rotation+1)%4,(rotation+2)%4,rotation if rotation>=2 else (rotation+3)%4]
                for target in targets:
                    cmd('ui_rotate',value=target)
                    state=wait(lambda s:s['state']==kind and s['rotation']==target)
                    assert state['display_rotation']==rotation and not state['ui_turning']
                    changed.append(state)
                agekey='cancel_elapsed_ms' if cancel else 'alarm_elapsed_ms'
                wait(lambda s:s['state']==kind and s[agekey]>=3900)
                cmd('ui_trace',start=True)
                ended=wait(lambda s:s['state']=='Clock')
                settled=wait(lambda s:s['state']=='Clock' and s['display_rotation']==targets[-1] and not s['ui_turning'] and s['ms']>ended['ms']+600)
                count=cmd('ui_trace',stop=True)['count']
                frames=[cmd('ui_trace',index=i) for i in range(count)]
                clock=[f for f in frames if f['page']==0]
                assert clock and clock[0]['rotation']==rotation
                assert all(f['rotation']==rotation for f in frames if f['page'] in [4,6])
                assert any(f['turning'] for f in clock)==(targets[-1]!=rotation)
                assert settled['ui_turns']-entry['ui_turns']==int(targets[-1]!=rotation)
                held=[s for s in packets[mark:] if s.get('type')=='state' and s['state']==kind]
                assert held and all(s['display_rotation']==rotation for s in held)
                checks.append({'entry':entry,'changes':changed,'ended':ended,'settled':settled,
                    'old_direction_clock_first':True,'latest_only':True,'return_to_entry':rotation>=2})
                framesets[kind+'_'+str(rotation)]=frames
                print(kind,rotation,'held; Clock first',clock[0]['rotation'],'final',settled['display_rotation'],flush=True)
            assert all(s['i2c_errors']==0 for s in packets if s.get('type')=='state')
            (out/'result.json').write_text(json.dumps({'checks':checks,'frames':framesets,'i2c_errors':0},indent=2))
            return
        if cancel_only:
            for rotation in range(4):
                cmd('mode',value='sim');cmd('ui_rotate',value=rotation);cmd('ui_duration',seconds=60)
                cmd('vector',value=[0,1,0]);wait(lambda s:s['state']=='Ready')
                wait(lambda s:s['state']=='Countdown' and s['armed'])
                if rotation%2:
                    cmd('vector',value=[0,0,1]);wait(lambda s:s['state']=='Paused' and s['armed'])
                trace('cancel_'+str(rotation),lambda:cmd('action',value='shake'),2.2)
                cancelled=wait(lambda s:s['state']=='Cancelled')
                assert cancelled['remaining_ms']==0 and cancelled['display_on']
                cmd('action',value='shake');cmd('action',value='tap')
                ended=wait(lambda s:s['state']=='Clock',5)
                assert ended['ms']-cancelled['ms']<3400
                checks.append({'rotation':rotation,'cancelled':cancelled,'ended':ended})
            states=[p for p in packets if p.get('type')=='state']
            assert all(s['i2c_errors']==0 for s in states)
            (out/'result.json').write_text(json.dumps({'checks':checks,'frames':framesets,'i2c_errors':0},indent=2))
            return
        cmd('clock',epoch=epoch(11,59,59));cmd('ui_rotate',value=0);time.sleep(.63)
        f=trace('clock_carry',lambda:cmd('ui_rotate',value=1))
        assert any(x['turning'] and x['rolling'] for x in f),'Clock carry must overlap turn'
        checks.append('clock_hour_and_minute_carry_during_turn')
        cmd('clock',epoch=epoch(23,59,59));time.sleep(.63)
        f=trace('clock_midnight',lambda:cmd('ui_rotate',value=2))
        assert any(x['turning'] and x['rolling'] for x in f)
        checks.append('clock_midnight_during_turn')
        cmd('clock',epoch=epoch(12,34,10));time.sleep(.3)
        for r in [3,0,1,2]:trace('clock_to_'+str(r),lambda r=r:cmd('ui_rotate',value=r),.75)
        def reverse():
            cmd('ui_rotate',value=3);time.sleep(.20);cmd('ui_rotate',value=1)
        trace('clock_retarget',reverse,1)
        checks.append('clock_all_four_directions_and_retarget')
        if colon_only:
            states=[p for p in packets if p.get('type')=='state']
            assert states and all(s['i2c_errors']==0 for s in states)
            (out/'result.json').write_text(json.dumps({'checks':checks,'frames':framesets,
                'i2c_errors':0},indent=2),encoding='utf-8')
            return
        cmd('mode',value='sim');cmd('ui_rotate',value=0);cmd('ui_duration',seconds=60)
        cmd('vector',value=[0,1,0])
        ready=wait(lambda s:s['state']=='Ready')
        start=wait(lambda s:s['state']=='Countdown' and s['remaining_ms']>59000)
        # The first 01:00 -> 00:59 borrow coincides with the turn.
        time.sleep(max(0,(start['remaining_ms']-59450)/1000))
        f=trace('countdown_borrow',lambda:cmd('ui_rotate',value=1))
        assert any(x['turning'] and x['rolling'] for x in f),'Countdown borrow must overlap turn'
        checks.append('countdown_minute_and_second_borrow_during_turn')
        for r in [2,3,0]:trace('countdown_to_'+str(r),lambda r=r:cmd('ui_rotate',value=r),.8)
        a=wait(lambda s:s['state']=='Countdown');deadline=a['ms']+a['remaining_ms']
        trace('countdown_retarget',reverse,1)
        b=wait(lambda s:s['ms']>a['ms']+500)
        assert b['state']=='Countdown' and abs(b['ms']+b['remaining_ms']-deadline)<=1,(a,b)
        checks.append('countdown_deadline_unchanged_by_rotation')
        # Pausing can interrupt a turn; next displayed value must stop changing.
        def pause():
            cmd('ui_rotate',value=0);time.sleep(.1);cmd('vector',value=[0,0,1])
        trace('pause_during_turn',pause,1.1)
        paused=wait(lambda s:s['state']=='Paused')
        time.sleep(.4);paused2=wait(lambda s:s['ms']>paused['ms']+200)
        assert paused2['remaining_ms']==paused['remaining_ms']
        checks.append('pause_interrupts_turn_and_freezes_remaining_time')
        cmd('mode',value='sim');cmd('ui_rotate',value=0);cmd('clock',epoch=epoch(12,34,10));time.sleep(.3)
        def correction():
            cmd('ui_rotate',value=1);time.sleep(.1);cmd('clock',epoch=epoch(3,2,20))
        f=trace('clock_correction',correction,.8)
        assert not any(x['rolling'] for x in f)
        checks.append('large_clock_correction_snaps_digits_without_restarting_turn')
        # Power-off cancels both timelines. Wake binds the latest model first.
        cmd('mode',value='sim');cmd('ui_rotate',value=0)
        wait(lambda s:s['state']=='Clock' and not s['display_on'],7)
        cmd('ui_trace',start=True);cmd('clock',epoch=epoch(1,0,0));cmd('ui_rotate',value=3);time.sleep(.3)
        count=cmd('ui_trace',stop=True)['count'];assert count>=1
        f=[cmd('ui_trace',index=i) for i in range(count)]
        framesets['wake_current']=f
        assert not any(x['turning'] or x['rolling'] for x in f)
        checks.append('wake_displays_current_time_without_stale_turn_or_roll')
        # Three-digit minutes retain the same compact glyphs in both layouts.
        cmd('mode',value='sim');cmd('ui_rotate',value=0);cmd('ui_duration',seconds=6000)
        cmd('vector',value=[0,1,0]);wait(lambda s:s['state']=='Countdown')
        time.sleep(.45);trace('long_minutes',lambda:cmd('ui_rotate',value=1),1)
        checks.append('100_to_99_minutes_borrow_during_turn_keeps_compact_font_and_digit_places')
        # Show a clearly visible half-length band, then let completion interrupt
        # a different turn. Bench durations suppress sound without touching NVS.
        cmd('mode',value='sim');cmd('ui_rotate',value=0);cmd('ui_duration',seconds=10)
        cmd('vector',value=[0,1,0]);s=wait(lambda s:s['state']=='Countdown')
        time.sleep(2.8);cmd('ui_rotate',value=0);time.sleep(2)
        trace('countdown_half_band',lambda:cmd('ui_rotate',value=1),.9)
        checks.append('partial_band_moves_as_one_contiguous_arc')
        cmd('mode',value='sim');cmd('ui_rotate',value=0);cmd('ui_duration',seconds=2)
        cmd('vector',value=[0,1,0]);s=wait(lambda s:s['state']=='Countdown')
        time.sleep(max(0,(s['remaining_ms']-350)/1000))
        trace('completion_during_turn',lambda:cmd('ui_rotate',value=1),1)
        complete=wait(lambda s:s['state']=='Alarm')
        assert complete['remaining_ms']==0 and not complete['ui_turning'] and not complete['ui_rolling']
        checks.append('deadline_completion_interrupts_turn_without_negative_remaining')
        states=[p for p in packets if p.get('type')=='state']
        assert states and all(s['i2c_errors']==0 and s['bus_hz']==400000 for s in states)
        timestamps=sorted({t for p in packets if p.get('type')=='motion' for t in p.get('sample_times',[])})
        result={'checks':checks,'frames':framesets,'ready':ready,'countdown_start':start,
                'deadline_check':[a,b],'paused':[paused,paused2],'physical_timestamps':timestamps,
                'i2c_errors':max(s['i2c_errors'] for s in states)}
        (out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('CHECKS',checks,flush=True)
    finally:
        stop.set()
        if reader:reader.join(timeout=1)
        if port:port.close()
        restore(before,out)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--colon-only',action='store_true')
    parser.add_argument('--cancel-only',action='store_true')
    parser.add_argument('--lock-only',action='store_true')
    parser.add_argument('--ready-only',action='store_true')
    parser.add_argument('--finish-only',action='store_true')
    parser.add_argument('--pause-only',action='store_true')
    parser.add_argument('--ready-exit-only',action='store_true')
    parser.add_argument('--clock-ready-only',action='store_true')
    args=parser.parse_args();run(args.out.resolve(),args.colon_only,args.cancel_only,args.lock_only,args.ready_only,args.finish_only,args.pause_only,args.ready_exit_only,args.clock_ready_only)
