"""Read-only firmware capture audit; run from the repository root. No interpolation."""
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parents[2]
OUT = ROOT / 'analysis'


def read_capture(path):
    meta, rows = {}, []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.reader(stream, strict=True)
        for row in reader:
            if not row:
                break
            assert len(row) == 2 and row[0].startswith('# ')
            key, value = row[0][2:], row[1]
            meta[key] = json.loads(value) if key == 'context' else value
        header = next(reader)
        assert len(header) == len(set(header))
        for row in reader:
            assert len(row) == len(header), (path.name, len(row))
            converted = {}
            for key, value in zip(header, row):
                if value.startswith("'"):
                    value = value[1:]
                if value in ('True', 'False'):
                    converted[key] = value == 'True'
                else:
                    try:
                        converted[key] = float(value)
                    except ValueError:
                        converted[key] = value
            rows.append(converted)
    return meta, rows


def brief(row):
    return {k: row[k] for k in ('elapsed_s', 'sample_ms', 'decision_ms', 'state', 'change',
            'revision', 'face', 'candidate', 'axis', 'rotation', 'tap', 'shake', 'activity',
            'display_on', 'alarm_enabled', 'armed')}


def runs(rows, key):
    return [brief(r) for i, r in enumerate(rows) if i == 0 or r[key] != rows[i-1][key]]


def analyze(path):
    meta, rows = read_capture(path)
    assert rows
    times = np.array([r['sample_ms'] for r in rows])
    seq = np.array([r['sample_seq'] for r in rows])
    vectors = np.array([[r['cal_'+a] for a in 'xyz'] for r in rows])
    raw = np.array([[r['raw_'+a] for a in 'xyz'] for r in rows])
    mag = np.linalg.norm(vectors, axis=1)
    deviation = abs(mag - 1)
    dt = np.diff(times)
    peaks = np.flatnonzero((deviation > .65) & np.r_[True, deviation[:-1] <= .65])
    tap_idx = [i for i, r in enumerate(rows) if r['tap']]
    shake_idx = [i for i, r in enumerate(rows) if r['shake']]
    # Compare to original disk journal only when IDs, raw values and sample times match.
    journal = REPO / 'software/fliptick-lab/captures' / meta['id'] / 'packets.jsonl'
    events, source_match = [], None
    if journal.is_file():
        records = [json.loads(line) for line in journal.read_text(encoding='utf-8').splitlines()]
        samples = [r['packet'] for r in records if r['packet'].get('type') == 'sample']
        source_match = len(samples) == len(rows) and all(
            p['sample_ms'] == r['sample_ms'] and all(p['raw'][j] == r['raw_'+a]
            for j, a in enumerate('xyz')) for p, r in zip(samples, rows))
        if source_match:
            for record in records:
                p = record['packet']
                if p.get('type') in ('transition', 'gesture', 'mark'):
                    p = dict(p)
                    p['elapsed_s'] = (p.get('sample_ms', times[0])-times[0])/1000
                    events.append(p)
    result = dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        id=meta['id'], action=meta['action'], note=meta['note'], marked=bool(meta['action_started_utc']),
        n=len(rows), seconds=float((times[-1]-times[0])/1000),
        hz=float((len(rows)-1)*1000/(times[-1]-times[0])),
        dt_ms=dict(zip(('min','median','p99','max'), map(float, (dt.min(), np.median(dt), np.quantile(dt,.99),dt.max())))),
        nonpositive_dt=int(sum(dt<=0)), sequence_gaps=int(sum(np.maximum(0,np.diff(seq)-1))),
        queue_drops=max(r['capture_dropped'] for r in rows),
        errors={k:[min(r[k] for r in rows),max(r[k] for r in rows)] for k in ('sensor_errors','oled_errors')},
        missing={k:sum(r[k]=='' for r in rows) for k in rows[0] if any(r[k]=='' for r in rows)},
        nonfinite=sum(not math.isfinite(v) for r in rows for v in r.values() if isinstance(v,float)),
        raw_at_rail_rows=int(sum(np.any((raw<=-32752)|(raw>=32752),axis=1))),
        mag_quantiles=dict(zip(('min','p01','p50','p99','max'),map(float,np.quantile(mag,[0,.01,.5,.99,1])))),
        states=dict(Counter(r['state'] for r in rows)),
        tap_times=[rows[i]['elapsed_s'] for i in tap_idx], shake_times=[rows[i]['elapsed_s'] for i in shake_idx],
        high_peak_times=[float((times[i]-times[0])/1000) for i in peaks],
        revisions=runs(rows,'revision'), display_changes=runs(rows,'display_on'),
        sound_changes=runs(rows,'alarm_enabled'), rotation_changes=runs(rows,'rotation'),
        context=meta['context'], source_journal_matches=source_match, events=events)
    return result


def main():
    results = [analyze(p) for p in sorted(ROOT.glob('*.csv'))]
    (OUT/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    for r in results:
        print(json.dumps({k:r[k] for k in ('id','action','note','n','seconds','hz','sequence_gaps',
            'queue_drops','raw_at_rail_rows','source_journal_matches','tap_times','shake_times')},ensure_ascii=False))
        print('  transitions:',[(round(v['elapsed_s'],3),v['state'],v['change'],int(v['face']),bool(v['shake'])) for v in r['revisions']])
        print('  display:',[(round(v['elapsed_s'],3),v['display_on']) for v in r['display_changes']])
        print('  sound:',[(round(v['elapsed_s'],3),v['alarm_enabled']) for v in r['sound_changes']])
    print('TOTAL',len(results),sum(r['n'] for r in results),sum(r['seconds'] for r in results))


if __name__ == '__main__':
    main()
