"""Local serial bridge for FlipTick Lab. No product state machine runs here."""
import argparse
import hashlib
from collections import deque
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import time
from urllib.parse import urlparse, parse_qs
import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parent
PROTOCOL = 'fliptick-lab-v1'
# Capture at process startup: disk updates must not disguise an old process.
SERVER_REVISION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

class Bridge:
    def __init__(self):
        self.lock = threading.RLock()
        self.operation = threading.Lock()
        self.ser = None
        self.worker = None
        self.stop = threading.Event()
        self.condition = threading.Condition(self.lock)
        self.acks = {}
        self.command_id = 0
        self.event_id = 0
        self.row_id = 0
        self.events = deque(maxlen=160)
        self.rows = deque(maxlen=600)
        self.state = None
        self.frame = None
        self.last_rx = None
        self.connected = False
        self.port = ''
        self.error = ''
        self.generation = 0
        self.last_transition = None
        self.motion = self.motion_rx = None

    def event(self, kind, text):
        with self.lock:
            self.event_id += 1
            self.events.append(dict(id=self.event_id, time=time.time(), kind=kind, text=text))

    def _close(self):
        self.stop.set()
        if self.worker:
            self.worker.join(timeout=1)
        if self.ser:
            self.ser.close()
        self.ser = self.worker = None
        with self.lock:
            self.connected = False
            self.condition.notify_all()

    def disconnect(self):
        with self.operation:
            self._close()
            self.event('connection', '串口已断开')

    def connect(self, port):
        if port not in [p.device for p in list_ports.comports()]:
            raise ValueError('请选择可用串口')
        with self.operation:
            self._close()
            device = serial.Serial(port=None, baudrate=115200, timeout=.15, write_timeout=1)
            device.dtr = device.rts = False
            device.port = port
            device.open()
            self.ser = device
            self.stop = threading.Event()
            with self.lock:
                self.connected = True
                self.port = port
                self.error = ''
                self.state = self.frame = self.last_rx = self.last_transition = None
                self.motion = self.motion_rx = None
                self.acks.clear()
                self.rows.clear()
                self.generation += 1
            self.worker = threading.Thread(target=self._read, args=(device, self.stop), daemon=True)
            self.worker.start()
            try:
                self._send({'cmd':'hello'}, timeout=6)
            except Exception:
                self._close()
                raise ValueError('未收到 FlipTick Lab 固件回应')
            self.event('connection', '已连接 ' + port)

    def _read(self, device, stop):
        pending = b''
        try:
            while not stop.is_set():
                pending += device.read_until(b'\n', size=8192)
                if len(pending) > 8192:
                    pending = b''
                    continue
                if not pending.endswith(b'\n'):
                    continue
                line, pending = pending, b''
                try:
                    value = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    continue
                if not isinstance(value, dict) or value.get('protocol') != PROTOCOL:
                    continue
                with self.condition:
                    if value.get('type') == 'ack':
                        self.acks[value.get('id')] = value
                        if len(self.acks) > 64:
                            self.acks.pop(next(iter(self.acks)))
                        self.condition.notify_all()
                    elif value.get('type') == 'motion':
                        if self.motion and (value.get('mode') != self.motion.get('mode') or value.get('ms',0)<self.motion.get('ms',0)):
                            self.rows.clear()
                        self.motion=value
                        self.motion_rx=time.monotonic()
                        self.row_id+=1
                        self.rows.append(dict(value,id=self.row_id))
                    elif value.get('type') == 'state':
                        if self.state and (value.get('mode') != self.state.get('mode') or value.get('ms',0) < self.state.get('ms',0)):
                            self.rows.clear()
                            self.frame = None
                            self.generation += 1
                        pixels = value.pop('pixels', None)
                        if isinstance(pixels, str) and len(pixels) == 2048:
                            try:
                                bytes.fromhex(pixels)
                                self.frame = dict(pixels=pixels, rotation=value.get('frame_rotation',0),
                                                  on=value.get('frame_on',False), seq=value.get('frame_seq',0), received=time.monotonic())
                            except ValueError:
                                pass
                        self.state = value
                        self.last_rx = time.monotonic()
                        if self.motion is None:
                            self.row_id += 1
                            self.rows.append(dict(id=self.row_id, ms=value.get('ms',0), g=value.get('g',[0,0,0]), raw=value.get('raw',[0,0,0]), mode=value.get('mode')))
                        transition = (value.get('mode'), value.get('state'), value.get('revision'))
                        if transition != self.last_transition:
                            self.event('state', f"{value.get('mode')} · {value.get('state')}")
                            self.last_transition = transition
        except (serial.SerialException, OSError) as exc:
            if not stop.is_set():
                with self.lock:
                    self.error = str(exc)
                self.event('error', '串口连接中断')
        finally:
            with self.condition:
                self.connected = False
                self.condition.notify_all()

    def _send(self, body, timeout=4):
        with self.condition:
            if not self.ser or not self.connected:
                raise ValueError('请先连接开发板')
            self.command_id += 1
            ident = self.command_id
            payload = dict(body, id=ident)
            self.ser.write((json.dumps(payload, separators=(',',':'), allow_nan=False)+'\n').encode('ascii'))
            self.event('sent', f"{body['cmd']} {body.get('value','')}")
            deadline = time.monotonic() + timeout
            while ident not in self.acks and self.connected:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.condition.wait(remaining)
            ack = self.acks.pop(ident, None)
            if not ack:
                self.event('error', f"{body['cmd']} · 回应超时")
                raise ValueError('板端回应超时')
            self.event('ack' if ack.get('ok') else 'error', f"{body['cmd']} · " + ('已接受' if ack.get('ok') else str(ack.get('error'))))
            if not ack.get('ok'):
                errors = {'hold_still':'请放稳至少半秒后重试','place_on_side':'先绑定朝上，再将设备侧放',
                          'simulation_only':'此操作仅用于模拟模式','real_only':'请切换到实物模式',
                          'storage_failed':'参数保存失败'}
                raise ValueError(errors.get(ack.get('error'), str(ack.get('error'))))
            return ack

    def send(self, body):
        allowed = {'mode','reset','vector','action','bind','rates','clock'}
        if body.get('cmd') not in allowed:
            raise ValueError('未知操作')
        if len(json.dumps(body, allow_nan=False)) > 400:
            raise ValueError('操作数据过长')
        with self.operation:
            return self._send(body)

    def motion_snapshot(self):
        with self.lock:
            age=None if self.motion_rx is None else time.monotonic()-self.motion_rx
            return dict(connected=self.connected,generation=self.generation,age=age,
                        stale=age is None or age>.3,motion=self.motion)

    def snapshot(self, after=0):
        with self.lock:
            age = None if self.last_rx is None else time.monotonic()-self.last_rx
            frame = dict(self.frame) if self.frame else None
            if frame:
                frame['age'] = time.monotonic() - frame.pop('received')
            return dict(connected=self.connected, port=self.port, error=self.error,
                        age=age, stale=age is None or age>1.5, generation=self.generation,
                        state=self.state, frame=frame, rows=[r for r in self.rows if r['id']>after], events=list(self.events))

bridge = Bridge()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self, status, body, mime='application/json; charset=utf-8'):
        if not isinstance(body, bytes):
            body = json.dumps(body,ensure_ascii=False,allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == '/api/identity':
            return self.send(200,dict(app=PROTOCOL, server_revision=SERVER_REVISION, root=str(ROOT)))
        if url.path == '/api/ports':
            return self.send(200,dict(ports=[p.device for p in list_ports.comports()]))
        if url.path == '/api/motion':
            return self.send(200,bridge.motion_snapshot())
        if url.path == '/api/state':
            try:
                after = max(0,int(parse_qs(url.query).get('after',['0'])[0]))
            except ValueError:
                return self.send(400,dict(error='invalid cursor'))
            return self.send(200,bridge.snapshot(after))
        assets = {'/':'index.html','/app.js':'app.js','/style.css':'style.css','/icons.svg':'icons.svg'}
        if url.path not in assets:
            return self.send(404,dict(error='not found'))
        path = ROOT/assets[url.path]
        return self.send(200,path.read_bytes(),mimetypes.guess_type(path)[0] or 'text/plain')

    def do_POST(self):
        host = self.headers.get('Host','')
        port = self.server.server_port
        if host not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            return self.send(403,dict(error='host rejected'))
        if self.headers.get('Origin') not in (None, 'http://'+host):
            return self.send(403,dict(error='origin rejected'))
        if not self.headers.get('Content-Type','').startswith('application/json'):
            return self.send(415,dict(error='JSON required'))
        try:
            count = int(self.headers.get('Content-Length','0'))
            if count < 0 or count > 2048:
                raise ValueError('invalid length')
            body = json.loads(self.rfile.read(count) or b'{}')
            if not isinstance(body,dict):
                raise ValueError('invalid request')
            if self.path == '/api/connect':
                bridge.connect(str(body.get('port','')))
            elif self.path == '/api/disconnect':
                bridge.disconnect()
            elif self.path == '/api/command':
                return self.send(200,bridge.send(body))
            else:
                return self.send(404,dict(error='not found'))
            self.send(200,dict(ok=True))
        except (ValueError,TypeError,serial.SerialException,OSError) as exc:
            self.send(400,dict(error=str(exc)))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8767)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    print(f'FlipTick Lab http://127.0.0.1:{args.port}',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        bridge.disconnect()
        server.server_close()
