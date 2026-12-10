"""Latest side-double-tap audit; preserves the earlier four-capture analysis."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from analyze import ROOT,read_capture,analyze
from replay import replay


def main():
    path=ROOT/'fliptick-20261210_212410_1ecdeb8a.csv';meta,rows=read_capture(path)
    audit=analyze(path);rep=replay(rows,onset_debounce=True,max_pulse=160)
    observed=[r['elapsed_s'] for r in rows if r['tap']]
    assert len(observed)==len(rep['times']) and all(abs(a-b)<.003 for a,b in zip(observed,rep['times']))
    v=np.array([[r['cal_'+a] for a in 'xyz'] for r in rows])
    f=np.array([[r['filtered_'+a] for a in 'xyz'] for r in rows])
    t=np.array([r['elapsed_s'] for r in rows]);dev=abs(np.linalg.norm(v,axis=1)-1)
    residual=np.linalg.norm(v-f,axis=1)
    windows=[]
    for lo,hi in [(4.20,4.65),(5.10,5.60),(10.25,10.75),(14.30,14.80)]:
        indices=np.flatnonzero((t>=lo)&(t<=hi));peak=max(indices,key=lambda i:residual[i])
        windows.append(dict(start=lo,end=hi,max_mag_deviation=float(max(dev[indices])),
            max_vector_residual=float(residual[peak]),mag_deviation_at_residual_peak=float(dev[peak]),
            peak_time=float(t[peak]),tap_times=[r['elapsed_s'] for r in rows if lo<=r['elapsed_s']<=hi and r['tap']]))
    result=dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        samples=len(rows),seconds=audit['seconds'],hz=audit['hz'],dt_ms=audit['dt_ms'],
        errors=audit['errors'],sequence_gaps=audit['sequence_gaps'],queue_drops=audit['queue_drops'],
        source_journal_matches=audit['source_journal_matches'],tap_times=observed,
        transitions=audit['revisions'],shake_times=audit['shake_times'],
        user_label='User confirmed the shake near 8-9 seconds was intentional cancellation.',
        quiet_rejections_outside_shake=[e for e in rep['trace'] if e['reason']=='no_prequiet' and not 8.2<=e['t']<=9.3],
        direction_rejections_outside_shake=[e for e in rep['trace'] if e['reason']=='direction_reject' and not 8.2<=e['t']<=9.3],
        current_replay=rep,missed_windows=windows)
    (HERE/'latest_side_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('samples','seconds','hz','tap_times','shake_times','missed_windows')},ensure_ascii=False))


if __name__=='__main__':main()
