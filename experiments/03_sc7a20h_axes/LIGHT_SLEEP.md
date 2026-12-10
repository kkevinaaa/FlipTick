# SC7 INT1 浅睡唤醒实验

目标：在当前 ESP32-C3 SuperMini + SC7A20H 接线上，验证 GPIO1 运动唤醒、5 秒定时唤醒以及提前醒来后 8 秒期限不重启。只验证这一块板的重复行为，不估计总体检出率，不测功耗，也不代表外部 PCF8523 或深睡通过。

接线沿用 [Motion Lab](../../software/sc7-motion-lab/README.md)：VCC/CSB→3V3，GND→GND，SDO/SDI→GPIO4，SCK/SCL→GPIO5，INT1→GPIO1，SDI/INT2 不接。保持 100kHz I²C、200Hz 正常模式、±8g、BDU，以及 AOI1 三轴高通 OR、0.256g 探索阈值、高电平有效、不锁存。GPIO1 使用高电平浅睡唤醒，不使用普通 ISR 代替唤醒原因。

## 固件与记录

PlatformIO 环境 `light_sleep`，源码 `src/light_sleep.cpp`，公共引脚/传感器参数位于 `include/capture_config.h`。依赖 Arduino-ESP32 2.0.17 自带 Wire、ESP-IDF 睡眠 API；电脑记录工具只需要 pyserial。

先通过网页电源按钮断开串口，然后执行：

```powershell
pio run -e light_sleep -t upload --upload-port COM7
python tools/run_light_sleep.py --command t --count 3 --label timer --out logs/light_sleep_20261202
python tools/run_light_sleep.py --command b --count 3 --label stationary --out logs/light_sleep_20261202
python tools/run_light_sleep.py --guided --out logs/light_sleep_20261202
```

测试期间不要重连原 Motion Lab。完成后可烧回 `bus_diagnostic`，再连接网页恢复三轴可视化。当前实验不会自动进入睡眠；只有收到测试命令才运行。

| 命令 | 检查内容 |
| --- | --- |
| `i` | 身份检查及配置回读；ID 0x11、版本 0x28 才继续 |
| `t` | 只启用 MCU 内部定时器，约 5 秒后醒来 |
| `b` | GPIO1 与 5 秒定时器同时启用，先到者唤醒 |
| `d` | 最初设定 8 秒期限，GPIO 提前唤醒后继续睡到原期限 |
| `g` | 自动GPIO链路测试：睡前将传感器新数据就绪路由到INT1，启动1.56Hz转换，由真实GPIO1电平提前唤醒；不需要人手动作 |
| `e` | 同g自动GPIO提前唤醒一次，关闭DRDY路由后再睡到最初8秒期限 |
| `?` | 重放最近一次完整 RAM 报告，不重新执行试验 |
| `p` | 读取上次保存到 NVS 的完整报告，可在 USB 断电恢复后取证 |

先做静置对照，再交替轻敲、翻面各三轮，最后一次 8 秒期限测试。看到 ARM 后等待 1 秒再动作，每轮只执行指定动作，翻面后放稳；导引工具要求用户确认动作或记录误操作。单轮睡眠最长 5 秒，期限轮最长约 8 秒；没有进入睡眠、提前动作、未完成动作或报告缺失的轮次不能算成功。缓慢翻面可能达不到当前高通运动阈值，应与正常速度翻面区分。

WAKE 字段：试次号、该轮唤醒次数、睡眠 API 返回码、唤醒原因、实际睡眠微秒、从初始期限开始经过微秒、睡前 GPIO、醒来立即读取的 GPIO。原因枚举 TIMER=4、GPIO=7。检查返回码为 ESP_OK，睡前 LOW，动作轮由 GPIO 提前唤醒；静置轮应 TIMER。BEFORE/AFTER/FRESH 保存未校准 XYZ 原始码和读取成功位，SOURCE 保存事件源读数，END 记录 I²C 错误数。BDU 停读后第一帧可能陈旧，FRESH 在排空后等待新转换再读。GPIO 原因不能单独证明动作类型；动作类型来自用户操作记录。

USB Serial/JTAG 在浅睡期间不能通信，Windows 有时在退出后仍不恢复。固件在睡前主动拉低 USB 数据线使电脑识别断开；测试结束后恢复 USB 并重新枚举，电脑工具重开串口后用 `?` 获取 RAM 报告，不切换 DTR/RTS。报告另在每轮结束后写入一次 NVS，必要时断电后用 `p` 读取。这些 USB 恢复及写 Flash 操作仅用于诊断，不属于产品逻辑。此过程不计入记录的睡眠时长，不把 USB 重连时间当作动作响应延迟。没有外部动作时间戳，本实验不能给出敲击至唤醒的精确延迟。8 秒测试仍按绝对期限判断，禁止将每次醒来后的 8 秒重新开始。

依据：[乐鑫浅睡 API](https://docs.espressif.com/projects/esp-idf/en/v4.4.7/esp32c3/api-reference/system/sleep_modes.html)、[USB 睡眠限制](https://docs.espressif.com/projects/esp-idf/en/latest/esp32c3/api-guides/usb-serial-jtag-console.html)、[士兰 SC7A20H v0.7](https://atta.szlcsc.com/upload/public/pdf/source/20231222/B4EB8A0DB32006C0C2DCBF47B8DC5BCF.pdf)。

睡前主动 USB detach 的版本已能重新枚举并取回完整 RAM 报告。原始记录保存在 `logs/light_sleep_20261202/`，最终结果见下文。

2026-12-02 动作条件修正：因面包板导线限制，用户难以翻到另一面，将动作轮中的 flip 改为抬起一侧约30–60度、短暂停留后放平。窗口及原始文件仍沿用 flip 标签，汇总读取 protocol_changes.json 并标记为 tilt；此次只能判断倾斜运动唤醒，完整翻面留待模块固定后验证。

最终结果：5秒定时3/3、组合静置3/3、轻敲3/3通过；倾斜2/3提前唤醒，1轮等到定时到点。8秒期限轮在轻敲唤醒后仍于原第8秒结束。13轮I²C错误均0。详见 [完整实测记录](logs/light_sleep_20261202/README.md)。

## 2026-12-10 当前整机功能复测

用户明确Countdown无操作前5分钟MCU保持运行、屏幕仍由原软件阈值唤醒，满5分钟进入Light-sleep后动作唤醒改用较高INT门槛；Clock采用深睡或浅睡尚待讨论。当前产品尚无自动睡眠调度，本次只用既有独立light_sleep工程检查实际MCU睡眠/唤醒，不把该结果写成5分钟业务策略已经实现。

沿用现有板I²C GPIO4/5、SC7 INT1→GPIO1。定时对照为原200Hz/±8g配置；新增g/e模式将DRDY输出到INT1，以1.56Hz产生无需人手动作的真实GPIO信号。首次转换启动较快，首轮3次GPIO睡眠仅约1.03ms；随后增加睡前等待并排空第一帧，再等后续转换唤醒的检查，避免只验证刚入睡即醒的边界。排空过程中MCU仍醒着，随后睡前GPIO必须LOW，GPIO唤醒后立即读取为HIGH；完整报告明确记录DRDY_CONFIG/DRDY_PRIMED，不使用串口命令或软件ISR冒充唤醒原因。

| 检查 | 完整报告结果 |
| --- | --- |
| 内部定时器5秒浅睡，3轮 | 均ESP_OK、TIMER=4；睡眠5,000,062–5,000,107µs |
| 排空首帧后的真实GPIO浅睡，3轮 | 均ESP_OK、GPIO=7；睡眠650,849–651,221µs，睡前LOW、醒来HIGH |
| GPIO提前醒，再睡到原8秒期限，1轮 | 第一次GPIO：睡650,875µs、累计655,799µs；第二次TIMER：睡6,842,799µs、累计8,000,099µs。没有重新开始8秒 |

所有完整轮次报告的I²C错误0，醒后AFTER和恢复200Hz后的FRESH读取成功，USB重枚举后可重取RAM报告。时间均来自MCU自身esp_timer，不是外部精密时基，也不是人手动作响应延迟；未测睡眠电流。本测试的DRDY是传感器真实中断源，但绕过动作阈值，因此不验收轻拍桌剔除、672mg运动阈值、单次唤醒动作隔离、正常业务调度、OLED恢复或深睡。

首轮原始报告与部署证据在[tmp/light_sleep_20261210](../../tmp/light_sleep_20261210/)，排空首帧后的报告在其primed子目录。测试使用临时固件，结束后恢复lab_debug及用户原保存参数，最终恢复情况见项目Logs.md。未修改硬件或把INT输出脚由MCU强行驱动。
