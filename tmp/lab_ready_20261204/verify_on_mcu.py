import json,time
from pathlib import Path
from urllib.request import Request,urlopen
BASE='http://127.0.0.1:8767'
out=Path('tmp/lab_ready_20261204')
rows=[];checks=[]
def api(path,body=None):
    data=None if body is None else json.dumps(body).encode()
    r=Request(BASE+path,data=data,headers={'Content-Type':'application/json'})
    with urlopen(r,timeout=10) as f:return json.load(f)
def command(**body):return api('/api/command',body)
def state():
    snap=api('/api/state');s=snap.get('state')
    if s:rows.append(s)
    if not snap['connected'] or snap['stale'] or not s:raise RuntimeError('No fresh MCU telemetry')
    return s
def wait(pred,timeout=9):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        s=state()
        if pred(s):return s
        time.sleep(.12)
    raise AssertionError('Condition timeout: '+json.dumps(s))
def ok(label,**data):
    checks.append(dict(test=label,**data));print(json.dumps(checks[-1]),flush=True)
def vector(v):command(cmd='vector',value=v)
try:
    api('/api/connect',{'port':'COM7'})
    # Let the first telemetry packet arrive after the serial hello.
    for _ in range(25):
        snap=api('/api/state')
        if snap.get('state') and not snap['stale']:break
        time.sleep(.2)
    command(cmd='mode',value='sim')
    wait(lambda s:s['mode']=='sim' and s['state']=='Clock')
    vector([1,0,0])
    start=wait(lambda s:s['state']=='Ready')
    before=wait(lambda s:s['state']=='Ready' and s['ready_ms']<2500)
    command(cmd='action',value='tap')
    after=wait(lambda s:s['seq']>before['seq'])
    assert after['state']=='Ready' and after['ready_ms']<=before['ready_ms']+50,(before,after)
    run=wait(lambda s:s['state']=='Countdown')
    assert 4700<=run['ms']-start['ms']<=5500
    assert run['duration_ms']==30000 and run['remaining_ms']>29000
    ok('tap_preserves_ready_deadline',before_ms=before['ready_ms'],after_ms=after['ready_ms'],start_delay_ms=run['ms']-start['ms'])
    vector([0,1,0])
    switched=wait(lambda s:s['state']=='Countdown' and s['face']==1)
    assert switched['duration_ms']==30000 and switched['remaining_ms']<run['remaining_ms']
    vector([0,0,1])
    paused=wait(lambda s:s['state']=='Paused')
    time.sleep(.6);still=state()
    assert still['remaining_ms']==paused['remaining_ms']
    vector([-1,0,0])
    resumed=wait(lambda s:s['state']=='Countdown' and s['face']==2)
    assert resumed['duration_ms']==30000 and paused['remaining_ms']-500<=resumed['remaining_ms']<=paused['remaining_ms']
    ok('side_switch_and_any_face_resume',paused_ms=paused['remaining_ms'],resumed_ms=resumed['remaining_ms'])
    command(cmd='mode',value='sim');wait(lambda s:s['state']=='Clock')
    vector([1,0,0]);wait(lambda s:s['state']=='Ready')
    wait(lambda s:s['state']=='Ready' and s['ready_ms']<1200)
    vector([0,0,0]);time.sleep(2)
    held=state();assert held['state']=='Ready' and held['ready_ms']==0
    vector([1,0,0]);run=wait(lambda s:s['state']=='Countdown',3)
    assert run['remaining_ms']>29000
    ok('unstable_pose_defers_without_shortening_timer',remaining_ms=run['remaining_ms'])
    command(cmd='mode',value='sim');wait(lambda s:s['state']=='Clock')
    vector([1,0,0]);wait(lambda s:s['state']=='Ready')
    wait(lambda s:s['state']=='Ready' and s['ready_ms']<2500)
    vector([0,1,0]);changed=wait(lambda s:s['state']=='Ready' and s['duration_ms']==10000)
    assert changed['ready_ms']>4200
    vector([0,0,1]);wait(lambda s:s['state']=='Clock')
    command(cmd='action',value='tap')
    last=wait(lambda s:s['display_on'])
    assert last['oled_ok'] and last['i2c_errors']==0
    snap=api('/api/state');frame=snap.get('frame')
    assert frame and frame['seq']>0 and any(bytes.fromhex(frame['pixels']))
    (out/'last_frame.json').write_text(json.dumps(frame),encoding='utf-8')
    ok('changing_face_restarts_and_screen_up_cancels',ready_ms=changed['ready_ms'],i2c_errors=last['i2c_errors'],oled_frames=frame['seq'])
finally:
    (out/'telemetry.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    (out/'checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
