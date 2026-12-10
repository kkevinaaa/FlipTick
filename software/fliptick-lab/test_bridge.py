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
        try:return self.queue.get(timeout=.01)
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
