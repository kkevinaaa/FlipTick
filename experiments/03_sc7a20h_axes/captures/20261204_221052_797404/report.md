# 双路 INT 动作采集汇总

已保留 6/6 组；所有重采尝试仍保留原始文件。

|动作|组|样本|实际 Hz|校正合量偏离最大 g|校正步间变化最大 g|INT1/INT2 上升沿|检查标记|
|---|---|---|---|---|---|---|---|
|table_shake|1|1626|196.617|4.401|6.334|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|table_shake|2|1360|196.625|2.092|3.875|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|table_shake|3|1399|196.605|3.378|2.563|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|air_shake|1|1753|196.629|4.652|5.249|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|air_shake|2|1251|196.362|1.884|0.640|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|air_shake|3|1242|196.507|3.700|2.043|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|

XYZ原值及cal_*校正值并存，识别分析使用cal_*；合量含重力，步间变化包含旋转，不等同于去重力线性加速度。
200 Hz、±8g、AOI1 高通 1 Hz、探索阈值 0.256g；两路路由同一事件。
中断阈值按每轴比较，会随动作方向改变；不把任一轴固定为静息方向。
200 Hz 仍可能漏掉短促敲击峰值；状态位、丢样、近饱和应先审查，不能据此宣布最终阈值或深睡唤醒通过。
ISR 时间差含软件响应与读取误差，仅用于粗略配对，不是芯片引脚延迟测量。
首尾方向夹角取前后各 2 秒平均向量；只有按引导保持平稳时才有姿态意义，非自动静止检测结果。
三组是探索性样本；尚未自动分类，也不输出未经验证的最终动作阈值。
