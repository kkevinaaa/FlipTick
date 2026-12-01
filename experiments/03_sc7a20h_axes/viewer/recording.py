"""Disk-backed, unfiltered recording, independent of the browser's rolling window."""
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import threading
import time
import uuid

FIELDS = ['time_s', 'stream_time_s', 'seq', 'mcu_ms', 'raw_x', 'raw_y', 'raw_z',
          'x_g', 'y_g', 'z_g', 'int1', 'int1_rises', 'status',
          'status_errors', 'xyz_errors', 'sequence_gaps', 'parse_errors']

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')

class Recordings:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.sessions = {}
        self.active = None
        self.file = None
        for path in self.root.glob('*/metadata.json'):
            try:
                meta = json.loads(path.read_text(encoding='utf-8'))
                if meta['id'] != path.parent.name:
                    continue
                # Recover the actually flushed samples after an interrupted service.
                if meta['state'] == 'recording':
                    with (path.parent / 'samples.csv').open(encoding='utf-8', newline='') as source:
                        rows = csv.DictReader(source)
                        count = 0
                        last = None
                        for row in rows:
                            if None in row.values():
                                break
                            last = row
                            count += 1
                    meta.update(state='stopped', reason='service_interrupted', samples=count,
                                duration=float(last['time_s']) if last else 0, ended_utc=None)
                self.sessions[meta['id']] = meta
                self._save(meta)
            except (OSError, ValueError, KeyError):
                continue

    def _save(self, meta):
        path = self.root / meta['id'] / 'metadata.json'
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(path)

    def snapshot(self):
        with self.lock:
            return {'active': self.active,
                    'sessions': [dict(m) for m in sorted(self.sessions.values(),
                                  key=lambda m: m['id'], reverse=True)]}

    def start(self, port):
        with self.lock:
            if self.active:
                raise ValueError('已有录制正在进行')
            identity = datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8]
            folder = self.root / identity
            folder.mkdir()
            meta = dict(id=identity, state='recording', reason='', samples=0, duration=0,
                        started_utc=utc_now(), ended_utc=None, note='', port=port,
                        sensor='SC7A20H', odr_hz=200, poll_us=3000, range_g=8,
                        raw_per_g=4096, calibrated=False)
            self.file = (folder / 'samples.csv').open('w', encoding='utf-8', newline='')
            self.writer = csv.writer(self.file)
            self.writer.writerow(FIELDS)
            self.file.flush()
            self._save(meta)
            self.sessions[identity] = meta
            self.active = identity
            self.first_t = None
            self.last_flush = time.monotonic()
            return identity

    def append(self, row, state):
        with self.lock:
            if not self.active:
                return
            meta = self.sessions[self.active]
            if self.first_t is None:
                self.first_t = row['t']
            elapsed = round(row['t'] - self.first_t, 6)
            try:
                self.writer.writerow([elapsed, round(row['t'], 6), row['seq'], row['mcu_ms'],
                    *row['raw'], *row['g'], row['int1'], row['rises'], row['status'],
                    state['status_errors'], state['xyz_errors'], state['sequence_gaps'], state['parse_errors']])
                meta.update(samples=meta['samples'] + 1, duration=elapsed)
                if time.monotonic() - self.last_flush >= 1:
                    self.file.flush()
                    self.last_flush = time.monotonic()
            except OSError:
                self._stop('write_error')

    def _stop(self, reason):
        if not self.active:
            return
        meta = self.sessions[self.active]
        self.active = None
        try:
            self.file.close()
        except OSError:
            reason = 'write_error'
        self.file = None
        meta.update(state='stopped', reason=reason, ended_utc=utc_now())
        try:
            self._save(meta)
        except OSError:
            meta['reason'] = 'write_error'

    def stop(self, reason='user'):
        with self.lock:
            self._stop(reason)

    def note(self, identity, note):
        with self.lock:
            if identity not in self.sessions:
                raise ValueError('录制不存在')
            if not isinstance(note, str) or len(note) > 500:
                raise ValueError('备注最多500字')
            self.sessions[identity]['note'] = note
            self._save(self.sessions[identity])

    def export(self, identity):
        with self.lock:
            if identity not in self.sessions:
                raise ValueError('录制不存在')
            meta = dict(self.sessions[identity])
            if meta['state'] == 'recording':
                raise ValueError('请先结束录制')
        # Note is a plain-text CSV cell; prevent spreadsheet formula execution.
        note = meta['note']
        if note.lstrip().startswith(('=', '+', '-', '@')) or note.startswith(('\t', '\r', '\n')):
            note = "'" + note
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        # Excel's delimiter hint, followed by metadata once and then the sample table.
        output.write('sep=,\r\n')
        header = dict(format_version='fliptick-sc7-v2', recording_name='SC7 '+identity,
                      recording_id=identity, started_utc=meta['started_utc'],
                      ended_utc=meta.get('ended_utc') or '', end_reason=meta['reason'],
                      note=note, samples=meta['samples'], duration_s=meta['duration'],
                      sensor=meta['sensor'], port=meta['port'], odr_hz=meta['odr_hz'],
                      poll_us=meta['poll_us'], range_g=meta['range_g'],
                      raw_per_g=meta['raw_per_g'], calibrated='false')
        for key,value in header.items():writer.writerow(['# '+key,value])
        writer.writerow([])
        writer.writerow(FIELDS)
        with (self.root / identity / 'samples.csv').open(encoding='utf-8', newline='') as source:
            reader = csv.DictReader(source)
            for index, row in enumerate(reader):
                if index >= meta['samples'] or None in row.values():
                    break
                writer.writerow([row[k] for k in FIELDS])
        return output.getvalue().encode('utf-8-sig')
