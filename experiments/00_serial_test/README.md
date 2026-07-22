# ESP32-C3 串口基础测试

## 目标

确认 ESP32-C3 能够启动 Arduino 固件，并通过 USB CDC 以 115200 波特率持续输出运行时间。

## 使用方法

1. 使用 USB 连接 ESP32-C3 开发板。
2. 在本目录执行 `pio run -t upload`。
3. 执行 `pio device monitor`，确认每秒出现一条 `running, millis = ...` 输出。

## 验证状态

工程代码和配置已经建立，真机验证结果尚未记录。完成验证后应补充开发板型号、使用的 USB 端口以及观察结果。
