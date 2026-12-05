from pathlib import Path
import re,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8')
p=Path('README.md');s=p.read_text(encoding='utf-8');s+='''
## 当前硬件验证

屏幕采用SSD1306兼容128×64单色接口，灰色用静态网点模拟。100 kHz共享I²C已完成基本通信与显示检查；单屏400 kHz整帧传输约32.3 fps，尚未验证该速率下的共享采样。测试条件、原始日志和复现命令见[屏幕测试](experiments/03_sc7a20h_axes/OLED_BENCHMARK.md)。

硬件说明分别维护[电路设计](docs/hardware_design.md)、[BOM](docs/BOM.md)、[机械坐标](hardware/fliptick/FlipTick_mechanical_layout.md)和[布线指南](docs/pcb_layout_guide.md)。旧电源板资料保留在hardware/power_manager，勿作为整机生产文件。
''';p.write_text(s,encoding='utf-8')
p=Path('docs/BOM.md');s=p.read_text(encoding='utf-8');s=s.replace('实测兼容 SSD1306 128×64，I²C 地址 0x3C','SSD1306兼容128×64单色，0x3C，灰色用静态网点');s=s.replace('#当前原理图更新gpio10封装与-mos-核对','#gpio10封装与-mos-核对');p.write_text(s,encoding='utf-8')
for name in ['docs/firmware_decisions.md','firmware/ui/README.md','firmware/README.md']:
 p=Path(name);s=p.read_text(encoding='utf-8-sig')
 s=s.replace('128×128 为临时画布，实际屏幕分辨率、方向、灰度和驱动初始化仍需确认。','128×128是早期临时画布，尚未改为实测屏幕的128×64；该工程仅作工具练习，不作为最终布局。实屏按单色绘制，灰色用静态网点。')
 s=s.replace('真实 OLED 刷新耗时仍需测','单屏整帧约111 ms（100 kHz）/30 ms（400 kHz），集成后的调度仍需测')
 s=s.replace('UiBackend 按128×64单色驱动接入，替代未验证的SSD1327记录','UiBackend按128×64单色接入，灰色用静态网点，禁用四相位时间抖动')
 s=s.replace('真实屏幕初始化，设计时钟','屏幕SSD1306兼容128×64初始化已在实验中验证，产品后端待接入；设计时钟')
 p.write_text(s,encoding='utf-8')
# Read every authored document and report broken relative links, excluding generated and raw evidence.
paths=list(Path('.').rglob('*.md'))
paths=[p for p in paths if not any(x in p.parts for x in ['.pio','tmp','.git','.codex-attachments','.agents','.obsidian']) and p.name!='AGENTS.md']
print('Documents read:',len(paths))
for p in paths:
 s=p.read_text(encoding='utf-8-sig')
 for link in re.findall(r'\]\(([^)]+)\)',s):
  target=link.split('#')[0].split(' "')[0]
  if not target or re.match(r'(?:\w+:|/)',target):continue
  if not (p.parent/target).exists(): print('BROKEN',str(p),target)
