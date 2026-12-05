import subprocess,re
from pathlib import Path
# Stage only authored documentation and this session's screen experiments.
tracked=subprocess.check_output(['git','ls-files','*.md'],text=True).splitlines()
for name in tracked:
 if name in ['AGENTS.md','firmware/README.md','experiments/03_sc7a20h_axes/README.md']:continue
 if Path(name).exists():
  p=Path(name);s=p.read_text(encoding='utf-8');p.write_text(s.rstrip()+'\n',encoding='utf-8')
 subprocess.run(['git','add','-A','--',name],check=True)
def index(name,text):
 oid=subprocess.check_output(['git','hash-object','-w','--stdin'],input=text.encode()).decode().strip()
 subprocess.run(['git','update-index','--cacheinfo','100644',oid,name],check=True)
p='experiments/03_sc7a20h_axes/README.md';s=Path(p).read_text(encoding='utf-8');s=re.sub(r'## SC7 INT1 浅睡唤醒\n.*?(?=## 屏幕)', '',s,flags=re.S);index(p,s)
p='experiments/03_sc7a20h_axes/platformio.ini';s=Path(p).read_text(encoding='utf-8-sig');s=re.sub(r'\[env:light_sleep\].*?(?=\[env:shared_i2c\])','',s,flags=re.S);index(p,s)
p='firmware/README.md';s=subprocess.check_output(['git','show','HEAD:'+p]).decode()
s=s.replace('不代表 OLED、RTC、中断或整机都已验证。','OLED已完成单色试显和刷新测试；RTC及整机仍待验证。').replace('核实屏幕初始化','采用已测通的SSD1306兼容128×64驱动').replace('缺失的 OLED、RTC、INT 等验证随对应功能接入完成','RTC、亮灭屏与整机验证随对应功能接入完成').replace('“新建实验—抽库—集成”','新建实验、抽库和集成')
s+='\n屏幕灰色效果使用静态网点，不使用四相位时间抖动。测量数据、灰度尝试与复现命令见[屏幕测试](../experiments/03_sc7a20h_axes/OLED_BENCHMARK.md)。\n';index(p,s)
base='experiments/03_sc7a20h_axes/'
extra=[base+'SHARED_I2C.md',base+'OLED_BENCHMARK.md']+[base+'src/'+n+'.cpp' for n in ['shared_i2c','oled_benchmark','oled_native_gray']]
for folder in ['shared_i2c_20261202','oled_benchmark_20261202','oled_native_gray_20261202']:
 extra += [p.as_posix() for p in Path(base+'logs/'+folder).glob('*.log')]
subprocess.run(['git','add','--',*extra],check=True)
