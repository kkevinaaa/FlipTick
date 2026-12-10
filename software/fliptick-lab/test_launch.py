"""Fixed-port updates, with no real process or live board mutations."""
import unittest
from unittest.mock import patch

import launch


class LauncherTests(unittest.TestCase):
    def old_info(self):
        return dict(app=launch.PROTOCOL,root=str(launch.ROOT),server_revision='old')
    def test_updates_on_same_port_and_restores_connection(self):
        calls=[]
        def request(url,path,body=None):
            calls.append((url,path,body))
            if path=='/api/recordings':return {'active':None}
            if path.startswith('/api/state'):return dict(connected=True,port='COM11',state={'mode':'real'})
            return {'ok':True}
        with patch.object(launch,'identity',return_value=self.old_info()),patch.object(launch,'request',side_effect=request),patch.object(launch,'listening',return_value=False),patch.object(launch,'start_server') as start:
            self.assertEqual(launch.ensure_server(),'http://127.0.0.1:8771')
        self.assertTrue(all(url=='http://127.0.0.1:8771' for url,_,_ in calls))
        self.assertEqual(start.call_args.args[0],'http://127.0.0.1:8771')
        self.assertIn(('http://127.0.0.1:8771','/api/shutdown',{}),calls)
        self.assertIn(('http://127.0.0.1:8771','/api/command',{'cmd':'mode','value':'real'}),calls)
    def test_recording_blocks_restart(self):
        with patch.object(launch,'identity',return_value=self.old_info()),patch.object(launch,'request',return_value={'active':'recording'}),patch.object(launch,'start_server') as start:
            with self.assertRaises(RuntimeError):launch.ensure_server()
            start.assert_not_called()
    def test_other_service_does_not_spawn_another_port(self):
        with patch.object(launch,'identity',return_value={'app':'another-app'}),patch.object(launch,'start_server') as start:
            with self.assertRaises(RuntimeError):launch.ensure_server()
            start.assert_not_called()
    def test_current_version_is_reused(self):
        with patch.object(launch,'identity',return_value={}),patch.object(launch,'compatible',return_value=True),patch.object(launch,'start_server') as start:
            self.assertEqual(launch.ensure_server(),'http://127.0.0.1:8771')
            start.assert_not_called()
