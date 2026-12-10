"""Lab packet journal: recording lifetime is independent of browser polling."""
import csv
from datetime import datetime, timezone, timedelta
import io
import json
from pathlib import Path
import threading
import uuid


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


SCALARS = ['sample_ms', 'decision_ms', 'observed_ms', 'sample_seq', 'state', 'revision',
           'change', 'face', 'candidate', 'input_face', 'axis', 'rotation', 'remaining_ms', 'display_on',
           'armed', 'input_fresh', 'activity', 'tap', 'shake', 'settled', 'pose_unstable',
           'stable_ms', 'sensor_errors', 'oled_errors', 'capture_dropped',
           'alarm_enabled', 'sound_notice', 'buzzer_on', 'buzzer_duty',
           'tap_started_ms', 'shake_fraction', 'shake_reversals',
           'clock_tilt_deg', 'clock_tilt_candidate', 'clock_tilt_armed',
           'repeat_available', 'repeat_face', 'repeat_duration_ms',
           'tap_vector_g', 'tap_detector_phase',
           'int1_configured', 'int1_level', 'int1_rise_count', 'int1_fall_count',
           'int1_observed_us', 'int1_last_rise_us', 'int1_last_fall_us',
           'int1_threshold_mg', 'int1_duration', 'int1_hpf_ctrl', 'int1_cfg',
           'int1_odr_hz', 'int1_latched',
           'countdown_sleep_idle_seconds','mcu_sleeping','sleep_count','sleep_error',
           'wake_cause','sleep_entered_ms','sleep_woke_ms','sleep_duration_us',
           'sleep_gpio_before','sleep_gpio_after','sleep_remaining_before_ms',
           'sleep_remaining_after_ms','sleep_gpio_probe','wake_guard','wake_only']
VECTORS = [('raw', 'raw'), ('g', 'g'), ('calibrated_g', 'cal'), ('filtered_g', 'filtered')]
FIELDS = ['elapsed_s', 'host_utc'] + [f'{prefix}_{axis}' for _, prefix in VECTORS for axis in 'xyz'] + SCALARS


class Recordings:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.active = self.file = None
        self.sessions = {}
        for path in self.root.glob('*/metadata.json'):
            try:
                meta = json.loads(path.read_text(encoding='utf-8'))
                if meta['id'] != path.parent.name:
                    continue
                if meta['state'] == 'recording':
                    # Recompute counters from complete, flushed JSON lines after a crash.
                    meta.update(samples=0, packets=0, first_sample_ms=None, last_sample_ms=None,
                                last_sample_seq=None, sequence_gaps=0, max_sample_gap_ms=0,
                                capture_dropped=0)
                    for record in self._records(meta['id']):
                        self._count(meta, record['packet'])
                    meta.update(state='stopped', reason='service_interrupted', ended_utc=None)
                    self._save(meta)
                self.sessions[meta['id']] = meta
            except (OSError, ValueError, KeyError, TypeError):
                continue

    def _save(self, meta):
        path = self.root / meta['id'] / 'metadata.json'
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(path)

    def _records(self, identity):
        with (self.root / identity / 'packets.jsonl').open(encoding='utf-8') as source:
            for line in source:
                try:
                    yield json.loads(line)
                except ValueError:
                    break

    def _count(self, meta, packet):
        meta['packets'] += 1
        if packet.get('type') != 'sample':
            return
        stamp, seq = packet['sample_ms'], packet['sample_seq']
        if meta['first_sample_ms'] is None:
            meta['first_sample_ms'] = stamp
        previous = meta['last_sample_seq']
        if previous is not None:
            meta['sequence_gaps'] += max(0, seq - previous - 1)
            meta['max_sample_gap_ms'] = max(meta['max_sample_gap_ms'], stamp - meta['last_sample_ms'])
        meta['last_sample_ms'], meta['last_sample_seq'] = stamp, seq
        meta['samples'] += 1
        meta['capture_dropped'] = max(meta['capture_dropped'], packet.get('capture_dropped', 0))

    def snapshot(self):
        with self.lock:
            result = []
            for meta in sorted(self.sessions.values(), key=lambda m: m['id'], reverse=True):
                value = dict(meta)
                span = (meta['last_sample_ms'] or 0) - (meta['first_sample_ms'] or 0)
                value['duration_s'] = max(0, span) / 1000
                value['actual_hz'] = (meta['samples'] - 1) * 1000 / span if span > 0 else 0
                result.append(value)
            return {'active': self.active, 'sessions': result}

    def start(self, context, action, token):
        if not isinstance(action, str) or len(action) > 80:
            raise ValueError('动作名称过长')
        with self.lock:
            if self.active:
                raise ValueError('已有录制正在进行')
            identity = datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:8]
            folder = self.root / identity
            folder.mkdir()
            meta = dict(id=identity, state='recording', started_utc=utc_now(), ended_utc=None,
                        action=action, action_started_utc=None, action_started_mcu_ms=None,
                        note='', context=context, capture_token=token, samples=0, packets=0,
                        first_sample_ms=None, last_sample_ms=None, last_sample_seq=None,
                        sequence_gaps=0, max_sample_gap_ms=0, capture_dropped=0, reason='')
            self._save(meta)
            self.file = (folder / 'packets.jsonl').open('w', encoding='utf-8', buffering=1)
            self.sessions[identity] = meta
            self.active = identity
            return identity

    def append(self, packet):
        with self.lock:
            if not self.active:
                return
            meta = self.sessions[self.active]
            if 'capture_token' in packet and packet['capture_token'] != meta['capture_token']:
                return
            record = {'host_utc': utc_now(), 'packet': packet}
            try:
                self.file.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
                self._count(meta, packet)
            except (OSError, ValueError, KeyError, TypeError):
                self.stop('write_error')

    def mark(self, sample_ms):
        with self.lock:
            if not self.active:
                raise ValueError('没有正在进行的录制')
            meta = self.sessions[self.active]
            meta.update(action_started_utc=utc_now(), action_started_mcu_ms=sample_ms)
            self.append({'type': 'mark', 'label': 'action_start', 'sample_ms': sample_ms})
            self._save(meta)

    def stop(self, reason='user', **extra):
        with self.lock:
            if not self.active:
                return
            meta = self.sessions[self.active]
            self.active = None
            try:
                self.file.close()
            except OSError:
                reason = 'write_error'
            self.file = None
            meta.update(state='stopped', reason=reason, ended_utc=utc_now(), **extra)
            try:
                self._save(meta)
            except OSError:
                meta['reason'] = 'write_error'

    def note(self, identity, note):
        if not isinstance(note, str) or len(note) > 2000:
            raise ValueError('备注最多2000字')
        with self.lock:
            if identity not in self.sessions:
                raise ValueError('录制不存在')
            self.sessions[identity]['note'] = note
            self._save(self.sessions[identity])

    def export(self, identity, format):
        with self.lock:
            if identity not in self.sessions:
                raise ValueError('录制不存在')
            meta = next(m for m in self.snapshot()['sessions'] if m['id'] == identity)
            if meta['state'] == 'recording':
                raise ValueError('请先停止录制')
        records = self._records(identity)
        if format == 'json':
            return json.dumps({'format': 'fliptick-lab-capture-v1', 'metadata': meta,
                               'records': list(records)}, ensure_ascii=False, indent=2).encode('utf-8')
        if format != 'csv':
            raise ValueError('导出格式无效')
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        def cell(value):
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
                value = "'" + value
            return value
        writer.writerow(['# format', 'fliptick-lab-capture-v1'])
        for key in ('started_utc', 'action_started_utc', 'ended_utc'):
            stamp = meta.get(key)
            writer.writerow(['# ' + key.replace('_utc','_beijing'),
                             datetime.fromisoformat(stamp).astimezone(timezone(timedelta(hours=8))).isoformat() if stamp else ''])
        for key, value in meta.items():
            writer.writerow(['# ' + key, cell(value)])
        writer.writerow([])
        writer.writerow(FIELDS)
        for record in records:
            packet = record['packet']
            if packet.get('type') != 'sample':
                continue
            values = [(packet['sample_ms'] - meta['first_sample_ms']) / 1000, record['host_utc']]
            for key, _ in VECTORS:
                values.extend(packet.get(key, ['', '', '']))
            values.extend(packet.get(key, '') for key in SCALARS)
            writer.writerow([cell(v) for v in values])
        return output.getvalue().encode('utf-8-sig')
