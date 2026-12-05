import re,json
from pathlib import Path
root=Path('experiments/03_sc7a20h_axes/logs/shared_i2c_20261202')
p=sorted(root.glob('*_continuous.log'))[-1]
s=p.read_text(encoding='utf-8')
for key in ['sensor_errors','oled_errors','age_ms','max_gap_ms']:
    v=[int(x) for x in re.findall(key+r'=(\d+)',s)]
    print(key,'min',min(v) if v else None,'max',max(v) if v else None,'records',len(v))
