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
from recordings import Recordings

ROOT = Path(__file__).resolve().parent
PROTOCOL = 'fliptick-lab-v1'
# Capture at process startup: disk updates must not disguise an old process.
SERVER_REVISION = hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in ('server.py','recordings.py'))).hexdigest()

class Bridge:
    def __init__(self, recordings=None):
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
        self.recordings = recordings
        self.last_capture = None
        self.capture_schema = 0
        self.sleeping = self.sleep_reopen = self.recovering = False
        self.sleep_notice = None

    def event(self, kind, text):
        with self.lock:
            self.event_id += 1
            self.events.append(dict(id=self.event_id, time=time.time(), kind=kind, text=text))
            if self.recordings:
                self.recordings.append(dict(type='event', kind=kind, text=text, host_time=time.time()))

    def _close(self):
        if self.recordings:
            self.recordings.stop('disconnected')
        self.stop.set()
        if self.worker:
            self.worker.join(timeout=1)
        if self.ser:
            self.ser.close()
        self.ser = self.worker = None
        with self.lock:
            self.connected = False
            self.sleeping = self.sleep_reopen = self.recovering = False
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
                self.sleeping = self.sleep_reopen = self.recovering = False
                self.sleep_notice = None
                self.port = port
                self.error = ''
                self.state = self.frame = self.last_rx = self.last_transition = None
                self.motion = self.motion_rx = None
                self.last_capture = None
                self.acks.clear()
                self.rows.clear()
                self.generation += 1
            self.worker = threading.Thread(target=self._read, args=(device, self.stop), daemon=True)
            self.worker.start()
            try:
                hello = self._send({'cmd':'hello'}, timeout=6)
                self.capture_schema = hello.get('capture_schema', 0)
                if self.capture_schema == 1:
                    self._send({'cmd':'capture','enabled':False})
            except Exception:
                self._close()
                raise ValueError('未收到 FlipTick Lab 固件回应')
            self.event('connection', '已连接 ' + port)

    def _may_be_sleeping(self):
        # A USB detach can overtake the final sleep notice. This is only a
        # transport recovery hint; never turn it into confirmed MCU sleep.
        state = self.state or {}
        return (state.get('state') == 'Countdown' and
                (state.get('mode') == 'real' or state.get('sleep_hardware_test')) and
                state.get('countdown_sleep_idle_seconds', 0) > 0 and
                not (self.recordings and self.recordings.active))

    def _recover_transport(self):
        with self.condition:
            if not self.recovering:
                self.event('connection', '串口暂时离线，正在自动恢复 ' + self.port)
            self.recovering = self.sleep_reopen = True
            self.condition.notify_all()

    def _read(self, device, stop):
        pending = b''
        opened_at = time.monotonic()
        try:
            while not stop.is_set():
                if self.sleep_reopen:
                    device.close()
                    while not stop.wait(.2):
                        candidate = serial.Serial(port=None, baudrate=115200, timeout=.15, write_timeout=1)
                        candidate.dtr = candidate.rts = False
                        candidate.port = self.port
                        try:
                            candidate.open()
                        except (serial.SerialException,OSError):
                            candidate.close()
                            continue
                        device = candidate
                        with self.lock:
                            self.ser = device
                            self.sleep_reopen = False
                        pending = b''
                        opened_at = time.monotonic()
                        break
                    if stop.is_set():break
                try:
                    received = device.read_until(b'\n', size=8192)
                    pending += received
                except (serial.SerialException,OSError):
                    if not stop.is_set() and (self.sleeping or self.recovering or self._may_be_sleeping()):
                        self._recover_transport()
                        continue
                    raise
                if not received:
                    # Some Windows handles return empty reads instead of an
                    # error after USB re-enumeration. Periodically reopen them.
                    quiet_since = max(opened_at, self.last_rx or opened_at)
                    if time.monotonic()-quiet_since > 2 and (self.recovering or self._may_be_sleeping()):
                        self._recover_transport()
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
                    elif value.get('type') == 'sample':
                        self.last_capture = value
                        if self.recordings:
                            self.recordings.append(value)
                        self.condition.notify_all()
                    elif value.get('type') in ('transition', 'gesture'):
                        if self.recordings:
                            self.recordings.append(value)
                    elif value.get('type') == 'sleep':
                        self.sleep_notice = value
                        self.sleeping = value.get('phase') == 'enter'
                        self.sleep_reopen = self.sleeping
                        self.recovering = self.sleeping
                        if self.sleeping:
                            if self.frame:self.frame=dict(self.frame,on=False)
                            if self.state:self.state=dict(self.state,display_on=False,mcu_sleeping=True)
                        self.last_rx = time.monotonic()
                        self.event('sleep','MCU进入浅睡，等待INT或倒计时唤醒')
                        self.condition.notify_all()
                    elif value.get('type') == 'motion':
                        if self.motion and (value.get('mode') != self.motion.get('mode') or value.get('ms',0)<self.motion.get('ms',0)):
                            self.rows.clear()
                        self.motion=value
                        self.motion_rx=time.monotonic()
                        self.row_id+=1
                        self.rows.append(dict(value,id=self.row_id))
                    elif value.get('type') == 'state':
                        if self.recovering and not self.sleeping:
                            completed_sleep = value.get('sleep_count', 0) > (self.state or {}).get('sleep_count', 0)
                            self.event('connection', '串口已自动恢复' + (' · MCU已完成浅睡并唤醒' if completed_sleep else ''))
                        self.recovering = False
                        if 'mcu_sleeping' in value:
                            if self.sleeping:self.event('sleep','MCU已唤醒')
                            self.sleeping = bool(value['mcu_sleeping'])
                        if self.state and (value.get('mode') != self.state.get('mode') or value.get('ms',0) < self.state.get('ms',0)):
                            if self.recordings:
                                self.recordings.stop('mode_changed' if value.get('mode') != self.state.get('mode') else 'mcu_reset')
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
                        self.condition.notify_all()
                        if self.recordings:
                            self.recordings.append(value)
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
            if self.recordings:
                self.recordings.stop('serial_interrupted')
            with self.condition:
                self.connected = False
                self.condition.notify_all()

    def _send(self, body, timeout=4):
        with self.condition:
            if self.sleeping:
                raise ValueError('MCU浅睡中，等待INT或倒计时唤醒')
            if self.recovering:
                raise ValueError('串口正在自动恢复，等待设备回应')
            if not self.ser or not self.connected:
                raise ValueError('请先连接开发板')
            self.command_id += 1
            ident = self.command_id
            payload = dict(body, id=ident)
            self.ser.write((json.dumps(payload, separators=(',',':'), allow_nan=False)+'\n').encode('ascii'))
            self.event('sent', f"{body['cmd']} {body.get('value','')}")
            deadline = time.monotonic() + timeout
            while ident not in self.acks and self.connected and not self.recovering:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.condition.wait(remaining)
            ack = self.acks.pop(ident, None)
            if not ack:
                if self.recovering:
                    raise ValueError('串口正在自动恢复，操作未确认，请恢复后重试')
                self.event('error', f"{body['cmd']} · 回应超时")
                raise ValueError('板端回应超时')
            self.event('ack' if ack.get('ok') else 'error', f"{body['cmd']} · " + ('已接受' if ack.get('ok') else str(ack.get('error'))))
            if not ack.get('ok'):
                errors = {'hold_still':'请放稳至少半秒后重试','place_on_side':'先绑定朝上，再将设备侧放',
                          'simulation_only':'此操作仅用于模拟模式','real_only':'请切换到实物模式',
                          'storage_failed':'参数保存失败',
                          'invalid_int_threshold':'INT阈值须为16–2032mg，且为16mg的整数倍',
                          'int_config_failed':'INT阈值写入或回读失败',
                          'recording_active':'请先停止录制再调整参数'}
                raise ValueError(errors.get(ack.get('error'), str(ack.get('error'))))
            return ack

    def send(self, body):
        allowed = {'mode','reset','vector','action','bind','rates','clock','sound','sleep'}
        if body.get('cmd') not in allowed:
            raise ValueError('未知操作')
        if len(json.dumps(body, allow_nan=False)) > 400:
            raise ValueError('操作数据过长')
        with self.operation:
            if body.get('cmd') in ('rates','sound','sleep') and self.recordings and self.recordings.active:
                raise ValueError('请先停止录制再调整参数')
            if body.get('cmd') in ('mode','bind') and self.recordings and self.recordings.active:
                self._stop_recording('mode_changed')
            return self._send(body)

    def start_recording(self, action):
        with self.operation:
            if not self.recordings or self.recordings.active:
                raise ValueError('已有录制正在进行')
            with self.lock:
                if not self.connected or self.last_rx is None or time.monotonic()-self.last_rx>1.5:
                    raise ValueError('请先连接开发板')
                if self.capture_schema != 1:
                    raise ValueError('请更新采集固件')
                if not self.state or not self.state.get('input_fresh'):
                    raise ValueError('等待传感器数据')
                context = dict(self.state)
                context.update(port=self.port, sensor='SC7A20H', odr_hz=50, range_g=2, raw_per_g=16384)
            ack = self._send({'cmd':'capture','enabled':True})
            try:
                end = time.monotonic()+2
                with self.condition:
                    while self.connected and time.monotonic()<end and (not self.state or self.state.get('ms',0)<ack['ms']):
                        self.condition.wait(timeout=.05)
                    if not self.state or self.state.get('ms',0)<ack['ms']:
                        raise ValueError('等待新的设备状态')
                    context = dict(self.state)
                    context.update(port=self.port, sensor='SC7A20H', odr_hz=50, range_g=2, raw_per_g=16384)
                identity = self.recordings.start(context, action, ack['capture_token'])
            except Exception:
                self._send({'cmd':'capture','enabled':False})
                raise
            self.event('recording','开始录制')
            return identity

    def _stop_recording(self, reason='user'):
        if not self.recordings or not self.recordings.active:
            return
        try:
            ack = self._send({'cmd':'capture','enabled':False})
            end = time.monotonic()+2
            with self.condition:
                while self.connected and time.monotonic()<end and not (
                        self.last_capture and self.last_capture.get('capture_token')==ack['capture_token'] and
                        self.last_capture.get('sample_seq',0)>=ack['last_sample_seq']):
                    self.condition.wait(timeout=.05)
            tail = bool(self.last_capture and self.last_capture.get('capture_token')==ack['capture_token'] and
                        self.last_capture.get('sample_seq',0)>=ack['last_sample_seq'])
            self.recordings.stop(reason, capture_dropped=ack.get('capture_dropped',0), tail_received=tail)
        except (ValueError, OSError):
            self.recordings.stop('stream_interrupted')
            raise

    def stop_recording(self):
        with self.operation:
            self._stop_recording()

    def mark_recording(self):
        with self.lock:
            if not self.recordings:
                raise ValueError('没有正在进行的录制')
            self.recordings.mark((self.last_capture or {}).get('sample_ms'))

    def motion_snapshot(self):
        with self.lock:
            age=None if self.motion_rx is None else time.monotonic()-self.motion_rx
            return dict(connected=self.connected,generation=self.generation,age=age,
                        stale=self.recovering or age is None or age>.3,motion=self.motion)

    def snapshot(self, after=0):
        with self.lock:
            age = None if self.last_rx is None else time.monotonic()-self.last_rx
            frame = dict(self.frame) if self.frame else None
            if frame:
                frame['age'] = time.monotonic() - frame.pop('received')
            return dict(connected=self.connected, port=self.port, error=self.error,
                        sleeping=self.sleeping,recovering=self.recovering,sleep_notice=self.sleep_notice,
                        age=age, stale=self.recovering or age is None or age>1.5, generation=self.generation,
                        state=self.state, frame=frame, rows=[r for r in self.rows if r['id']>after], events=list(self.events))

bridge = Bridge(Recordings(ROOT / 'captures'))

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
        if url.path == '/api/recordings':
            return self.send(200,bridge.recordings.snapshot())
        if url.path == '/api/state':
            try:
                after = max(0,int(parse_qs(url.query).get('after',['0'])[0]))
            except ValueError:
                return self.send(400,dict(error='invalid cursor'))
            return self.send(200,bridge.snapshot(after))
        assets = {'/':'index.html','/app.js':'app.js','/style.css':'style.css','/icons.svg':'icons.svg',
                  '/recording-ui.js':'recording-ui.js'}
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
            if count < 0 or count > (16384 if self.path=='/api/recordings/export' else 2048):
                raise ValueError('invalid length')
            body = json.loads(self.rfile.read(count) or b'{}')
            if not isinstance(body,dict):
                raise ValueError('invalid request')
            if self.path == '/api/connect':
                bridge.connect(str(body.get('port','')))
            elif self.path == '/api/disconnect':
                bridge.disconnect()
            elif self.path == '/api/shutdown':
                if bridge.recordings and bridge.recordings.active:
                    raise ValueError('正在录制，请结束录制后再更新网页服务')
                self.send(200,dict(ok=True))
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            elif self.path == '/api/command':
                return self.send(200,bridge.send(body))
            elif self.path == '/api/recordings/start':
                return self.send(200,dict(id=bridge.start_recording(body.get('action',''))))
            elif self.path == '/api/recordings/stop':
                bridge.stop_recording()
            elif self.path == '/api/recordings/mark':
                bridge.mark_recording()
            elif self.path == '/api/recordings/export':
                identity=body.get('id','');format=body.get('format','csv')
                bridge.recordings.note(identity,body.get('note',''))
                data=bridge.recordings.export(identity,format)
                return self.send(200,data,'text/csv; charset=utf-8' if format=='csv' else 'application/json; charset=utf-8')
            else:
                return self.send(404,dict(error='not found'))
            self.send(200,dict(ok=True))
        except (ValueError,TypeError,KeyError,serial.SerialException,OSError) as exc:
            self.send(400,dict(error=str(exc)))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8771)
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
