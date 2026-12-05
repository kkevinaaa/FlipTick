from pathlib import Path
import subprocess
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
def connect():
 for attempt in range(3):
  try:
   api('connect',{'port':'COM7'});time.sleep(.5);return
  except RuntimeError:
   if attempt==2:raise
   time.sleep(.5)
connect()
try:
 target=dict(cmd='rates',oled=3,mirror=1,screen_off_seconds=17,tap_threshold_mg=330)
 assert cmd(**target)['saved']
 assert cmd(**target)['saved']
 before=wait(lambda s:s.get('parameters_saved') and s['screen_off_seconds']==17)
 api('disconnect',{})
 r=subprocess.run(['C:/Users/YE/.platformio/penv/Scripts/python.exe','C:/Users/YE/.platformio/packages/tool-esptoolpy/esptool.py','--chip','esp32c3','--port','COM7','--after','hard_reset','chip_id'],capture_output=True,text=True)
 (out/'persistence_reset.txt').write_text(r.stdout+r.stderr,encoding='utf-8');assert r.returncode==0
 connect()
 after=wait(lambda s:s.get('parameters_saved'))
 for k,v in dict(oled_hz=3,mirror_hz=1,screen_off_seconds=17,tap_threshold_mg=330).items():assert after[k]==v,(k,after)
 assert after['ms']<before['ms'],(before['ms'],after['ms'])
 ok('hard_reset_restores_all_four_parameters',before_ms=before['ms'],after_ms=after['ms'])
 cmd(cmd='mode',value='real')
 restored=wait(lambda s:s['mode']=='real')
 assert restored['bound_up']==3 and restored['bound_reading']==-1
 ok('direction_binding_preserved')
finally:
 cmd(cmd='rates',oled=5,mirror=2,screen_off_seconds=10,tap_threshold_mg=250)
 cmd(cmd='mode',value='real');cmd(cmd='clock',epoch=int(time.time()))
 (out/'persistence_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
