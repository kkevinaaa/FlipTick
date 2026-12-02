# FlipTick 硬件

当前整机设计在 **`fliptick/`**：`FlipTick_DualPCB_V0.1.eprj2` 为嘉立创EDA专业版可编辑工程，同目录保留图页源码、PDF、网表及审阅记录。工程已有上下板机械底图，其他器件尚未布置、未布线。

2026-12-02：USB入口新增D3=MDD SMAJ5.0A/C113952（1/K接VBUS、2/A接GND），用于额外电源瞬态抑制；GPIO10已分配给新增0603红色状态灯LED1（R23=2.2kΩ限流），J2恢复为GND/TX/RX/3V3四针，R12/R14已匹配库存0805，J4已采用用户指定的蜂鸣器参考封装（实际物料仍是12085/16Ω）。两颗MOS的厂家引脚、符号及工程库焊盘映射已核对；原理图DRC无致命/错误，仅剩库属性差异警告。最新板间方案为四根铜柱全接GND、J5/J9四芯排针线正式互连。两块65×65mm、R4板框及四角接地孔、上板居中OLED孔和J6已建立，详见[机械布局说明](fliptick/FlipTick_mechanical_layout.md)。板间J5/J9已置于两板下方，沿MH3/MH4孔中心水平线，并与J6中心竖直对齐，三个排针针序相同；其余元件由用户布置；分板原理图/网表尚未整理，不能直接导入整张系统图。蜂鸣器尺寸差异、MOS核对与未验证边界见[硬件设计说明](../docs/hardware_design.md)。

`power_manager/` 保留先前 Cube Power Manager 独立电源板的 KiCad、嘉立创文件和验证资料；本次没有把它改名为新整机板，也未修改其内容。

`references/` 为本项目参考照片和尺寸分析，含 OLED 坐标图、原始取点及旋转校正方法、蜂鸣器订单和 SC7A20H 针序核对记录。主电池接口采用 1×2、2.54 mm 通孔焊盘，1 脚 VBAT/+、2 脚 GND/−，用于直接焊线；最终钻孔和焊盘尺寸在 PCB 阶段确认。

项目及远程仓库已命名为 FlipTick：<https://github.com/kkevinaaa/FlipTick>。当前本地工作区目录仍为 `F:/Project/Imbedded/Trail-1`，避免本次操作打断已绑定的工作区路径；硬件文件名与文档使用 FlipTick。
