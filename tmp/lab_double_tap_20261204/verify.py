import json, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
out = Path(__file__).parent
rows, checks = [], []
def api(path, body=None):
    req = Request('http://localhost:8767/api/' + path,
                  data=json.dumps(body).encode() if body is not None else None,
                  headers={'Content-Type': 'application/json'})
    try:
        with urlopen(req, timeout=10) as f: return json.load(f)
    except HTTPError as e:
        raise RuntimeError(e.read().decode()) from e
def cmd(**body):
    answer = api('command', body)
    assert answer.get('ok'), answer
    return answer
def state():
    s = api('state')
    assert s['connected'] and not s['stale'], s
    rows.append(s['state'])
    return s['state']
def wait(pred, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = state()
        if pred(s): return s
        time.sleep(.06)
    raise AssertionError(s)
def tap(): cmd(cmd='action', value='tap')
def pair():
    tap(); time.sleep(.25); tap()
def vector(v): cmd(cmd='vector', value=v)
def ok(name, **data):
    checks.append(dict(test=name, **data)); print(json.dumps(checks[-1]), flush=True)
def reset_round():
    cmd(cmd='mode', value='sim')
    wait(lambda s:s['state']=='Clock' and s['mode']=='sim')
    vector([0,1,0])
    return wait(lambda s:s['state']=='Ready')
def finish(): return wait(lambda s:s['state']=='Alarm')
def cancel():
    tap(); cmd(cmd='action',value='settled')
    wait(lambda s:s['armed'])
    cmd(cmd='action',value='shake')
    wait(lambda s:s['state']=='Clock')
try:
    for attempt in range(3):
        try:
            api('connect', {'port':'COM7'})
            break
        except RuntimeError as e:
            print('connect retry:',e,flush=True)
            if attempt==2: raise
            time.sleep(.5)
    time.sleep(.5)
    wait(lambda s:s['sensor_ok'] and s['oled_ok'])
    cmd(cmd='rates', oled=5, mirror=2, screen_off_seconds=5)
    ready = reset_round()
    time.sleep(1); tap()
    run = wait(lambda s:s['state']=='Countdown')
    assert 4700 <= run['ms']-ready['ms'] <= 5400
    alarm = finish()
    tap(); time.sleep(.8); tap(); time.sleep(.8)
    assert state()['state']=='Alarm'
    pair()
    again = wait(lambda s:s['state']=='Ready')
    assert again['duration_ms']==10000 and again['ready_ms']>4200
    time.sleep(1); tap()
    run = wait(lambda s:s['state']=='Countdown')
    assert 4700 <= run['ms']-again['ms'] <= 5400
    assert run['duration_ms']==10000 and run['remaining_ms']>9500
    ok('finish_double_tap_and_ready_deadline', ready_ms=again['ready_ms'], remaining_ms=run['remaining_ms'])

    finish()
    wait(lambda s:s['state']=='Clock' and not s['display_on'])
    tap(); time.sleep(.25)
    s=state(); assert s['state']=='Clock' and s['display_on']
    tap(); wait(lambda s:s['state']=='Ready')
    ok('screen_off_first_tap_wakes_second_restarts')
    cancel(); time.sleep(.7); pair(); time.sleep(.4)
    assert state()['state']=='Clock'
    ok('cancel_clears_repeat')

    reset_round(); alarm=finish()
    wait(lambda s:s['ms'] >= alarm['ms']+4500)
    tap(); time.sleep(.38); tap()
    again=wait(lambda s:s['state']=='Ready')
    ok('pair_across_finish_clock_boundary', ready_ms=again['ready_ms'])

    finish()
    cmd(cmd='rates',oled=1,mirror=2,screen_off_seconds=5)
    # Exercise the real C++ pulse detector through injected acceleration,
    # without action/tap events. Timing is measured by MCU sample cadence.
    time.sleep(.25)
    vector([0,1.4,0]); time.sleep(.04); vector([0,1,0])
    time.sleep(.26)
    vector([0,1.4,0]); time.sleep(.04); vector([0,1,0])
    again=wait(lambda s:s['state']=='Ready',3)
    ok('two_acceleration_pulses_enter_ready', ready_ms=again['ready_ms'])
    finish()
    vector([-1,0,0]); wait(lambda s:s['face']==2)
    wait(lambda s:s['state']=='Clock')
    pair(); time.sleep(.5)
    assert state()['state']=='Clock'
    s=state(); assert s['i2c_errors']==0 and s['oled_frame_valid'],s
    ok('face_change_clears_repeat', i2c_errors=s['i2c_errors'])
finally:
    (out/'telemetry.json').write_text(json.dumps(rows),encoding='utf-8')
    (out/'checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    if api('state')['connected']:
        cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=10)
        cmd(cmd='mode',value='real')
        cmd(cmd='clock',epoch=int(time.time()))
