# Countdown 空闲浅睡与集成验证

2026-12-11用户完成实物测试，反馈“效果很不错”，确认本轮休眠工作结束。Countdown空闲浅睡、INT唤醒、倒计时保持及网页串口自动恢复按本轮功能范围验收完成。当前设备保留lab_debug的5秒测试等待，lab_normal编译默认仍为300秒；本次文档收尾不改设备配置。Clock休眠策略、深睡、整机电流和长期时基精度不在本轮验收范围。工具验证摘要已纳入仓库：[验证记录](validation/countdown_sleep_20261211.json)；以下保留实现、排障及测试条件。

2026-12-11已接入并烧录当前lab_debug：只有实物Countdown空闲到期才进入Light-sleep。lab_normal默认300秒、lab_debug默认5秒，配置常量在firmware/src/config/BuildConfig.h的kCountdownSleepIdleSeconds，状态字段countdown_sleep_idle_seconds；Lab命令`{"cmd":"sleep","idle_seconds":5}`可覆盖本次运行（2–86400秒，不写NVS）。Clock、Ready、Paused、完成、取消和设置不睡；普通显示刷新/遥测不延后，有效活动、姿态变更或显式操作重算空闲。录制期间保持采样并暂缓睡眠。

浅睡前熄屏，以用户保存的运动INT1→GPIO1高电平与原Countdown绝对截止时间定时器作为唤醒源。GPIO醒来清空识别历史、丢弃睡前残留样本，唤醒整段动作及最终落稳姿态只被消费，不触发双拍、暂停、取消或设置；重新静稳后再接受新操作。期限优先，到点醒来进入Alarm，不重启计时。软件轻拍/活动参数与硬件INT阈值不变。

MCU保存睡眠次数、esp_light_sleep_start返回码、硬件唤醒原因、睡前/醒后GPIO、entry/wake单调时标和剩余时长。网页底部MCU状态及hover可查看最近记录，事件区显示入睡/唤醒，USB断开后自动重开原串口，8771端口不变。ISR在睡前解除，醒后清理源再恢复CHANGE；浅睡期间的GPIO边沿不当作普通ISR精确时间戳，GPIO唤醒改由硬件cause记录，闪电图标也支持该记录。

## 实机结果

全部7环境构建通过；后续修复只影响Lab部分，三个Lab环境最终重建通过；21项后台测试通过。当前lab_debug烧录COM11、esptool哈希通过。测试使用真实姿态进入Countdown，GPIO探针只临时将SC7 DRDY接到INT1，不改变方向绑定；GPIO探针同时给实际MCU状态机喂tap/shake/ScreenUp组合以挑战wakeOnly门控，不能当作真人手势验收。

| 检查 | 结果 |
| --- | --- |
| Countdown未满5秒不睡 | 通过 |
| 空闲到期后真实浅睡、原期限定时唤醒 | cause4、返回0、睡4,978,293µs；睡前余4979ms，醒后0，进入Alarm |
| 真实GPIO提前醒且不中止/暂停 | cause7、返回0、睡631,043µs；睡前余6977ms、醒后6345ms，仍Countdown |
| 剩余时长核对 | 以上按同一MCU时标计算偏差分别0/-1ms；非外部时基精度 |
| USB自动恢复、会话保持 | 通过，无MCU复位造成的generation/启动重置 |
| Clock超过5秒不睡 | 通过 |
| 每2秒操作刷新3秒空闲等待 | 通过，未进入浅睡 |
| 录制期间2秒空闲门限仍保持采样 | 通过，录制中改睡眠设置被拒绝 |

最终恢复实物模式、5秒调试空闲，关闭probe_gpio/hardware_test，原INT672mg、轻拍340mg、活动50、方向绑定及其他NVS参数保留；无活动录制，传感器/OLED I²C错误0。结束后又自然完成一次5秒门限的定时睡醒，网页持续刷新并显示醒3次。

## 排障与验证边界

测试中用户报告实体屏幕卡住常亮。确认ESP32-C3 gpio_ll_wakeup_enable会改同一个int_type寄存器，gpio_ll_wakeup_disable只清wakeup_enable而不恢复原边沿模式；原CHANGE ISR遇持续HIGH会形成中断风暴。已改为睡前detach，醒后清理源再attach CHANGE。另发现非阻塞USB环形缓冲可能截断入睡通知，造成设备已醒但网页旧句柄不恢复；已在交接处有界排空并一次性检查整行写入，再detach USB。两个问题分别修复，随后完成上述集成检查。

2026-12-11后续用户确认睡醒可用，但事件区再次出现“串口连接中断”。当前遥测证实该次MCU真实睡14,967,580µs、cause4，睡眠计数增加到4，而后台仍保留上一次count3通知，说明完整写入不能保证通知在USB detach前到达主机。后台补充不依赖通知的恢复：实物Countdown且未录制时，读异常或连续2秒无状态均重开原端口；未收到通知时只显示“自动恢复中/MCU等待回应”，收到新状态后用计数增量补确认睡醒，不将掉线直接认定为睡眠。恢复期间禁用板端操作，不重发业务命令，不切换DTR/RTS至高电平；用户主动断开可停止等待，Clock串口异常仍单独报错。

此次只更新后台与网页，原8771更新并恢复COM11，无需重烧。24项后台测试通过，新增漏通知读异常、空读旧句柄、Clock异常区分；缺失通知场景为串口故障注入。两轮真实MCU回归分别睡14,974,578µs/14,978,579µs，count5/6、cause4/返回0、醒后Alarm且剩余0，原端口自动恢复且generation不变，参数保持；两轮均收到入睡通知，没有把它们当成实机漏通知复现。证据：tmp/countdown_sleep_20261210/usb_recovery_20261211.json及verify_usb_recovery.py。

首次设备屏幕朝上导致未进入Countdown，用户恢复侧放后继续；一轮检测未满足静稳条件不算通过。本地记录脚本还遇到Windows文件写入错误，主要睡眠路径证据仍在有效JSON中保留；改为追加日志后仅补跑剩余操作刷新和录制互斥检查，没有为了文件错误再改固件或重烧。

仓库内验证摘要见[验证记录](validation/countdown_sleep_20261211.json)。本地完整证据：tmp/countdown_sleep_20261210/checks.json、passed_sleep_paths.json、history_tail.json、verify_tail.log、build*.log及upload.log；临时目录原始轨迹不随本次提交打包。程序逻辑入口为main.cpp→LabController::maybeSleep→CountdownSleep。用户已确认本轮实物体验；未做逐次动作真值或漏检率统计，未测整机睡眠电流、电池独立运行、外部时基长期走时或深睡；Clock策略仍未决定。运行时等待时间覆盖不保留到重启，后续设置界面可复用sleep.idle_seconds。
