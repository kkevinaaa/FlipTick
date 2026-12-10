import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from recordings import Recordings, FIELDS


def sample(seq, token=1):
    return dict(type='sample', capture_token=token, sample_ms=seq*20, sample_seq=seq,
                decision_ms=seq*20, state='Clock', revision=1, change='Boot',
                raw=[seq, -seq, 16384], g=[.01, -.02, 1], calibrated_g=[.02, .03, .99],
                filtered_g=[.01, .02, .98], tap=False, shake=False, capture_dropped=0)


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Recordings(self.temp.name)
    def tearDown(self):
        self.store.stop()
        self.temp.cleanup()
    def start(self):
        return self.store.start({'mode':'real','range_g':2,'odr_hz':50},'双轻拍',1)
    def test_full_recording_metadata_once_and_verbatim_vectors(self):
        identity = self.start()
        for seq in range(1, 705):
            self.store.append(sample(seq))
        self.store.mark(1000)
        self.store.note(identity,'桌垫,第一拍\n第二拍')
        self.store.stop()
        rows = list(csv.reader(io.StringIO(self.store.export(identity,'csv').decode('utf-8-sig'))))
        index = rows.index(FIELDS)
        self.assertEqual(len(rows[index+1:]),704)
        self.assertEqual(sum(bool(row) and row[0]=='# note' for row in rows),1)
        self.assertNotIn('note', rows[index])
        self.assertNotIn('action_started_utc',rows[index])
        record = dict(zip(FIELDS,rows[index+1]))
        self.assertEqual(record['raw_x'],'1')
        self.assertEqual(record['raw_y'],'-1')
        self.assertEqual(record['cal_z'],'0.99')
        exported = json.loads(self.store.export(identity,'json'))
        self.assertEqual(exported['metadata']['note'],'桌垫,第一拍\n第二拍')
        self.assertEqual(exported['metadata']['action_started_mcu_ms'],1000)
        self.assertEqual(exported['metadata']['samples'],704)
        self.assertAlmostEqual(exported['metadata']['actual_hz'],50)
        self.assertEqual(exported['records'][0]['packet'],sample(1))
    def test_tokens_gaps_and_active_export(self):
        identity = self.start()
        self.store.append(sample(1,0))
        self.store.append(sample(1))
        self.store.append(sample(4))
        with self.assertRaises(ValueError):
            self.store.export(identity,'csv')
        self.store.stop()
        meta = self.store.snapshot()['sessions'][0]
        self.assertEqual(meta['samples'],2)
        self.assertEqual(meta['sequence_gaps'],2)
        self.assertEqual(meta['max_sample_gap_ms'],60)
    def test_int_edges_survive_export_and_old_samples_stay_unknown(self):
        identity = self.start()
        first = sample(1)
        first.update(int1_configured=True, int1_level=0, int1_rise_count=2,
                     int1_fall_count=2, int1_observed_us=40000,
                     int1_last_rise_us=31001, int1_last_fall_us=32002,
                     int1_threshold_mg=256, int1_duration=0, int1_hpf_ctrl=33,
                     int1_cfg=42, int1_odr_hz=50, int1_latched=False)
        self.store.append(first)
        self.store.append(sample(2))
        self.store.stop()
        rows = list(csv.reader(io.StringIO(self.store.export(identity,'csv').decode('utf-8-sig'))))
        index = rows.index(FIELDS)
        current = dict(zip(FIELDS,rows[index+1]))
        old = dict(zip(FIELDS,rows[index+2]))
        self.assertEqual(current['int1_level'],'0')
        self.assertEqual(current['int1_rise_count'],'2')
        self.assertEqual(current['int1_last_rise_us'],'31001')
        self.assertEqual(current['int1_threshold_mg'],'256')
        self.assertEqual(old['int1_level'],'')
        self.assertEqual(old['int1_configured'],'')
        exported = json.loads(self.store.export(identity,'json'))
        self.assertEqual(exported['records'][0]['packet'],first)
    def test_interrupted_service_recovers_flushed_data(self):
        identity = self.start()
        self.store.append(sample(1))
        self.store.append(sample(2))
        self.store.file.close()
        self.store.file = None
        self.store.active = None
        with (Path(self.temp.name)/identity/'packets.jsonl').open('a') as file:
            file.write('{broken')
        recovered = Recordings(self.temp.name)
        meta = recovered.snapshot()['sessions'][0]
        self.assertEqual(meta['state'],'stopped')
        self.assertEqual(meta['reason'],'service_interrupted')
        self.assertEqual(meta['samples'],2)
        self.assertEqual(len(json.loads(recovered.export(identity,'json'))['records']),2)
    def test_note_validation_and_csv_formula_cell(self):
        identity = self.start()
        with self.assertRaises(ValueError):
            self.store.note(identity,'字'*2001)
        self.store.note(identity,'=formula')
        self.store.stop()
        rows = list(csv.reader(io.StringIO(self.store.export(identity,'csv').decode('utf-8-sig'))))
        self.assertIn(['# note',"'=formula"],rows)


if __name__ == '__main__':
    unittest.main()
