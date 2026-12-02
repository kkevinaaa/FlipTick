# FlipTick 硬件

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
