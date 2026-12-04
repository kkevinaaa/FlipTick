"""Serial/HTTP transport tests; fixtures do not implement the product state machine."""
import json
from queue import Queue, Empty
import threading
import time
from types import SimpleNamespace
import unittest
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
    def test_unknown_and_nonfinite_commands(self):
        with self.assertRaises(ValueError):self.bridge.send({'cmd':'arbitrary'})
        with self.assertRaises(ValueError):self.bridge.send({'cmd':'vector','value':[float('nan'),0,1]})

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

if __name__=='__main__':unittest.main()
