from pathlib import Path
import re
p=Path('docs/pcb_layout_guide.md');s=p.read_text();s=s.replace('C10/C11 建议分配到上板','C10/C11 已分配到上板').replace('上板 C10/C11 是明确的分板建议；当前仍是整机系统原理图，不能把已导入底板的全部器件默认留在底板。','上板原理图已包含J6、J9、C10、C11；按分板网表同步PCB。');p.write_text(s,encoding='utf-8')
p=Path('hardware/fliptick/FlipTick_mechanical_layout.md');s=p.read_text();s=re.sub(r'PCB 未布线、未完成与分板原理图的同步。.*?(?=\n\n|\Z)','分板后，上板已同步网表；后续摆件和布线完成后重新运行DRC。X1的308/P1.1封装、蜂鸣器实物尺寸和铜柱接地仍需检查。',s,flags=re.S);s=s.replace('此前5mm方案已替代，5.5mm方案未实施，过程中R6方案已恢复R4。','').replace('此前段落中的空原理图与未分板状态为历史记录。','');p.write_text(s,encoding='utf-8')
p=Path('docs/Logs/Power_Supply.md');s=p.read_text();p.write_text('> 历史资料：本文记录旧 Cube Power Manager 电源板，包括MOS脚号错误及修复。本版电路以[硬件设计](../hardware_design.md)为准。\n\n'+s,encoding='utf-8')
p=Path('experiments/03_sc7a20h_axes/README.md');s=p.read_text();s=s.replace('此处为面包板的新增实验接法，不修改当前 PCB 的 J8 选择设计。','此处是双路中断实验接法；产品PCB采用INT1直连GPIO1，已取消J8。').replace('屏幕驱动及分辨率等待实物试显确认。','SSD1306兼容128×64模式已试显通过。').replace('当前板上保留bus_diagnostic可视化固件，只有INT1接GPIO1。','运行面板时烧录bus_diagnostic固件，INT1接GPIO1。');p.write_text(s,encoding='utf-8')
