# Cube Pomodoro Firmware

本目录是最终产品固件的独立 PlatformIO 工程。目前只包含可以启动的最小骨架；OLED、姿态、计时、电源和 BLE 模块应在对应实验完成真机验证后逐步加入。

目录约定：

- `src/`：应用入口和产品流程编排。
- `include/`：板级配置和跨模块应用头文件。
- `lib/`：已经通过硬件验证的项目内模块。
- `test/`：不依赖完整产品流程的单元测试。

构建命令：

```powershell
pio run
```
