from pathlib import Path
root=Path(__file__).resolve().parents[1]
def edit(name,replacements):
    p=root/name;s=p.read_text(encoding='utf8')
    for a,b in replacements:
        if a not in s: print('Not found:',name,a[:60])
        s=s.replace(a,b)
    p.write_text(s,encoding='utf8')
edit('README.md',[
 ('## 设备设计','# FlipTick\n\n翻转计时的立方体番茄钟。仓库：[kkevinaaa/FlipTick](https://github.com/kkevinaaa/FlipTick)。\n\n## 设备设计'),
 ('其余 GPIO 尚未分配。','初稿 GPIO 分配见 [原理图审阅记录](hardware/fliptick/FlipTick_DualPCB_V0.1_review.md)，尚待实物验证。'),
 ('充电电流需按电池允许值确定','用户指定充电设定 500 mA（RPROG=2 kΩ），仍须核对电池允许值与热条件'),
 ('Trail-1/','FlipTick/'),
 ('原理图、PCB 和硬件生产资料','fliptick/ 当前设计；power_manager/ 旧电源板；references/ 参考资料'),
 ('`experiments` 中的每个目录',f'当前本地工作区路径为 `{root.as_posix()}`；工程名、硬件文件名及 Git 远程已使用 FlipTick。\n\n`experiments` 中的每个目录')])
edit('docs/BOM.md',[
 ('# 双 PCB 番茄钟 BOM','# FlipTick 双 PCB 番茄钟 BOM'),
 ('更新日期：2026-11-30','更新日期：2026-12-01'),
 ('原理图尚未完成，位号和部分阻容数量待补','已有原理图初稿，最终料号和部分阻容规格待补'),
 ('已有；保留 INT，核对针距针数和固定方式','已有；照片确认八针，疑似丝印错位待恢复测试接线；保留 INT'),
 ('允许充电电流和接口待核对','充电设定 500 mA，允许值待核对；改用双通孔直接焊线'),
 ('| 电池连接器与插头线 | 匹配实际电池间距、极性 | 1 套 | 材料已备，规格待核对，不用松散杜邦线作为成品电池连接 |','| 主电池焊线接口 | 1×2、2.54 mm 通孔焊盘 | 1 组，PCB 设计项 | J1：1=VBAT/+，2=GND/−；直接焊线，不要求电池插座 |'),
 ('本次材料；针数、针距、高度待核对','本次材料；八针，针距、高度和实际针序待核对')])
edit('docs/hardware_design.md',[
 ('../hardware/Trail1_','../hardware/fliptick/FlipTick_'),
 ('插头间距与极性、允许充电电流','出线极性、允许充电电流；J1 用 1×2、2.54 mm 通孔焊盘直接焊线'),
 ('模块外形、针数针距、固定位置、已有上拉和 INT 引出情况','模块外形、八针的真实电气映射与针距、固定位置、已有上拉和 INT 配置')])
with (root/'docs/hardware_design.md').open('a',encoding='utf8') as f:
    f.write('\n## 2026-12-01 接口与参考资料更新\n\n项目名为 FlipTick。J1 主电池接口采用 1×2、2.54 mm 通孔焊盘，1 脚 VBAT/+、2 脚 GND/−，用于直接焊线；铜箔、孔径和防拉扯固定在 PCB 阶段落实。OLED 针距 2.54 mm、M2 安装已由用户确认，四孔经旋转校正和矩形拟合的估算坐标见 [尺寸参考](../hardware/references/oled/README.md)，不作为最终钻孔图。SC7A20H 实物八针照片及疑似丝印错位问题见 [核对记录](../hardware/references/sc7a20h/README.md)，成功测试接线尚未恢复，J7/J8 仍是逻辑占位。蜂鸣器 3.3 V 初测工程及接线见 [实验说明](../experiments/01_buzzer_test/README.md)；已编译，未进行硬件测试。\n')
edit('hardware/fliptick/FlipTick_DualPCB_V0.1_review.md',[
 ('# Trail-1 原理图','# FlipTick 原理图'),('Trail1_','FlipTick_'),
 ('安装孔规格 M2。','安装孔规格 M2，排针间距 2.54 mm 已确认；四孔估算与旋转校正见 `../references/oled/README.md`。'),
 ('J1/J3/J4/J5/J6/J7/J8 含接口或封装占位','J1 已指定 1×2、2.54 mm 通孔焊线焊盘（1=VBAT/+、2=GND/−），最终孔径和焊盘尺寸在 PCB 阶段落实；J3/J4/J5/J6/J7/J8 含接口或封装占位'),
 ('1. SC7A20H 模块的正反面、排针标注和实际针序；是否引出可用于唤醒的 INT，其输出类型和极性。','1. SC7A20H 已取得八针照片；用户提示两个脚曾有相反问题，尚未找到成功测试的原始接线记录，不能按丝印冻结物理针序。INT1/INT2 可见，但输出类型、极性及唤醒配置仍需核对。'),
 ('确认前保持 R17 不装。','已准备 3.3 V 短鸣实验，编译通过但未实测；确认前保持 R17 不装。'),
 ('；排针间距也需实测。','；排针间距已确认为 2.54 mm。'),
 ('连接器规格/极性','出线极性与焊线固定')])
edit('hardware/references/oled/README.md',[
 ('X 向右、Y 向上','X 沿拟合孔行向右、Y 向上'),
 ('CSV 保留三位小数便于复算，不代表千分之一毫米的精度。','CSV 保留三位小数便于复算，不代表千分之一毫米的精度。显示坐标保留两位小数也不代表百分之一毫米精度。')])
