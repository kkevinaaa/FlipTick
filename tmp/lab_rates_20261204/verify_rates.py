import json,time
from pathlib import Path
from urllib.request import Request,urlopen
out=Path(__file__).parent
def api(body=None):
    req=Request('http://localhost:8767/api/'+('command' if body else 'state'),data=json.dumps(body).encode() if body else None,headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=10) as f:return json.load(f)
results=[]
for hz in [10,20]:
    api({'cmd':'mode','value':'sim'})
    api({'cmd':'rates','oled':hz,'mirror':5,'screen_off_seconds':60})
    api({'cmd':'vector','value':[1,0,0]})
    rows=[]
    for i in range(75):
        s=api();rows.append({'t':time.monotonic(),'age':s['age'],'frame_age':s['frame']['age'],'state':s['state']});time.sleep(.16)
    started=time.monotonic();api({'cmd':'rates','oled':5,'mirror':2,'screen_off_seconds':10});ack=time.monotonic()-started
    end=time.monotonic()+2
    while time.monotonic()<end:
        s=api()['state']
        if s['oled_hz']==5 and s['mirror_hz']==2:break
        time.sleep(.1)
    assert s['oled_hz']==5 and s['mirror_hz']==2
    (out/f'after_{hz}.json').write_text(json.dumps(rows),encoding='utf-8')
    active=[r for r in rows if r['state']['state']=='Countdown']
    assert active
    result=dict(oled_hz=hz,restore_ack_seconds=ack,max_age=max(r['age'] for r in rows),max_frame_age=max(r['frame_age'] for r in rows),sample_hz_min=min(r['state']['sample_hz'] for r in active),write_ms_max=max(r['state']['oled_write_ms'] for r in active),queue_bytes_max=max(r['state']['tx_pending_bytes'] for r in active),i2c_errors=s['i2c_errors'])
    print(result,flush=True);results.append(result)
    assert result['max_age']<1 and result['max_frame_age']<1 and ack<1
    assert s['i2c_errors']==0
api({'cmd':'mode','value':'sim'});api({'cmd':'clock','epoch':int(time.time())})
(out/'checks.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
