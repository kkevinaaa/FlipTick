# Cube Pomodoro Firmware

本目录是最终产品固件的独立 PlatformIO 工程。目前只有最小启动骨架；OLED、姿态、RTC、计时、电源和 BLE 模块应在对应实验完成真机验证后逐步加入。

目标硬件为 ESP32-C3-WROOM-02-H4 自制底板，使用原生 USB Serial/JTAG 下载和输出日志。硬件连接见 [硬件设计说明](../docs/hardware_design.md)，时间有效性与恢复规则见 [设备生命周期](../LIFECYCLE.md)。OLED 按用户确认的 SSD1327 记录安排驱动验证；分辨率、初始化参数和普通 GPIO 分配尚未落实，不能直接沿用开发板示例的接线。12085 无源蜂鸣器需要 PWM 和外部驱动电路。

当前 `platformio.ini` 仍使用 `esp32-c3-devkitm-1` 配置作为开发起点，并已启用 USB CDC 编译选项；该配置不是自制板已验证的声明。模组到手后需核对 Flash、分区及实际下载行为。本次只更新文档，没有修改或验证固件。

目录约定：

- `src/`：应用入口和产品流程编排。
- `include/`：板级配置和跨模块应用头文件。
- `lib/`：已经通过硬件验证的项目内模块。
- `test/`：不依赖完整产品流程的单元测试。

构建命令：

```powershell
pio run
```
