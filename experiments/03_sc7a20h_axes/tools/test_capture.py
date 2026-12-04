import tempfile
import unittest
from pathlib import Path
import capture

class CaptureChecks(unittest.TestCase):
 def setUp(self):
  self.original=capture.PLAN;capture.PLAN=capture.SHAKE_PLAN
  self.tmp=tempfile.TemporaryDirectory();self.folder=Path(self.tmp.name)
 def tearDown(self):
  capture.PLAN=self.original;self.tmp.cleanup()
 def test_six_rounds_raw_and_calibrated(self):
  summaries=[]
  for n in range(6):
   trial=capture.Trial(self.folder,n//3,n%3+1,n+1,7,[0,0])
   for seq in range(600):trial.ingest(f'S,7,{seq},{seq*5000},1000,-48,520,4640,8,0,0,0,0,0,0')
   trial.ingest('#END,7,3000000,600,0,0,0,0,manual')
   s=trial.finish();s['accepted']=True;summaries.append(s)
   self.assertEqual(s['observed_hz'],200)
   self.assertAlmostEqual(trial.samples[0]['cal_magnitude_g'],1)
   self.assertGreater(trial.samples[0]['magnitude_g'],1.1)
  capture.save_reports(self.folder,summaries,dict(plan=capture.PLAN))
  self.assertIn('6/6',(self.folder/'report.md').read_text(encoding='utf-8'))
  self.assertEqual(len(list(self.folder.glob('*samples.csv'))),6)
  self.assertEqual([s['action'] for s in summaries],['table_shake']*3+['air_shake']*3)
 def test_interrupted_not_accepted_and_invalid_line(self):
  trial=capture.Trial(self.folder,0,1,1,7,[0,0]);trial.ingest('S,7,bad')
  result=trial.finish('interrupted')
  self.assertFalse(result['accepted']);self.assertFalse(result['complete'])
  self.assertEqual(result['parse_errors'],1)
  self.assertIn('missing_END',result['warnings'])

if __name__=='__main__':unittest.main()
