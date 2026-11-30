# Application headers

板级引脚、总线地址和跨模块应用配置在确认后放在这里。不要在没有原理图或实测依据时提前填写硬件参数。

当前硬件依据见 [硬件设计说明](../../docs/hardware_design.md)。主控为 ESP32-C3-WROOM-02-H4，GPIO18／GPIO19 留给原生 USB；I²C、ADC、蜂鸣器和唤醒引脚尚未分配。RTC 无备用电池的配置需要与板上供电焊桥一致，日后改装备用电池时同步更新配置。
