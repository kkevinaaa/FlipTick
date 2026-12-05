import json,time
from pathlib import Path
from urllib.request import Request,urlopen
out=Path(__file__).parent
rows=[];checks=[]
def api(body=None):
    r=Request('http://localhost:8767/api/'+('command' if body else 'state'),data=json.dumps(body).encode() if body else None,headers={'Content-Type':'application/json'})
    with urlopen(r,timeout=10) as f:return json.load(f)
def wait(pred,timeout=4):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        s=api();rows.append(s['state'])
        if pred(s):return s
        time.sleep(.08)
    raise AssertionError(s['state'])
vectors=[[0,1,0],[-1,0,0],[0,-1,0],[1,0,0]]
try:
    api({'cmd':'mode','value':'sim'})
    api({'cmd':'rates','oled':5,'mirror':5,'screen_off_seconds':10})
    wait(lambda s:s['state']['mode']=='sim')
    for repeat in range(2):
        for i,v in enumerate(vectors):
            started=time.monotonic();api({'cmd':'vector','value':v})
            rotation=[0,3,2,1][i]
            s=wait(lambda s:s['state']['face']==i+1 and s['state']['rotation']==rotation and s['frame']['rotation']==rotation and s['frame']['on'] and s['state']['oled_frame_valid'])
            assert s['state']['i2c_errors']==0
            checks.append(dict(face=i+1,rotation=rotation,settle_seconds=round(time.monotonic()-started,3)))
            (out/f'face{i+1}.json').write_text(json.dumps(s['frame']),encoding='utf-8')
    for i in range(12):
        api({'cmd':'vector','value':vectors[i%4]});time.sleep(.06)
    api({'cmd':'vector','value':[0,1,0]})
    wait(lambda s:s['state']['face']==1 and s['state']['rotation']==0 and s['frame']['rotation']==0 and s['state']['oled_frame_valid'])
    api({'cmd':'mode','value':'sim'})
    wait(lambda s:not s['state']['display_on'] and not s['frame']['on'] and s['state']['oled_frame_valid'],13)
    api({'cmd':'action','value':'tap'})
    s=wait(lambda s:s['state']['display_on'] and s['frame']['on'] and s['state']['oled_frame_valid'])
    assert s['state']['i2c_errors']==0
    print(json.dumps(checks),flush=True)
    print('rapid switches settle, screen off/wake pass; I2C errors 0',flush=True)
finally:
    api({'cmd':'rates','oled':5,'mirror':2,'screen_off_seconds':10})
    api({'cmd':'mode','value':'real'})
    api({'cmd':'clock','epoch':int(time.time())})
    (out/'rotation_telemetry.json').write_text(json.dumps(rows),encoding='utf-8')
    (out/'rotation_checks.json').write_text(json.dumps(checks),encoding='utf-8')
