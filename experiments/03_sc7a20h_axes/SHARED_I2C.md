# 屏幕与SC7A20H共享I²C测试

2026-12-02，100 kHz共享总线测试通过基本通信与显示检查：SC7A20H地址0x18、身份0x11/版本0x28正确，屏幕0x3C采用SSD1306兼容128×64驱动。用户确认显示完整、数值随翻转变化，记录内传感器和屏幕读写错误均为0。连续测试按用户要求提前结束，未完成原计划5分钟。原始记录：[首次检查](logs/shared_i2c_20261202/195146_first_test.log)、[连续运行](logs/shared_i2c_20261202/195220_continuous.log)。

## 面包板接线

断电连接，按模块丝印接线；两模块并联在同一总线上。

| ESP32-C3 SuperMini | OLED | SC7A20H |
|---|---|---|
|3V3|VCC|VCC、CSB|
|GND|GND|GND|
|GPIO4|SDA|SDO/SDI|
|GPIO5|SCL|SCK/SCL|

传感器独立SDI、INT1、INT2不接。本轮采用轮询，未测唤醒。MCU由USB供电，两模块接3V3。未增加R18/R19；模块现有上拉和MCU内部弱上拉可能仍存在。PCB保留两颗4.7 kΩ焊盘、默认DNP，最终是否装配根据模块已有电阻与波形确定。

## 程序与复现

环境`shared_i2c`，U8g2 2.36.5，ESP32平台7.0.1 / Arduino2.0.17。传感器50 Hz、±2g、保留重力，初始化回读配置；屏幕约1 Hz刷新，错误分别计数。编译占用Flash 278092 bytes、RAM 17736 bytes，COM7烧录及写入校验通过。

在本目录运行：

```powershell
pio run -e shared_i2c
pio run -e shared_i2c -t upload --upload-port COM7
pio device monitor -p COM7 -b 115200
```

| 命令 | 行为 |
|---|---|
|`s`|停止刷新并扫描地址|
|`i`|重新初始化传感器|
|`1`|启用已测通的SSD1306 128×64模式|
|`2`|历史SSD1327 MIDAS候选，不用于当前屏幕|
|`0`|停止刷新，保留画面|
|`?`|打印帮助|

程序只在0x3C/0x3D中有唯一应答时选择屏幕地址。`age_ms`报告样本年龄，超过1秒时画面标记STALE；`max_gap_ms`包含刷屏、扫描和初始化引起的停顿。整帧传输会阻塞轮询，本次不验证50 Hz无丢样采集，也没有测量总线上升沿。

后续显示方案与专项结果见[屏幕测试](OLED_BENCHMARK.md)。
