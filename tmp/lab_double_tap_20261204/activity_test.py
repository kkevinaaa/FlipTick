from pathlib import Path
import subprocess
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
def connect():
 for attempt in range(3):
  try:api('connect',{'port':'COM7'});time.sleep(.5);return
  except RuntimeError:
   if attempt==2:raise
   time.sleep(.5)
connect();initial=state();assert initial['tap_threshold_mg']==370
try:
 for value in [49,151,100.5]:
  try:api('command',dict(cmd='rates',oled=5,mirror=2,activity_sensitivity=value));raise AssertionError('invalid accepted')
  except RuntimeError as e:assert 'invalid_activity_sensitivity' in str(e)
 for level,wakes in [(50,False),(150,True)]:
  cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=5,activity_sensitivity=level)
  cmd(cmd='mode',value='sim');wait(lambda s:s['state']=='Clock' and not s['display_on'],9)
  vector([.16,0,1]);time.sleep(.7);s=state();assert s['display_on']==wakes,s
  ok('activity_wake',sensitivity=level,woke=s['display_on'])
 # Persisted 150 must survive MCU reset, while older parameter values remain.
 api('disconnect',{})
 r=subprocess.run(['C:/Users/YE/.platformio/penv/Scripts/python.exe','C:/Users/YE/.platformio/packages/tool-esptoolpy/esptool.py','--chip','esp32c3','--port','COM7','--after','hard_reset','chip_id'],capture_output=True,text=True);assert r.returncode==0
 connect();s=wait(lambda s:s['parameters_saved']);assert s['activity_sensitivity']==150 and s['tap_threshold_mg']==370,s
 ok('v1_values_preserved_and_v2_activity_survives_restart')
finally:
 cmd(cmd='rates',oled=initial['oled_hz'],mirror=initial['mirror_hz'],screen_off_seconds=initial['screen_off_seconds'],tap_threshold_mg=initial['tap_threshold_mg'],activity_sensitivity=100)
 cmd(cmd='mode',value='real');cmd(cmd='clock',epoch=int(time.time()))
 (out/'activity_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
