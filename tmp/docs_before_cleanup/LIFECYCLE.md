# 设备生命周期与状态变量

本文档定义立方体番茄钟在运行期间需要维护的主要状态、配置和计时变量。这里的“BLE 可修改”表示用户能够在 BLE 设置界面中修改该值；运行时内部变量不允许由 BLE 直接写入。

## 状态图参考

![用户整理的 FlipTick 状态图（2026-12-01）](docs/reference/lifecycle/2026-12-01_state_diagram.jpg)

来源：用户在 2026-12-01 提供的第二版手绘图，原图归档供交互设计参考。中央“静息”表示无活动倒计时的时钟状态；屏幕亮灭独立于业务状态。图中“MCU 休眠、息屏”描述空闲后的行为，进入时钟状态时仍先按全局规则亮屏。右侧“亮屏，显示时间”按所在业务显示时钟、倒计时、暂停或其他当前界面。

校时入口可采用 BLE 或 Wi-Fi，最终通信方案尚未选定或实现；图中 Wi-Fi 热点配置与联网校时为候选流程。下文保留原有 `BleConfig`、BLE 配置字段作为现有设计名称，后续确定通信方案时统一调整，不表示已经实现 BLE 或同时提供两套方案。

同一时长结束后如何再次启动、屏幕朝下的业务行为，以及提醒/设置期间是否接受姿态操作仍待确定。双击重开仅是讨论建议，尚未纳入已确认交互。

## 状态模型

设备业务状态使用 `AppState` 表示：

| 状态 | 含义 |
| --- | --- |
| `Clock` | 时钟／静息，没有活动倒计时；亮屏时显示当前时间 |
| `Countdown` | 按当前计时面持续倒计时 |
| `Paused` | 保留剩余时间，并累计暂停时间 |
| `Alarm` | 倒计时结束后的蜂鸣提醒 |
| `BleConfig` | 临时开启 BLE，等待配置或超时 |

屏幕状态使用独立的 `DisplayState` 表示：

| 状态 | 含义 |
| --- | --- |
| `On` | OLED 点亮并显示当前业务界面；唤醒动作结束后才允许业务摇晃 |
| `Off` | OLED 熄灭，业务状态和相关计时继续运行 |

全局息屏不会改变 `AppState`。例如，倒计时息屏后仍继续减少，暂停息屏后仍继续累计暂停时间，BLE 配置息屏后连接仍可保持。

## 可持久化配置

这些配置应保存在 ESP32-C3 的非易失存储中，重启后继续生效。时间统一使用整数和明确单位，避免在业务代码中混用分钟、秒和毫秒。

| 变量 | 类型与单位 | 默认值 | 用途和生效规则 | BLE 可修改 |
| --- | --- | --- | --- | --- |
| `faceDurationMinutes[4]` | `uint16_t[4]`，分钟 | `{5, 10, 25, 60}` | 1～4 号侧面对应的计时时长；开始新倒计时时复制当前值，修改后不追溯影响已经开始的倒计时 | 是 |
| `screenOffTimeoutSeconds` | `uint32_t`，秒 | `60` | 从最近一次有效用户操作或业务切换开始计算；界面刷新不重置该计时 | 是 |
| `maxPauseDurationSeconds` | `uint32_t`，秒 | `300` | 单次暂停允许持续的最长时间；超时后取消倒计时并返回 `Clock` | 是 |
| `alarmDurationSeconds` | `uint16_t`，秒 | `5` | 倒计时结束后蜂鸣提醒的总时长 | 是 |
| `completionDisplayDurationSeconds` | `uint16_t`，秒 | `10` | 倒计时结束后完成界面的显示时长 | 是 |
| `alarmEnabled` | `bool` | `true` | 是否启用倒计时结束蜂鸣；关闭后仍显示完成界面 | 是 |
| `oledContrast` | `uint8_t` | 待屏幕实验确定 | OLED 对比度或亮度参数；首版暂不开放设置 | 否 |
| `bleConfigTimeoutSeconds` | `uint32_t`，秒 | `60` | BLE 设置模式无有效连接或操作时的最长持续时间 | 否 |
| `alarmBeepsPerSecond` | `uint8_t`，次/秒 | `3` | 每秒发出三次短促蜂鸣 | 否 |
| `alarmPulseOnMilliseconds` | `uint16_t`，毫秒 | 待蜂鸣器实验确定 | 单次“嘀”的通电时间，必须与每秒三次的节奏兼容 | 否 |
| `poseStableMilliseconds` | `uint16_t`，毫秒 | 待姿态实验确定 | 姿态连续稳定达到该时间后才接受新的朝向 | 否 |
| `shakeCooldownMilliseconds` | `uint16_t`，毫秒 | 建议初值 `1000` | 接受一次摇晃后，暂时忽略新的摇晃事件，避免重复触发 | 否 |
| `shakeThreshold` | 由算法决定 | 待传感器实验确定 | 判断摇晃动作的加速度或变化量阈值 | 否 |

`maxPauseDurationSeconds`、`alarmEnabled` 和 `completionDisplayDurationSeconds` 属于用户偏好，可以在 BLE 中设置。OLED 对比度留到屏幕实验后再决定。`poseStableMilliseconds`、`shakeCooldownMilliseconds` 和 `shakeThreshold` 属于设备校准参数，不对用户开放。

所有 BLE 输入都需要范围检查。具体最小值和最大值应在对应硬件实验后确定，不能直接信任手机写入的数据。

## 当前时间

日历时间由 PCF8523 保存，BLE 用于首次授时和后续校时。RTC 通过系统 3.3 V 供电，首版不装备用电池。主控复位不必导致时间丢失；RTC 断电后不能继续保持可信时间。硬件配置见 [硬件设计说明](docs/hardware_design.md)。

| 变量 | 类型与单位 | 默认值 | 用途和生效规则 | BLE 可修改 |
| --- | --- | --- | --- | --- |
| `clockEpochSeconds` | `int64_t`，秒 | 未授时 | 从有效 RTC 时间或 BLE 校时建立的运行时时间基准；RTC 日历寄存器与此值之间需要转换 | 是，通过校时流程 |
| `clockSetAtMonotonicMilliseconds` | `uint32_t`，毫秒 | 建立基准时记录 | 记录读取 RTC 或 BLE 校时时的单调时间，用于运行期间推算当前时间 | 否 |
| `clockIsValid` | `bool` | `false`，启动检查后更新 | RTC 时间通过有效性检查，或 BLE 已成功授时 | 否 |

运行时当前时间可以按下面的关系计算：

```text
当前时间 = clockEpochSeconds
         + (当前单调时钟 - clockSetAtMonotonicMilliseconds) / 1000
```

启动时配置 RTC 的晶体负载和无备用电池模式，检查振荡停止标志、日历范围及授时记录，再决定是否采用 RTC 时间。不要把通信成功或某个看似正常的日期直接当作已经授时，也不要在每次主控启动时写入编译时间。可靠授时记录的存储方式留到 RTC 实验确认。

收到有效 BLE 时间后，将时间写入 RTC，按数据手册处理状态标志，并更新运行时基准。RTC 断电、振荡停止或无法确认时间可信时，将 `clockIsValid` 设为假，等待授时。首次上电不假定 RTC 自带正确时间。

日历校时不能改变正在进行的倒计时或暂停时长，这些业务仍按单调经过时间计算。引入睡眠后需要确认所用时间源能计入睡眠时长；Deep-sleep 会重建运行环境，必须另外保存、恢复业务状态。独立 RTC 能提供时间，不会自动保存活动倒计时。普通上电仍按下文进入 `Clock`，本版未承诺断电后恢复未完成的倒计时。

## 运行时业务变量

这些变量只由状态机维护，不允许 BLE 直接修改。

| 变量 | 类型 | 生命周期和用途 | BLE 可修改 |
| --- | --- | --- | --- |
| `appState` | `AppState` | 当前业务状态；启动后进入 `Clock` | 否 |
| `displayState` | `DisplayState` | 当前 OLED 是否点亮 | 否 |
| `stableFace` | `FaceId` | 已经通过稳定时间确认的当前朝向 | 否 |
| `candidateFace` | `FaceId` | 尚在等待稳定确认的候选朝向 | 否 |
| `candidateFaceSinceMilliseconds` | `uint32_t` | 候选朝向首次出现的单调时间 | 否 |
| `activeFaceIndex` | `uint8_t` | 当前倒计时对应的侧面序号 1～4；没有活动计时时为空 | 否 |
| `activeDurationMilliseconds` | `uint32_t` | 开始倒计时时从侧面配置复制的总时长快照 | 否 |
| `countdownRemainingMilliseconds` | `uint32_t` | 当前保存的剩余时间；进入暂停时冻结 | 否 |
| `countdownRunStartedAtMilliseconds` | `uint32_t` | 本次开始或恢复倒计时的单调时间 | 否 |
| `pauseStartedAtMilliseconds` | `uint32_t` | 进入暂停状态的单调时间 | 否 |
| `lastUserActivityMilliseconds` | `uint32_t` | 全局息屏计时基准；有效用户操作及业务切换时更新 | 否 |
| `shakeCooldownUntilMilliseconds` | `uint32_t` | 在该时间之前忽略新的摇晃事件 | 否 |
| `shakeActionArmed` | `bool` | 屏幕点亮且唤醒动作已经结束后才设为真 | 否 |
| `bleSessionStartedAtMilliseconds` | `uint32_t` | BLE 设置模式开始时间 | 否 |
| `bleLastActivityMilliseconds` | `uint32_t` | 最近一次 BLE 连接或配置操作时间 | 否 |
| `alarmStartedAtMilliseconds` | `uint32_t` | 结束提醒开始时间 | 否 |
| `alarmPulseIndex` | `uint16_t` | 当前提醒周期内已经执行的蜂鸣次数 | 否 |
| `buzzerOn` | `bool` | 蜂鸣器当前是否通电或正在输出 PWM | 否 |

倒计时应根据单调时钟计算经过时间，避免依赖循环次数逐次减一。比较 `millis()` 时间时应使用无符号差值，保证计数器回绕后逻辑仍然有效。

## 关键状态转移

设备启动后进入 `Clock`。任一计时侧面稳定后，读取该侧面的时长配置，建立 `activeDurationMilliseconds` 快照并进入 `Countdown`。

在 `Countdown` 中，屏幕面朝上并稳定后进入 `Paused`；翻到不同计时面并稳定后，丢弃原倒计时，按照新侧面的完整时长重新开始；倒计时归零后进入 `Alarm`。屏幕亮起时识别到有效摇晃，则取消倒计时并返回 `Clock`。

在 `Paused` 中，翻回 `activeFaceIndex` 对应的原计时面后，从保存的剩余时间继续；翻到其他计时面后，按照新侧面的完整时长重新开始。屏幕亮起时识别到有效摇晃，则取消倒计时并返回 `Clock`。暂停达到 `maxPauseDurationSeconds` 后，自动取消并返回 `Clock`。

在 `Clock` 中，屏幕亮起时识别到有效摇晃后进入 `BleConfig`。`BleConfig` 在配置完成、用户主动退出或超过 `bleConfigTimeoutSeconds` 后返回 `Clock`。

在 `Alarm` 中，蜂鸣器默认持续 5 秒，每秒发出三次短促提示，完成界面默认显示 10 秒。两项计时分别结束，全部结束后返回 `Clock`。如果 `alarmEnabled` 为假，则跳过蜂鸣输出，完成界面仍按 `completionDisplayDurationSeconds` 显示。

## 全局亮屏与息屏规则

亮屏由两类事件触发：任意息屏状态下的小幅摇晃或轻敲；业务状态切换（包括自动超时与用户操作）。倒计时中换到另一计时面重新计时也触发亮屏，即使 `AppState` 名称没有改变。界面显示当前业务内容，唤醒不会把倒计时或暂停改成时钟。

每次有效操作或业务切换重新计算亮屏保持时间 t1（`screenOffTimeoutSeconds`）；当前默认 60 秒。普通读数更新、刷新秒数不延长亮屏时间。t1 到期仅将 `displayState` 设为 `Off`，业务和计时保持；自动息屏不属于触发亮屏的业务切换。图中 t2 对应暂停上限 `maxPauseDurationSeconds`，当前默认 300 秒。

熄屏后的首次唤醒动作不同时执行取消或进入设置。唤醒动作结束并经过必要的稳定判断后，才将 `shakeActionArmed` 设为真；持续存在的稳定姿态可以在亮屏后正常参与状态转移。小幅活动与业务摇晃的判据由传感器实验确定。

进入时钟／静息状态也先亮屏 t1，然后息屏。MCU 是否睡眠及怎样按时醒来属于硬件与固件低功耗实现，不能由“息屏”直接推定，见 [硬件设计](docs/hardware_design.md)。倒计时归零、暂停超时和提醒结束均须在息屏期间正常处理。

## 实验待定参数

- OLED 对比度暂缓测试。
- 单次蜂鸣长度通过蜂鸣器实验确定。
- 姿态稳定时间、摇晃阈值和摇晃冷却期属于核心交互参数，优先通过 SC7A20H 实验确定。
