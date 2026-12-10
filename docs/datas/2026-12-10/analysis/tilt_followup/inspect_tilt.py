"""Read-only replay of the latest tilt recording. No firmware mutations."""
import hashlib
import json
import math
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from analyze import ROOT,read_capture


def replay(rows,reset_ms=250):
    armed=bool(rows[0]['clock_tilt_armed']);flat=None;pending=None;since=0;events=[]
    for r in rows:
        now=r['sample_ms']
        if r['clock_tilt_deg']<0:
            armed=False;flat=None;pending=None;continue
        x,y,z=[r['filtered_'+a] for a in 'xyz']
        angle=math.degrees(math.atan2(math.hypot(x,y),-z))
        if angle<=20:
            pending=None
            if flat is None:flat=now
            if now-flat>=reset_ms:armed=True
            continue
        flat=None
        if not armed or angle<30 or angle>=60 or max(abs(x),abs(y))<min(abs(x),abs(y))*1.25:
            pending=None;continue
        direction=(0 if y>=0 else 2) if abs(y)>=abs(x) else (3 if x>=0 else 1)
        if pending!=direction:pending=direction;since=now
        if now-since<250:continue
        armed=False;pending=None
        events.append(dict(t=r['elapsed_s'],rotation=direction,angle=angle))
    return events


def main():
    path=ROOT/'fliptick-20261210_212032_03bd0f51.csv';meta,rows=read_capture(path)
    current=replay(rows);candidate=replay(rows,reset_ms=100)
    actual=[dict(t=r['elapsed_s'],rotation=r['rotation'],state=r['state']) for i,r in enumerate(rows)
            if i and r['rotation']!=rows[i-1]['rotation']]
    result=dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                samples=len(rows),duration_s=rows[-1]['elapsed_s'],
                current_replay=current,reset100_replay=candidate,actual_changes=actual)
    (HERE/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','DejaVu Sans'],'axes.unicode_minus':False})
    subset=[r for r in rows if 11.5<=r['elapsed_s']<=20.2]
    t=[r['elapsed_s'] for r in subset]
    angle=[math.degrees(math.atan2(math.hypot(r['filtered_x'],r['filtered_y']),-r['filtered_z'])) for r in subset]
    fig,axes=plt.subplots(2,1,sharex=True,figsize=(10,5.5),layout='constrained')
    axes[0].plot(t,angle,color='#0072B2',label='板端低通向量计算倾角')
    axes[0].axhline(30,color='#D55E00',ls='--',label='触发30°')
    axes[0].axhline(20,color='#777777',ls=':',label='回正20°')
    axes[0].axvspan(12.857,13.017,color='#009E73',alpha=.2,label='20°内仅160ms')
    axes[0].set(ylabel='从平放起算倾角（°）',ylim=(0,60));axes[0].legend(fontsize=8)
    axes[1].step(t,[r['rotation'] for r in subset],where='post',color='#0072B2',label='实际显示方向编号')
    axes[1].step(t,[int(r['clock_tilt_armed']) for r in subset],where='post',color='#D55E00',ls='--',label='允许换向 armed（0/1）')
    axes[1].set(xlabel='本段录制内时间（秒）',ylabel='方向编号／允许状态',ylim=(-.15,3.2),yticks=[0,1,2,3]);axes[1].legend(fontsize=8)
    for ax in axes:ax.grid(alpha=.2)
    fig.suptitle('回正停留不足使下一次倾斜长期被锁住；原始采样不补点')
    fig.savefig(HERE/'rearm_evidence.png',dpi=150);plt.close(fig)


if __name__=='__main__':main()
