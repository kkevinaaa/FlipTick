"""Derived diagnostic figures; no smoothing, gap filling or raw-file writes."""
import csv
import json
import platform
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from analyze import ROOT, OUT, read_capture


def load(fragment):
    return read_capture(next(ROOT.glob('*'+fragment+'*.csv')))


def event_occupancy():
    output=[]
    for fragment,category in [('200924','连续敲击'),('201223','翻面回摆'),
                              ('201541','有意摇晃'),('201635','有意摇晃')]:
        meta,rows=load(fragment)
        t=np.array([r['elapsed_s'] for r in rows])
        v=np.array([[r['cal_'+a] for a in 'xyz'] for r in rows])
        dev=abs(np.linalg.norm(v,axis=1)-1)
        for r in rows:
            if not r['shake']:continue
            mask=(t<=r['elapsed_s'])&(t>r['elapsed_s']-.6)
            output.append(dict(id=meta['id'],category=category,t=r['elapsed_s'],
                               fraction=float(np.mean(dev[mask]>.15))))
    return output


def main():
    plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','DejaVu Sans'],
                         'axes.unicode_minus':False,'font.size':10})
    specs=[('201223',21.6,23.3,'A  翻面回摆：22.607秒摇晃误判，Ready → Clock',.65),
           ('200924',7.15,8.2,'B  连续敲击：7.793秒误开设置',.65),
           ('200541',1.3,1.85,'C  重双拍：第二个冲击被180ms冷却挡住',.25),
           ('200510',4.7,5.2,'D  轻双拍：后一个扰动未达到0.25g',.25)]
    fig,axes=plt.subplots(2,2,figsize=(13,7),layout='constrained')
    for ax,(fragment,lo,hi,title,threshold) in zip(axes.flat,specs):
        meta,rows=load(fragment)
        rows=[r for r in rows if lo<=r['elapsed_s']<=hi]
        t=np.array([r['elapsed_s'] for r in rows])
        mag=np.linalg.norm([[r['cal_'+a] for a in 'xyz'] for r in rows],axis=1)
        deviation=abs(mag-1)
        line=deviation.copy()
        # Gaps >30ms are not bridged by a line; actual sampled points remain visible.
        line[np.r_[False,np.diff(t)>.03]]=np.nan
        ax.plot(t,line,color='#0072B2',lw=1)
        ax.scatter(t,deviation,color='#0072B2',s=13,label='实际样本 |合量−1g|')
        ax.axhline(threshold,color='#777777',ls='--',lw=1,label=f'现有阈值 {threshold}g')
        for flag,color,label in [('tap','#009E73','板端tap'),('shake','#D55E00','板端shake')]:
            events=[r['elapsed_s'] for r in rows if r[flag]]
            for j,x in enumerate(events):ax.axvline(x,color=color,ls=':',label=label if j==0 else None)
        if fragment=='200541':
            ax.annotate('第二拍起始1.588s\n距首拍输出仅80ms',xy=(1.588,.742),
                        xytext=(1.64,1.05),arrowprops={'arrowstyle':'->','color':'#333333'},fontsize=9)
        ax.set(title=title,xlabel='本段录制内时间（秒）',ylabel='相对1g的合量偏差（g）',xlim=(lo,hi),ylim=(0,2.35))
        ax.grid(alpha=.2)
        ax.legend(loc='upper left',fontsize=8)
    fig.suptitle('整机采样证据：原始校准加速度计算，未平滑；各图时间属于不同录制',fontsize=13)
    fig.savefig(OUT/'motion_evidence.png',dpi=160)
    fig.savefig(OUT/'motion_evidence.svg')
    plt.close(fig)
    occupancy=event_occupancy()
    (OUT/'shake_occupancy.json').write_text(json.dumps(occupancy,ensure_ascii=False,indent=2),encoding='utf-8')
    fig,ax=plt.subplots(figsize=(8,4.5),layout='constrained')
    for i,category in enumerate(('连续敲击','翻面回摆','有意摇晃')):
        ys=[v['fraction'] for v in occupancy if v['category']==category]
        offsets=np.linspace(-.12,.12,len(ys))
        ax.scatter(i+offsets,ys,s=28,color=['#D55E00','#CC79A7','#0072B2'][i],marker=['x','s','o'][i],
                   label=f'{category}：{len(ys)}个原检测器事件')
    ax.axhline(.45,color='#777777',ls='--',label='探索用45%门槛，尚非固件参数')
    ax.set(xticks=[0,1,2],xticklabels=['连续敲击','翻面回摆','有意摇晃'],ylim=(0,1),
           ylabel='事件前600ms内，合量偏差>0.15g的样本比例',
           title='有意摇晃通常持续更久；一个点是事件，不是独立的人手动作')
    ax.grid(axis='y',alpha=.2);ax.legend(fontsize=8,loc='lower right')
    fig.savefig(OUT/'shake_occupancy.png',dpi=160)
    plt.close(fig)
    summary=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
    with (OUT/'recording_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['id','action','note','samples','seconds','actual_hz','sequence_gaps',
                         'capture_dropped','rail_samples','tap_events','shake_events','sha256'])
        for r in summary:
            writer.writerow([r['id'],r['action'],r['note'].strip(),r['n'],r['seconds'],r['hz'],r['sequence_gaps'],
                             r['queue_drops'],r['raw_at_rail_rows'],len(r['tap_times']),len(r['shake_times']),r['sha256']])
    (OUT/'provenance.json').write_text(json.dumps(dict(python=platform.python_version(),numpy=np.__version__,
        matplotlib=matplotlib.__version__,raw_files=len(summary),rows=sum(r['n'] for r in summary),
        transformations=['calibrated vector norm minus 1g, absolute value',
                         'sample fraction with norm deviation >0.15g in preceding 600ms',
                         'Python translation of TapDetector.h checked against all emitted tap samples'],
        source_sha256={r['file']:r['sha256'] for r in summary}),ensure_ascii=False,indent=2),encoding='utf-8')
    print('Figures and recording_summary.csv saved')
    print('Occupancy',[(category,sum(v['fraction']>=.45 for v in occupancy if v['category']==category),
                        sum(v['category']==category for v in occupancy)) for category in ('连续敲击','翻面回摆','有意摇晃')])


if __name__=='__main__':main()
