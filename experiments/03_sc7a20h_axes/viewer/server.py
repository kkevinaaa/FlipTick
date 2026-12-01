"""Loopback-only SC7A20H serial bridge. Python standard library + pyserial."""
import argparse
from collections import deque
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import time
from urllib.parse import urlparse, parse_qs
import serial
from serial.tools import list_ports
from recording import Recordings

ROOT=Path(__file__).resolve().parent
recordings=Recordings(ROOT.parent / 'captures' / 'viewer')

class Bridge:
    def __init__(self):
        self.lock=threading.Lock();self.operation=threading.Lock()
        self.ser=None;self.worker=None;self.stop=threading.Event()
        self.rows=deque(maxlen=6000);self.generation=0;self.counter=0
        self.state=dict(port='',connected=False,ready=False,error='',received=0,parse_errors=0,
                        sequence_gaps=0,status_errors=0,xyz_errors=0,last_rx=None)

    def disconnect(self):
        with self.operation:self._close()

    def _close(self):
        recordings.stop('disconnected')
        self.stop.set()
        if self.ser:
            try:self.ser.write(b'x')
            except (serial.SerialException,OSError):pass
        if self.worker:self.worker.join(timeout=1)
        if self.ser:
            try:self.ser.close()
            except OSError:pass
        self.ser=None;self.worker=None
        with self.lock:self.state.update(connected=False,ready=False)

    def connect(self,port):
        available={p.device for p in list_ports.comports()}
        if port not in available:raise ValueError('串口不可用')
        with self.operation:
            self._close()
            try:
                ser=serial.Serial(port,115200,timeout=.15,write_timeout=1)
                ser.dtr=False;ser.rts=False
            except (serial.SerialException,OSError) as exc:
                with self.lock:self.state.update(error='串口被占用或无法打开',port=port)
                raise ValueError('串口被占用或无法打开') from exc
            self.ser=ser;self.stop=threading.Event()
            with self.lock:
                self.generation+=1;self.rows.clear();self.counter=0
                self.state.update(port=port,connected=True,ready=False,error='',received=0,
                    parse_errors=0,sequence_gaps=0,status_errors=0,xyz_errors=0,last_rx=None)
            self.worker=threading.Thread(target=self._read,args=(ser,self.stop),daemon=True)
            self.worker.start()

    def _read(self,ser,stop):
        prev_seq=None;prev_ms=None;elapsed=0
        try:
            ser.write(b'x?');deadline=time.monotonic()+5;handshake=False
            while not stop.is_set():
                b=ser.readline()
                if b'READY,bus_diagnostic_v1' in b:handshake=True;break
                if time.monotonic()>deadline:break
            if not handshake:raise ValueError('需要先烧录SC7可视化固件')
            ser.write(b'v');deadline=time.monotonic()+8
            while not stop.is_set():
                line=ser.readline().decode('ascii',errors='replace').strip()
                if line.startswith('ABORT,'):raise ValueError('传感器初始化失败，请检查SC7接线')
                if line.startswith('STREAM,SC7A20H,'):
                    with self.lock:self.state.update(ready=True,error='')
                elif line.startswith('STREAM_FAULT,'):
                    with self.lock:
                        key='status_errors' if line.endswith('status') else 'xyz_errors'
                        self.state[key]+=1
                elif line.startswith('V,'):
                    try:
                        v=list(map(int,line.split(',')[1:]));assert len(v)==10
                        seq,ms,x,y,z,status,level,rises,se,xe=v
                        assert all(-32768<=a<=32767 for a in (x,y,z)) and level in (0,1)
                    except (ValueError,AssertionError):
                        with self.lock:self.state['parse_errors']+=1
                        continue
                    if prev_ms is not None:
                        dt=(ms-prev_ms)&0xffffffff
                        elapsed+=dt/1000
                    prev_ms=ms
                    with self.lock:
                        if prev_seq is not None and seq!=((prev_seq+1)&0xffffffff):
                            self.state['sequence_gaps']+=1
                        self.counter+=1
                        row=dict(id=self.counter,t=elapsed,seq=seq,mcu_ms=ms,raw=[x,y,z],
                            g=[x/4096,y/4096,z/4096],status=status,int1=level,rises=rises)
                        self.rows.append(row)
                        self.state.update(received=self.counter,last_rx=time.monotonic(),
                                          status_errors=se,xyz_errors=xe,ready=True)
                        recordings.append(row,self.state)
                    prev_seq=seq
                with self.lock:
                    ready=self.state['ready'];last_rx=self.state['last_rx']
                if last_rx is not None and time.monotonic()-last_rx>2:
                    recordings.stop('data_timeout')
                if not ready and time.monotonic()>deadline:raise ValueError('传感器启动超时')
        except (serial.SerialException,OSError,ValueError) as exc:
            if not stop.is_set():
                with self.lock:self.state.update(error=str(exc),connected=False,ready=False)
        finally:
            recordings.stop('serial_closed')
            try:ser.close()
            except OSError:pass
            with self.lock:self.state.update(connected=False,ready=False)

    def snapshot(self,after):
        with self.lock:
            st=dict(self.state);age=None if st['last_rx'] is None else time.monotonic()-st.pop('last_rx')
            st.pop('last_rx',None);st['age']=age;st['stale']=age is None or age>.8
            recent=list(self.rows)
            st['hz']=(len(recent[-400:])-1)/(recent[-1]['t']-recent[-400:][0]['t']) if len(recent)>1 and recent[-1]['t']>recent[-400:][0]['t'] else 0
            return dict(state=st,generation=self.generation,rows=[r for r in recent if r['id']>after],
                        recordings=recordings.snapshot())

bridge=Bridge()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,data,kind='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status);self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        url=urlparse(self.path)
        if url.path=='/api/data':
            try:after=max(0,int(parse_qs(url.query).get('after',['0'])[0]))
            except ValueError:return self.send(400,{'error':'invalid cursor'})
            return self.send(200,bridge.snapshot(after))
        if url.path=='/api/ports':return self.send(200,{'ports':[p.device for p in list_ports.comports()]})
        files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),
               '/style.css':('style.css','text/css; charset=utf-8'),'/motion.mjs':('motion.mjs','text/javascript; charset=utf-8')}
        if url.path not in files:return self.send(404,{'error':'not found'})
        name,mime=files[url.path];self.send(200,(ROOT/name).read_bytes(),mime)
    def do_POST(self):
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://{self.headers.get("Host")}':return self.send(403,{'error':'origin rejected'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<0 or n>8192:raise ValueError('request too large')
            data=json.loads(self.rfile.read(n) or b'{}')
            if not isinstance(data,dict):raise ValueError('invalid request')
            if self.path=='/api/connect':bridge.connect(str(data.get('port','')))
            elif self.path=='/api/disconnect':bridge.disconnect()
            elif self.path=='/api/recordings/start':
                with bridge.lock:
                    last=bridge.state['last_rx']
                    if not bridge.state['connected'] or last is None or time.monotonic()-last>.8:
                        raise ValueError('请先连接传感器并等待有效数据')
                    identity=recordings.start(bridge.state['port'])
                return self.send(200,{'id':identity})
            elif self.path=='/api/recordings/stop':recordings.stop()
            elif self.path=='/api/recordings/note':recordings.note(str(data.get('id','')),data.get('note',''))
            elif self.path=='/api/recordings/export':
                identity=str(data.get('id',''))
                recordings.note(identity,data.get('note',''))
                return self.send(200,recordings.export(identity),'text/csv; charset=utf-8')
            else:return self.send(404,{'error':'not found'})
            self.send(200,{'ok':True})
        except (ValueError,TypeError,json.JSONDecodeError) as exc:self.send(400,{'error':str(exc)})
        except OSError:self.send(500,{'error':'录制文件读写失败，请检查本地存储'})

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--serial',default='COM7');ap.add_argument('--http-port',type=int,default=8766)
    ap.add_argument('--no-connect',action='store_true');args=ap.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.http_port),Handler)
    if not args.no_connect:
        try:bridge.connect(args.serial)
        except ValueError as exc:print(exc,flush=True)
    print(f'FlipTick viewer: http://127.0.0.1:{args.http_port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:bridge.disconnect();server.server_close()
