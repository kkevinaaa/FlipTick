import sys,json,time,math,threading
from pathlib import Path
from queue import Queue,Empty
from types import SimpleNamespace
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'software/fliptick-lab'))
import server
from recordings import Recordings
base=json.loads((root/'tmp/flash_20261206/initial.json').read_text(encoding='utf-8'))['state']
class Device:
 def __init__(self):
  self.queue=Queue();self.lock=threading.Lock();self.opened=False;self.closed=False;self.enabled=False;self.token=0;self.seq=0;self.last_sent=0
  threading.Thread(target=self.produce,daemon=True).start()
 def open(self):self.opened=True
 def close(self):self.closed=True
 def read_until(self,*args,**kwargs):
  try:return self.queue.get(timeout=.05)
  except Empty:return b''
 def send(self,p):self.queue.put((json.dumps(dict(p,protocol=server.PROTOCOL))+'\n').encode())
 def write(self,line):
  command=json.loads(line);ack=dict(type='ack',id=command['id'],ok=True)
  with self.lock:
   if command['cmd']=='hello':ack['capture_schema']=1
   if command['cmd']=='capture':
    self.enabled=command['enabled']
    if self.enabled:self.token+=1
    ack.update(ms=self.seq*20,capture_token=self.token,last_sample_seq=self.last_sent,capture_dropped=0)
   self.send(ack)
  return len(line)
 def produce(self):
  while not self.closed:
   if self.opened:
    with self.lock:
     self.seq+=1;t=self.seq*20
     if self.enabled:
      raw=[int(40*math.sin(t/300)),int(20*math.cos(t/400)),16384];g=[v/16384 for v in raw]
      self.send(dict(type='sample',capture_token=self.token,capture_dropped=0,sample_ms=t,sample_seq=self.seq,decision_ms=t,observed_ms=t,mode='sim',state='Clock',revision=1,change='Boot',face=5,candidate=5,axis=3,rotation=0,raw=raw,g=g,calibrated_g=g,filtered_g=g,input_fresh=True,activity=False,tap=False,shake=False,settled=True))
      self.last_sent=self.seq
     if self.seq%10==0:
      state=dict(base,type='state',ms=t,mode='sim',input_fresh=True,capture_schema=1,capture_active=self.enabled,capture_dropped=0,fixture=True)
      self.send(state)
   time.sleep(.02)
device=Device();server.serial.Serial=lambda **kwargs:device
server.list_ports.comports=lambda:[SimpleNamespace(device='COM_FIXTURE')]
server.bridge=server.Bridge(Recordings(Path(__file__).parent/'fixture_captures'))
server.bridge.connect('COM_FIXTURE')
http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
(Path(__file__).parent/'fixture_url.txt').write_text('http://127.0.0.1:'+str(http.server_port),encoding='utf-8')
http.serve_forever()
