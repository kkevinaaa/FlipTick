from pathlib import Path
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
for attempt in range(3):
 try:
  api('connect',{'port':'COM7'});break
 except RuntimeError:
  if attempt==2:raise
  time.sleep(.5)
time.sleep(.5)
try:
 for mg in [220,550,250]:
  cmd(cmd='rates',oled=1,mirror=2,tap_threshold_mg=mg)
  wait(lambda s:s.get('tap_threshold_mg')==mg)
 for mg in [219,551,250.5]:
  try:
   api('command',dict(cmd='rates',oled=1,mirror=2,tap_threshold_mg=mg));raise AssertionError('accepted invalid threshold')
  except RuntimeError as e:
   assert 'invalid_tap_threshold' in str(e)
 cmd(cmd='rates',oled=1,mirror=2,tap_threshold_mg=550)
 reset_round();finish()
 def pulses():
  for _ in range(2):
   vector([0,1.4,0]);time.sleep(.04);vector([0,1,0]);time.sleep(.26)
 pulses();assert state()['state']=='Alarm'
 cmd(cmd='rates',oled=1,mirror=2,tap_threshold_mg=220)
 time.sleep(.7);pulses();wait(lambda s:s['state']=='Ready',2)
 ok('threshold_bounds_validation_and_actual_detector_response')
 cmd(cmd='mode',value='real')
 wait(lambda s:s['mode']=='real' and s['tap_threshold_mg']==220)
 ok('threshold_survives_mode_reset')
finally:
 (out/'sensitivity_checks.json').write_text(json.dumps(checks),encoding='utf-8')
 cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=10,tap_threshold_mg=250)
 cmd(cmd='mode',value='real')
 cmd(cmd='clock',epoch=int(time.time()))
