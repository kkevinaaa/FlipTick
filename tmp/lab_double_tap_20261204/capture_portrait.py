from pathlib import Path
exec(Path(__file__).with_name('verify.py').read_text(encoding='utf-8').split('\ntry:\n    for attempt')[0])
cmd(cmd='mode',value='sim');wait(lambda s:s['mode']=='sim' and s['state']=='Clock')
vector([-1,0,0]);wait(lambda s:s['state']=='Countdown')
time.sleep(.5)
s=api('state');(out/'portrait_before.json').write_text(json.dumps(s),encoding='utf-8')
cmd(cmd='mode',value='real')
