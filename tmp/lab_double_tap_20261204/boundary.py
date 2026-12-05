from pathlib import Path
# Reuse the HTTP/check helpers, without running the full scenario again.
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
try:
    cmd(cmd='rates',oled=1,mirror=2,screen_off_seconds=10)
    reset_round(); alarm=finish()
    vector([0,1.4,0]); time.sleep(.3); vector([0,1,0])
    time.sleep(.3)
    vector([0,1.4,0]); time.sleep(.04); vector([0,1,0])
    time.sleep(.2)
    assert state()['state']=='Alarm'
    ok('long_acceleration_not_counted_as_tap')
    before=wait(lambda s:s['ms']>=alarm['ms']+4700)
    assert before['state']=='Alarm',before
    tap()
    clock=wait(lambda s:s['state']=='Clock',1)
    tap()
    ready=wait(lambda s:s['state']=='Ready',1)
    assert ready['duration_ms']==10000
    ok('observed_alarm_then_clock_between_two_taps', alarm_ms=before['ms'],clock_ms=clock['ms'],ready_ms=ready['ms'])
finally:
    (out/'boundary_telemetry.json').write_text(json.dumps(rows),encoding='utf-8')
    (out/'boundary_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=10)
    cmd(cmd='mode',value='real')
    cmd(cmd='clock',epoch=int(time.time()))
