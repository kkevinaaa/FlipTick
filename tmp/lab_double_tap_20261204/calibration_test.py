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
 cmd(cmd='mode',value='real')
 real=wait(lambda s:s['mode']=='real' and s['input_fresh'] and s.get('calibrated_g'))
 b=[-.01171875,.126953125,.138671875];scale=[1,.994140625,.994140625]
 expected=[(real['g'][i]-b[i])/scale[i] for i in range(3)]
 assert max(abs(a-b) for a,b in zip(expected,real['calibrated_g']))<.0001,real
 assert real['calibration_source']=='20261201_224944_6797c87d'
 ok('physical_calibration_matches_record',raw=real['g'],corrected=real['calibrated_g'])
 cmd(cmd='mode',value='sim');wait(lambda s:s['mode']=='sim')
 for v,face in [([0,0,1],5),([0,0,-1],6),([0,1,0],1),([-1,0,0],2),([0,-1,0],3),([1,0,0],4)]:
  vector(v);sample=wait(lambda s:s['face']==face and s['g']==v)
  assert sample['calibrated_g']==v,sample
 ok('six_simulated_faces_no_double_calibration')
 for mg in [100,600,250]:
  cmd(cmd='rates',oled=1,mirror=2,tap_threshold_mg=mg)
  wait(lambda s:s.get('tap_threshold_mg')==mg)
 for mg in [99,601,250.5]:
  try:
   api('command',dict(cmd='rates',oled=1,mirror=2,tap_threshold_mg=mg));raise AssertionError('accepted invalid threshold')
  except RuntimeError as e:
   assert 'invalid_tap_threshold' in str(e)
 cmd(cmd='rates',oled=1,mirror=2,tap_threshold_mg=600)
 reset_round();finish()
 def pulses():
  for _ in range(2):
   vector([0,1.4,0]);time.sleep(.04);vector([0,1,0]);time.sleep(.26)
 pulses();assert state()['state']=='Alarm'
 cmd(cmd='rates',oled=1,mirror=2,tap_threshold_mg=100)
 time.sleep(.7);pulses();wait(lambda s:s['state']=='Ready',2)
 ok('threshold_bounds_validation_and_actual_detector_response')
 cmd(cmd='mode',value='real')
 wait(lambda s:s['mode']=='real' and s['tap_threshold_mg']==100)
 ok('threshold_survives_mode_reset')
finally:
 (out/'calibration_checks.json').write_text(json.dumps(checks),encoding='utf-8')
 cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=10,tap_threshold_mg=250)
 cmd(cmd='mode',value='real')
 cmd(cmd='clock',epoch=int(time.time()))
