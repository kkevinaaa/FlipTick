"""Offline 5 Hz input fixture; does not connect to a serial port or model lifecycle."""
import json,math,time
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
root=Path(__file__).resolve().parents[2]/'software/fliptick-lab'
out=Path(__file__).parent
started=time.monotonic();mode='real';connected=True;generation=1;vector=[0,0,1]
records=[]
banner='''<aside style="padding:12px;background:#fff1cf" id="replay">离线姿态回放 · 5 Hz
<button onclick="fetch('/test/sim',{method:'POST'})">模拟拖动</button>
<button onclick="fetch('/test/off',{method:'POST'})">断连</button>
<button onclick="fetch('/test/on',{method:'POST'})">恢复</button>
<output id="replayStats"></output></aside>'''
probe='''
let testDraws=[];const realDrawCube=drawCube;
drawCube=function(){realDrawCube();testDraws.push({t:performance.now(),q:cubeQ?.slice(),g:state?.g?.slice()})};
setInterval(()=>{const samples=testDraws;testDraws=[];document.getElementById('replayStats').textContent=`绘制 ${samples.length} 帧/秒`;
fetch('/test/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:state?.mode,connected:snapshot.connected,samples})})},1000);
'''
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,mime='application/json'):
        if not isinstance(data,bytes):data=json.dumps(data).encode()
        self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path.startswith('/api/state'):
            seq=int((time.monotonic()-started)*5);a=seq*.16
            g=[math.sin(a),.3*math.sin(a*.7),math.cos(a)] if mode=='real' else vector
            state=dict(seq=seq,ms=seq*200,mode=mode,state='Clock',g=g,raw=[round(v*16384) for v in g],face=5,candidate=5,stable_ms=500,remaining_ms=0,ready_ms=0,bound_up=3,bound_reading=2,armed=True,input_fresh=True,sensor_ok=True,sensor_fresh=True,sample_hz=50,oled_ok=True,oled_frame_valid=True,frame_hz=2,oled_hz=5,mirror_hz=2,screen_off_seconds=10,short_timers=True,i2c_errors=0)
            return self.send(dict(connected=connected,stale=not connected,state=state,generation=generation,rows=[],frame=None,age=0 if connected else 2,events=[]))
        if self.path=='/api/ports':return self.send(dict(ports=[]))
        name={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/icons.svg':'icons.svg'}.get(self.path)
        if not name:self.send_error(404);return
        data=(root/name).read_text(encoding='utf-8')
        if name=='index.html':data=data.replace('<body>','<body>'+banner)
        if name=='app.js':data+=probe
        self.send(data.encode(),{'index.html':'text/html; charset=utf-8','app.js':'text/javascript','style.css':'text/css','icons.svg':'image/svg+xml'}[name])
    def do_POST(self):
        global mode,connected,generation,vector
        body=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))) or '{}')
        if self.path=='/test/sim':mode='sim';generation+=1
        elif self.path=='/test/off':connected=False
        elif self.path=='/test/on':connected=True
        elif self.path=='/test/report':records.append(body);(out/'browser_replay.json').write_text(json.dumps(records),encoding='utf-8')
        elif body.get('cmd')=='vector':vector=body['value'];time.sleep(.15)
        self.send(dict(ok=True))
server=ThreadingHTTPServer(('127.0.0.1',8768),Handler)
print('Offline fixture http://localhost:8768',flush=True)
server.serve_forever()
