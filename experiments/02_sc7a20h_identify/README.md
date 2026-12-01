# SC7A20H 通信与模块接线识别

目标只有一个：核实模块实际 I²C 接线，记录地址、WHO_AM_I 与版本读数。此阶段不写控制寄存器，不启用三轴采样或中断；成功后再安排翻转和 INT 验证。试验板由用户确认是 ESP32-C3 SuperMini，使用原理图既定 GPIO4=SDA、GPIO5=SCL。已由用户完成首轮实物通信验证，结果见下文。

## 断电接线：首轮候选 A（历史失败接法，勿按此重新接线）

按用户照片原方向，排针在上、SC7A20H 字样倒置，从左至右丝印为 INT2、INT1、CSB、SDI、SDO/SDI、SCK/SCL、GND、VCC。以下按丝印接线，属于待验证候选，不是已证实的模块映射。

| 模块丝印 | SuperMini / 接法 |
|---|---|
| VCC | 3V3，不能接 5V |
| GND | GND |
| SCK/SCL | GPIO5（板上标 5） |
| SDI | GPIO4（板上标 4），候选 SDA |
| CSB | 经 10kΩ 上拉到 3V3 |
| SDO/SDI | 首轮悬空 |
| INT1 / INT2 | 首轮不接 |

只接这个模块，不接 OLED 或蜂鸣器。先检查 VCC/GND 不短路，电源接法确认后再上电。模块上拉是否存在应检查实物；若 SDA/SCL 缺少上拉，各加 4.7kΩ 到 3V3，不上拉到 5V。不使用未知接口的强制高电平或盲目交换电源脚。

## 步骤和结论边界

1. 接好后连接 SuperMini USB 数据线。识别新 USB 串口，不能把已有蓝牙 COM3/COM4 当作测试板。
2. 在本目录运行 `pio run -t upload --upload-port COMx`，随后打开 115200 串口。程序不自动扫描，发送 `?` 显示帮助，发送 `s` 探测 0x18/0x19 并读取寄存器。
3. 保存完整输出及当时接线，断电重启后重复至少三次。收到地址 ACK 不等于传感器功能通过。SC7A20H WHO_AM_I=0x11，寄存器 0x70 另用于版本判断，此程序仅记录其原值。
4. 若 SDA/SCL 空闲电平不高、NACK 或读数异常，先检查供电、上拉和焊点；不能仅凭无响应就宣称丝印错误。再根据通断测量核对 SDI 与 SDO/SDI 的实际走线。候选 B（仅在核对后、断电改线）：GPIO4 改到 SDO/SDI，原 SDI 悬空，其余保持；不要同时把两个候选脚接在一起，也不要在通电时交换。
5. 成功接线、三轴采样、INT 输出和 MCU 休眠唤醒分别记录；本实验完成不代表后面三项通过。结果写入 results.csv，尚无实测数据时只留表头。

依赖：PlatformIO espressif32 + Arduino，内置 Wire，无第三方传感器库。芯片依据：[士兰 SC7A20H 说明书 v0.7](https://atta.szlcsc.com/upload/public/pdf/source/20231222/B4EB8A0DB32006C0C2DCBF47B8DC5BCF.pdf)，第 8–9 页接口和地址、第 14 页 ID/版本说明。模块丝印映射不能由裸芯片资料直接证明。

编译记录：2026-12-01，PlatformIO espressif32 7.0.1 / Arduino-ESP32 2.0.17，编译通过，RAM 14,132 B，Flash 263,312 B；未上传、无实测读数。

## 2026-12-01 实测更新

GPIO4 从 SDI 移到 **SDO/SDI** 后通信成功。保持 GPIO5→SCK/SCL，其他接线不变，原 SDI 悬空。截图确认 0x18 ACK、WHO_AM_I=0x11、VERSION=0x28；0x19 NACK。原 SDI 接法为 SDA=0，未执行地址探测。证据见 [模块记录](../../hardware/references/sc7a20h/README.md)。身份测试首轮通过，断电重复和六面姿态尚未完成；下一步使用独立的 `../03_sc7a20h_axes/`。
