from pathlib import Path
import re,subprocess
root=Path.cwd()
files=[Path(s) for s in subprocess.check_output(['git','ls-files','*.md'],text=True).splitlines() if s!='AGENTS.md']
# Keep a pre-edit copy of authored docs locally, including pre-existing changes.
out=Path('tmp/docs_before_cleanup');out.mkdir(parents=True,exist_ok=True)
for p in files:
 q=out/p;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(p.read_bytes())
# Consolidate the current design, removing superseded append-only revisions.
p=Path('docs/hardware_design.md');s=p.read_text(encoding='utf-8')
tail=s[s.index('## 手工装配'):s.index('## 2026-12-01 蜂鸣器元件定型更新')]
assembly=tail.split('当前测试板是 SuperMini')[0].replace('## 手工装配、低电行为与 NFC 讨论更新','## 装配与后续功能')
buzzer=s[s.index('最终 Q2 采用'):s.index('## 2026-12-01 已验证接线同步')]
s=s[:s.index('## 2026-12-01 原理图初稿')]
s=re.sub(r'早先五针接口修改时：.*?\n\n','',s,flags=re.S)
s=s.replace('## 原理图更新：GPIO10、封装与 MOS 核对','## GPIO10、封装与 MOS 核对')
s=re.sub(r'2026-12-02：先完成以下原理图修改.*?\n\n','X1 的 308/P1.1 封装仍待核对。\n\n',s,flags=re.S)
s=s.replace('屏幕电源暂按 3.3 V 规划','屏幕采用已测通的 3.3 V 供电')
s+='''## 显示与 I²C 实测结论

屏幕按 SSD1306 兼容的 128×64 单色接口开发，地址 0x3C，灰色用静态网点模拟。2026-12-02，屏幕与 SC7A20H（0x18）在 3V3、100 kHz 下共用 GPIO4/SDA、GPIO5/SCL，用户确认显示完整且数值随姿态变化；记录内读写错误为 0，连续测试按用户要求提前结束。

屏幕单独整帧传输率为 100 kHz 下 8.929 fps、400 kHz 下 32.257 fps。四相位时间抖动约 7.9 Hz，用户反馈明显闪烁，不用于产品。SSD1327 原生灰度的 64 行和 128 行配置均显示异常；未确认芯片原厂型号。条件、原始记录和复现方法见 [屏幕测试](../experiments/03_sc7a20h_axes/OLED_BENCHMARK.md)。400 kHz 共享采样、上升沿和整机功耗仍需验证。

R18/R19 保留 4.7 kΩ 焊盘，默认不装（DNP）。本次面包板没有另加这两颗上拉；正式板根据模块已有电阻和总线波形决定是否实装。

## 蜂鸣器与传感器连接

'''+buzzer+'''
J7 的项目编号从模块 VCC 端起：1=3V3、2=GND、3=SCK/SCL→GPIO5、4=SDO/SDI→GPIO4、5=SDI不接、6=CSB经R22（10 kΩ）上拉3V3、7=INT1→GPIO1、8=INT2不接。J8选择排针已删除。J7采用PM254V-11-08-H85（C46595973）排母参考封装，针距和高度按实物复核。模块针序证据见[传感器参考](../hardware/references/sc7a20h/README.md)。

'''+assembly+'''
## USB 电源保护与布线规则

D3为MDD SMAJ5.0A/C113952，SMA_L4.4-W2.6-LS5.0-RD封装，1/K接VBUS、2/A接GND。它补充电源瞬态抑制，D+/D−仍由U5保护。5 V是反向截止电压，额定峰值条件下钳位规格为9.2 V；AP2112输入绝对最大值6.5 V、TP4054为7 V。整机浪涌残余电压和持续过压保护未验证。

供电网络默认20 mil（0.508 mm），其他网络10 mil（0.254 mm）；规则随eprj2工程保存。成员和摆件要求见[布线指南](pcb_layout_guide.md)。
'''
p.write_text(s,encoding='utf-8')
# Superseded schematic review duplicates design and mechanical documents.
old=Path('hardware/fliptick/FlipTick_DualPCB_V0.1_review.md');old.unlink()
for p in files:
 if not p.exists():continue
 s=p.read_text(encoding='utf-8-sig')
 if 'FlipTick_DualPCB_V0.1_review.md' in s:
  s=re.sub(r'\[([^\]]*)\]\([^)]*FlipTick_DualPCB_V0.1_review.md[^)]*\)',lambda m:'[硬件设计]('+str(Path(__import__('os').path.relpath(root/'docs/hardware_design.md',p.parent))).replace('\\','/')+')',s)
 # Edit prose, preserving fenced code, links, quoted evidence and data tables.
 lines=[];fence=False
 for line in s.splitlines():
  if line.startswith('```'):fence=not fence
  if not fence and not line.startswith(('>','|')) and not re.search(r'\]\(|https?://',line):
   line=line.replace('值得注意的是','').replace('需要指出的是','').replace('为了实现这一目标','为此').replace('尚未闭环','尚未验证').replace('需要闭环','需要验证')
   line=line.replace('—','，').replace('–','至')
  lines.append(line)
 p.write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')
# Current hardware index replaces the repeated chronological review.
Path('hardware/README.md').write_text('''# FlipTick 硬件

嘉立创 EDA 专业版工程为 [FlipTick_DualPCB_V0.1.eprj2](fliptick/FlipTick_DualPCB_V0.1.eprj2)，同目录保留源码、PDF和网表。上下板已建立机械底图，用户继续摆件与布线；生产前重新导出并运行DRC。

| 文档 | 内容 |
|---|---|
| [硬件设计](../docs/hardware_design.md) | 电路连接、MOS方向、显示规格、装配选项及待测项目 |
| [BOM](../docs/BOM.md) | 物料、封装、库存来源及默认不装项 |
| [机械布局](fliptick/FlipTick_mechanical_layout.md) | 板框、孔位、排针顺序及天线净空 |
| [布线指南](../docs/pcb_layout_guide.md) | 功能分区、阻容位置和线宽规则 |
| [参考资料](references/README.md) | 实物照片、尺寸计算和模块针序 |

屏幕采用SSD1306兼容128×64单色接口，灰色用静态网点模拟。实测条件与原始数据见[屏幕测试](../experiments/03_sc7a20h_axes/OLED_BENCHMARK.md)。

`power_manager/` 是旧电源板资料，故障与修复记录见[历史电源测试](../docs/Logs/Power_Supply.md)。它不作为本版整机生产文件。项目仓库为[kkevinaaa/FlipTick](https://github.com/kkevinaaa/FlipTick)。
''',encoding='utf-8')
# Correct obsolete guidance without changing mechanical numbers.
p=Path('docs/pcb_layout_guide.md');s=p.read_text();s=s.replace('C10/C11 建议分配到上板','C10/C11 已分配到上板').replace('上板 C10/C11 是明确的分板建议；当前仍是整机系统原理图，不能把已导入底板的全部器件默认留在底板。','上板原理图已包含J6、J9、C10、C11；按分板网表同步PCB。');p.write_text(s,encoding='utf-8')
p=Path('hardware/fliptick/FlipTick_mechanical_layout.md');s=p.read_text();s=re.sub(r'PCB 未布线、未完成与分板原理图的同步。.*?(?=\n\n|\Z)','分板后，上板已同步网表；后续摆件和布线完成后重新运行DRC。X1的308/P1.1封装、蜂鸣器实物尺寸和铜柱接地仍需检查。',s,flags=re.S);s=s.replace('此前5mm方案已替代，5.5mm方案未实施，过程中R6方案已恢复R4。','').replace('此前段落中的空原理图与未分板状态为历史记录。','');p.write_text(s,encoding='utf-8')
p=Path('docs/Logs/Power_Supply.md');s=p.read_text();p.write_text('> 历史资料：本文记录旧 Cube Power Manager 电源板，包括MOS脚号错误及修复。本版电路以[硬件设计](../hardware_design.md)为准。\n\n'+s,encoding='utf-8')
p=Path('experiments/03_sc7a20h_axes/README.md');s=p.read_text();s=s.replace('此处为面包板的新增实验接法，不修改当前 PCB 的 J8 选择设计。','此处是双路中断实验接法；产品PCB采用INT1直连GPIO1，已取消J8。').replace('屏幕驱动及分辨率等待实物试显确认。','SSD1306兼容128×64模式已试显通过。').replace('当前板上保留bus_diagnostic可视化固件，只有INT1接GPIO1。','运行面板时烧录bus_diagnostic固件，INT1接GPIO1。');p.write_text(s,encoding='utf-8')
