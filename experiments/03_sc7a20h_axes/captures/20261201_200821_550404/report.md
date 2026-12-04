# 双路 INT 动作采集汇总

已保留 15/15 组；所有重采尝试仍保留原始文件。

|动作|组|样本|实际 Hz|合量最大 g|步间变化 P95 g|INT1/INT2 上升沿|检查标记|
|---|---|---|---|---|---|---|---|
|still|1|2827|196.643|1.198|0.045|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|still|2|2414|196.549|1.041|0.045|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|still|3|2432|196.639|0.914|0.046|0/0|sensor_overrun_flag;no_INT_edges_not_proof_of_wiring|
|tap|1|1454|196.606|2.274|0.050|2/2|sensor_overrun_flag|
|tap|2|1230|196.573|1.590|0.049|1/1|sensor_overrun_flag|
|tap|3|856|196.732|2.525|0.049|1/1|sensor_overrun_flag|
|flip|1|1703|196.520|1.761|0.053|5/5|i2c_errors;sensor_overrun_flag|
|flip|2|1980|196.434|8.281|0.084|8/8|i2c_errors;sensor_overrun_flag;near_range_limit|
|flip|3|1650|196.633|1.394|0.067|3/3|i2c_errors;sensor_overrun_flag|
|gentle_shake|1|1259|195.840|1.624|0.144|23/23|i2c_errors;sensor_overrun_flag|
|gentle_shake|2|1433|195.508|1.386|0.177|37/37|i2c_errors;sensor_overrun_flag|
|gentle_shake|3|1374|195.611|1.371|0.165|43/43|i2c_errors;sensor_overrun_flag|
|strong_shake|1|1637|196.385|6.213|0.536|17/17|i2c_errors;sensor_overrun_flag|
|strong_shake|2|1700|195.615|5.792|0.341|32/32|i2c_errors;sensor_overrun_flag|
|strong_shake|3|1498|196.074|8.131|0.403|24/24|i2c_errors;sensor_overrun_flag|

XYZ 未校准；合量含重力，步间变化包含旋转，不等同于去重力线性加速度。
200 Hz、±8g、AOI1 高通 1 Hz、探索阈值 0.256g；两路路由同一事件。
中断阈值按每轴比较，会随动作方向改变；不把任一轴固定为静息方向。
200 Hz 仍可能漏掉短促敲击峰值；状态位、丢样、近饱和应先审查，不能据此宣布最终阈值或深睡唤醒通过。
ISR 时间差含软件响应与读取误差，仅用于粗略配对，不是芯片引脚延迟测量。
首尾方向夹角取前后各 2 秒平均向量；只有按引导保持平稳时才有姿态意义，非自动静止检测结果。
三组是探索性样本；尚未自动分类，也不输出未经验证的最终动作阈值。
