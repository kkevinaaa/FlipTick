"""Serial/HTTP transport tests; fixtures do not implement the product state machine."""
import json
from queue import Queue, Empty
import threading
import time
from types import SimpleNamespace
import unittest
import tempfile
from recordings import Recordings
from test_recordings import sample
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import server

class FakeSerial:
    def __init__(self,*args,**kwargs):
        self.queue=Queue();self.closed=False;self.commands=[]
    def open(self):pass
    def close(self):self.closed=True
    def read_until(self,*args,**kwargs):
        try:
            item=self.queue.get(timeout=.01)
            if isinstance(item,Exception):raise item
            return item
        except Empty:return b''
    def write(self,raw):
        cmd=json.loads(raw);self.commands.append(cmd)
        response=dict(protocol=server.PROTOCOL,type='ack',id=cmd['id'],ok=cmd['cmd']!='bind')
        if cmd['cmd']=='bind':response['error']='hold_still'
        packet=(json.dumps(response)+'\n').encode()
        self.queue.put(packet[:13]);self.queue.put(packet[13:])
        return len(raw)

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.fake=FakeSerial();self.bridge=server.Bridge()
        self.serial_patch=patch.object(server.serial,'Serial',return_value=self.fake)
        self.ports_patch=patch.object(server.list_ports,'comports',return_value=[SimpleNamespace(device='COM_TEST')])
        self.serial_patch.start();self.ports_patch.start();self.bridge.connect('COM_TEST')
    def tearDown(self):
        self.bridge.disconnect();self.serial_patch.stop();self.ports_patch.stop()
    def test_split_ack_and_request_identity(self):
        self.assertTrue(self.bridge.send({'cmd':'vector','value':[0,1,0]})['ok'])
        self.assertEqual([x['id'] for x in self.fake.commands],[1,2])
    def test_expected_sleep_retains_connection_and_recovers_without_reset(self):
        generation=self.bridge.generation
        notice=dict(protocol=server.PROTOCOL,type='sleep',phase='enter',sleep_count=1,remaining_ms=5000)
        self.fake.queue.put((json.dumps(notice)+'\n').encode())
        deadline=time.monotonic()+1
        while not self.bridge.snapshot()['sleeping'] and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(self.bridge.snapshot()['connected'])
        self.assertTrue(self.bridge.snapshot()['sleeping'])
        with self.assertRaisesRegex(ValueError,'浅睡'):
            self.bridge.send({'cmd':'reset'})
        awake=dict(protocol=server.PROTOCOL,type='state',mode='real',state='Countdown',
                   mcu_sleeping=False,sleep_count=1,wake_cause=7,ms=6000)
        self.fake.queue.put((json.dumps(awake)+'\n').encode())
        deadline=time.monotonic()+1
        while self.bridge.snapshot()['sleeping'] and time.monotonic()<deadline:time.sleep(.01)
        self.assertFalse(self.bridge.snapshot()['sleeping'])
        self.assertTrue(self.bridge.snapshot()['connected'])
        self.assertEqual(self.bridge.generation,generation)
        self.assertEqual(self.bridge.snapshot()['state']['sleep_count'],1)
    def await_snapshot(self, predicate, timeout=1):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            snapshot=self.bridge.snapshot()
            if predicate(snapshot):return snapshot
            time.sleep(.01)
        self.fail('transport condition not reached')

    def test_missing_sleep_notice_reopens_same_port_without_commands_or_reset(self):
        with self.bridge.lock:
            self.bridge.state=dict(mode='real',state='Countdown',countdown_sleep_idle_seconds=5,sleep_count=4,ms=1000)
            self.bridge.last_rx=time.monotonic()
        generation=self.bridge.generation;commands=list(self.fake.commands)
        self.fake.queue.put(server.serial.SerialException('USB detached'))
        recovering=self.await_snapshot(lambda s:s['recovering'])
        self.assertTrue(recovering['connected'])
        self.assertTrue(recovering['stale'])
        self.assertFalse(recovering['sleeping']) # A missing notice is not proof of sleep.
        with self.assertRaisesRegex(ValueError,'自动恢复'):
            self.bridge.send({'cmd':'reset'})
        self.fake.queue.put((json.dumps(dict(protocol=server.PROTOCOL,type='state',
            mode='real',state='Alarm',mcu_sleeping=False,sleep_count=5,ms=9000))+'\n').encode())
        recovered=self.await_snapshot(lambda s:not s['recovering'] and s['state']['sleep_count']==5)
        self.assertEqual(recovered['port'],'COM_TEST')
        self.assertEqual(self.fake.port,'COM_TEST')
        self.assertFalse(self.fake.dtr);self.assertFalse(self.fake.rts)
        self.assertEqual(self.bridge.generation,generation)
        self.assertEqual(self.fake.commands,commands)
        self.assertFalse(any(e['kind']=='error' for e in recovered['events']))
        self.assertTrue(any('已完成浅睡' in e['text'] for e in recovered['events']))

    def test_silent_stale_usb_handle_also_recovers(self):
        with self.bridge.lock:
            self.bridge.state=dict(mode='real',state='Countdown',countdown_sleep_idle_seconds=5)
            self.bridge.last_rx=time.monotonic()-3
        self.await_snapshot(lambda s:s['recovering'],timeout=3)
        self.bridge.disconnect()
        self.assertFalse(self.bridge.snapshot()['connected'])
        self.assertFalse(self.bridge.snapshot()['recovering'])

    def test_clock_disconnect_is_not_reported_as_sleep(self):
        self.bridge.state=dict(mode='real',state='Clock',countdown_sleep_idle_seconds=5)
        self.fake.queue.put(server.serial.SerialException('unplugged'))
        snapshot=self.await_snapshot(lambda s:not s['connected'])
        self.assertFalse(snapshot['sleeping'])
        self.assertFalse(snapshot['recovering'])
        self.assertTrue(any(e['text']=='串口连接中断' for e in snapshot['events']))
    def test_fragmented_frame_and_stale_age(self):
        fixture=dict(protocol=server.PROTOCOL,type='state',mode='sim',state='Clock',revision=1,
                     ms=100,g=[0,0,1],pixels='aa'*1024,frame_on=True,frame_rotation=1,frame_seq=7)
        packet=(json.dumps(fixture)+'\n').encode()
        for i in range(0,len(packet),137):self.fake.queue.put(packet[i:i+137])
        deadline=time.monotonic()+1
        while not self.bridge.snapshot()['state'] and time.monotonic()<deadline:time.sleep(.01)
        result=self.bridge.snapshot()
        self.assertEqual(result['frame']['pixels'],'aa'*1024)
        self.assertEqual(result['frame']['rotation'],1)
        self.assertEqual(len(result['rows']),1)
        self.assertEqual(self.bridge.snapshot(result['rows'][0]['id'])['rows'],[])
        self.bridge.last_rx=time.monotonic()-2
        self.assertTrue(self.bridge.snapshot()['stale'])
    def test_motion_latest_bounded_and_independent_freshness(self):
        for n in range(700):
            packet=dict(protocol=server.PROTOCOL,type='motion',mode='real',ms=n*40,
                        calibrated_g=[0,0,1],g=[0,0,1],raw=[0,0,16384])
            self.fake.queue.put((json.dumps(packet)+'\n').encode())
        deadline=time.monotonic()+2
        while (self.bridge.motion or {}).get('ms')!=699*40 and time.monotonic()<deadline:time.sleep(.01)
        result=self.bridge.motion_snapshot()
        self.assertEqual(result['motion']['ms'],699*40)
        self.assertEqual(len(self.bridge.rows),600)
        self.assertFalse(result['stale'])
        self.assertTrue(self.bridge.snapshot()['stale'])
        self.bridge.motion_rx=time.monotonic()-1
        self.assertTrue(self.bridge.motion_snapshot()['stale'])
        self.assertTrue(self.bridge.send({'cmd':'clock','epoch':1796385900})['ok'])

    def test_board_rejection_and_disconnect(self):
        with self.assertRaisesRegex(ValueError,'放稳'):self.bridge.send({'cmd':'bind','value':'up'})
        self.bridge.disconnect()
        with self.assertRaisesRegex(ValueError,'连接'):self.bridge.send({'cmd':'reset'})
    def test_sound_command_passthrough(self):
        self.assertTrue(self.bridge.send({'cmd':'sound','volume':35})['ok'])
        self.assertEqual(self.fake.commands[-1]['volume'],35)
    def test_unknown_and_nonfinite_commands(self):
        with self.assertRaises(ValueError):self.bridge.send({'cmd':'arbitrary'})
        with self.assertRaises(ValueError):self.bridge.send({'cmd':'vector','value':[float('nan'),0,1]})

class FakeCaptureSerial(FakeSerial):
    def __init__(self):
        super().__init__();self.token=0
    def write(self,raw):
        cmd=json.loads(raw);self.commands.append(cmd)
        ack=dict(protocol=server.PROTOCOL,type='ack',id=cmd['id'],ok=True)
        if cmd['cmd']=='hello':ack['capture_schema']=1
        if cmd['cmd']=='capture':
            if cmd['enabled']:self.token+=1
            ack.update(capture_token=self.token,last_sample_seq=3 if not cmd['enabled'] else 0,capture_dropped=0,ms=100)
        self.queue.put((json.dumps(ack)+'\n').encode())
        if cmd['cmd']=='capture' and cmd['enabled']:
            packet=dict(protocol=server.PROTOCOL,type='state',ms=100,mode='real',state='Clock',input_fresh=True,capture_schema=1)
            self.queue.put((json.dumps(packet)+'\n').encode())
        elif cmd['cmd']=='capture' and self.token:
            # Tail arrives after stop ACK: it must reach the recording before close.
            for seq in (2,3):
                self.queue.put((json.dumps(dict(sample(seq,self.token),protocol=server.PROTOCOL))+'\n').encode())
        return len(raw)

class CaptureBridgeTests(unittest.TestCase):
    def test_independent_gesture_and_transition_are_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            fake=FakeCaptureSerial();store=Recordings(directory);bridge=server.Bridge(store)
            with patch.object(server.serial,'Serial',return_value=fake),patch.object(server.list_ports,'comports',return_value=[SimpleNamespace(device='COM_TEST')]):
                bridge.connect('COM_TEST')
                with bridge.lock:
                    bridge.state={'ms':50,'mode':'real','input_fresh':True};bridge.last_rx=time.monotonic()
                identity=bridge.start_recording('double tap')
                packets=[dict(protocol=server.PROTOCOL,type=kind,capture_token=fake.token,
                              sample_ms=120,decision_ms=124,tap=True,tap_started_ms=100,
                              revision=2,change='SelectDuration') for kind in ('gesture','transition')]
                for packet in packets:fake.queue.put((json.dumps(packet)+'\n').encode())
                deadline=time.monotonic()+1
                while store.snapshot()['sessions'][0]['packets']<2 and time.monotonic()<deadline:time.sleep(.01)
                bridge.stop_recording();bridge.disconnect()
                exported=json.loads(store.export(identity,'json'))['records']
                received=[x['packet'] for x in exported if x['packet']['type'] in ('gesture','transition')]
                self.assertEqual(received,packets)

    def test_record_stop_drains_tail_and_disconnect_preserves_file(self):
        with tempfile.TemporaryDirectory() as directory:
            fake=FakeCaptureSerial();store=Recordings(directory);bridge=server.Bridge(store)
            with patch.object(server.serial,'Serial',return_value=fake),patch.object(server.list_ports,'comports',return_value=[SimpleNamespace(device='COM_TEST')]):
                bridge.connect('COM_TEST')
                with bridge.lock:
                    bridge.state={'ms':50,'mode':'real','input_fresh':True};bridge.last_rx=time.monotonic()
                identity=bridge.start_recording('双轻拍')
                with self.assertRaises(ValueError):bridge.send({'cmd':'rates','oled':15,'mirror':2})
                with self.assertRaises(ValueError):bridge.send({'cmd':'sound','volume':50})
                fake.queue.put((json.dumps(dict(sample(1,fake.token),protocol=server.PROTOCOL))+'\n').encode())
                deadline=time.monotonic()+1
                while not store.snapshot()['sessions'][0]['samples'] and time.monotonic()<deadline:time.sleep(.01)
                bridge.mark_recording();bridge.stop_recording()
                meta=store.snapshot()['sessions'][0]
                self.assertEqual(meta['samples'],3)
                self.assertTrue(meta['tail_received'])
                self.assertEqual(meta['action_started_mcu_ms'],20)
                bridge.disconnect()
                self.assertEqual(json.loads(store.export(identity,'json'))['metadata']['reason'],'user')

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.url=f'http://127.0.0.1:{cls.http.server_port}'
        cls.worker=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.worker.start()
    @classmethod
    def tearDownClass(cls):cls.http.shutdown();cls.http.server_close();cls.worker.join()
    def test_assets_and_identity(self):
        for path in ['/','/app.js','/style.css','/icons.svg','/api/identity','/api/state','/api/motion']:
            with urlopen(self.url+path) as response:self.assertEqual(response.status,200)
    def test_cross_origin_rejected(self):
        request=Request(self.url+'/api/command',data=b'{"cmd":"reset"}',headers={'Content-Type':'application/json','Origin':'http://unrelated.test'})
        with self.assertRaises(HTTPError) as error:urlopen(request)
        self.assertEqual(error.exception.code,403)
    def test_shutdown_rejected_during_recording(self):
        with patch.object(server.bridge,'recordings',SimpleNamespace(active='recording')):
            request=Request(self.url+'/api/shutdown',data=b'{}',headers={'Content-Type':'application/json'})
            with self.assertRaises(HTTPError) as error:urlopen(request)
            self.assertEqual(error.exception.code,400)

if __name__=='__main__':unittest.main()
