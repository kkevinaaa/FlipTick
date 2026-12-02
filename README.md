# FlipTick

翻转计时的立方体番茄钟。仓库：[kkevinaaa/FlipTick](https://github.com/kkevinaaa/FlipTick)。

## 目标

无按钮的纯姿态控制计时器／番茄钟。

## 交互与功能

默认作为时钟，通过翻转切换倒计时与暂停，通过 BLE 或 Wi-Fi 进行校时。

## 项目结构

```text
FlipTick/
├── LIFECYCLE.md   状态机、交互规则与状态图参考
├── docs/          硬件设计、物料与参考资料
├── experiments/   硬件实验与实测记录
├── firmware/      产品固件与实机开发说明
└── hardware/      当前电路工程及历史硬件资料
```

详细说明：[设备生命周期](LIFECYCLE.md) · [硬件设计](docs/hardware_design.md) · [物料清单](docs/BOM.md) · [固件开发与实机验证](firmware/README.md)。

## 当前硬件验证

屏幕采用SSD1306兼容128×64单色接口，灰色用静态网点模拟。100 kHz共享I²C已完成基本通信与显示检查；单屏400 kHz整帧传输约32.3 fps，尚未验证该速率下的共享采样。测试条件、原始日志和复现命令见[屏幕测试](experiments/03_sc7a20h_axes/OLED_BENCHMARK.md)。

硬件说明分别维护[电路设计](docs/hardware_design.md)、[BOM](docs/BOM.md)、[机械坐标](hardware/fliptick/FlipTick_mechanical_layout.md)和[布线指南](docs/pcb_layout_guide.md)。旧电源板资料保留在hardware/power_manager，勿作为整机生产文件。
