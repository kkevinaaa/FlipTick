# FlipTick 硬件

当前整机设计在 **`fliptick/`**：`FlipTick_DualPCB_V0.1.eprj2` 为嘉立创EDA专业版可编辑工程，同目录保留图页源码、PDF、网表及审阅记录。当前是上下板系统原理图初稿，PCB 尚未布局。

`power_manager/` 保留先前 Cube Power Manager 独立电源板的 KiCad、嘉立创文件和验证资料；本次没有把它改名为新整机板，也未修改其内容。

`references/` 为本项目参考照片和尺寸分析，含 OLED 坐标图、原始取点及旋转校正方法、蜂鸣器订单和 SC7A20H 针序核对记录。主电池接口采用 1×2、2.54 mm 通孔焊盘，1 脚 VBAT/+、2 脚 GND/−，用于直接焊线；最终钻孔和焊盘尺寸在 PCB 阶段确认。

项目及远程仓库已命名为 FlipTick：<https://github.com/kkevinaaa/FlipTick>。当前本地工作区目录仍为 `F:/Project/Imbedded/Trail-1`，避免本次操作打断已绑定的工作区路径；硬件文件名与文档使用 FlipTick。
