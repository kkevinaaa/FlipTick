# 界面设计与预览

EEZ Studio 0.29.0 安装在 `D:\EEZ-Studio\app`。双击本目录的 `open_editor.cmd` 打开 `FlipTick_UI_Sandbox/FlipTick_UI_Sandbox.eez-project`。

配置、扩展与缓存实际保存在 `D:\EEZ-Studio\user-data`，更新缓存保存在 `D:\EEZ-Studio\updater-cache`；原 AppData 路径是指向这些目录的 Windows 目录联接。不要只删除 D 盘数据目录，否则这些入口会失效。安装包原件保留在工作区 `tools/eez-studio/downloads`；用户自行下载的副本未清理。

## 使用范围

当前是最小布局试验工程，使用 LVGL 8.4.0 + EEZ Flow 模板，只有静态 `25:00` 标签。128×128是早期临时画布，尚未改为实测屏幕的128×64；该工程仅作工具练习，不作为最终布局。实屏按单色绘制，灰色用静态网点。默认模板的字体和颜色也不代表最终 OLED 效果。启用 Flow 用于后续探索时间轴，不代表已决定把 Flow 运行时加入 ESP32-C3。

在 Edit 模式中选择元素，调整右侧位置和尺寸，或从 Components Palette 添加组件；Ctrl+S 保存，F5 进入 Run 预览，Shift+F5 返回编辑，Show timeline 打开时间轴。当前没有倒计时逻辑或已设计完成的转场动画。

Build 的目标是工程内部 `generated/`，不会覆盖 `firmware/src/ui`。设计源文件可进入版本控制；生成产物和个人编辑器视图状态由本目录 `.gitignore` 忽略。

## 脚本与命令行

`.eez-project` 是 JSON，可以通过 Python、PowerShell 或 Node.js 修改页面、元素和属性。应保留对象 ID 与引用关系，并在修改后由 EEZ 检查、构建及目视预览；脚本写文件前先保存并关闭该工程，避免编辑器内的旧内容覆盖文件。

安装版自带 `--build-project`，无需另装 CLI。先保存并退出 EEZ Studio，然后在工作区 PowerShell 执行：

```powershell
$project = (Resolve-Path '.\firmware\ui\FlipTick_UI_Sandbox\FlipTick_UI_Sandbox.eez-project').Path
Start-Process -FilePath 'D:\EEZ-Studio\app\EEZ Studio.exe' -ArgumentList '--build-project', ('"' + $project + '"') -WindowStyle Hidden -Wait
```

该参数调用 EEZ 自身的工程构建/代码生成，不是编译 ESP32 固件。自动化时还应重定向并检查构建日志中的成功/错误信息，不能只依赖进程退出码。编辑器与 CLI 同时使用同一用户目录时，本机曾出现 Chromium 缓存访问错误，尽管该次工程生成成功；当前采用退出编辑器后构建的流程。尚未验证命令行导出动画视频或自动渲染截图的接口。

## 与固件衔接

产品业务状态继续由 `Lifecycle` 管理。未来 OLED 后端实现 `UiBackend::showPage`、`updateModel`、`tick` 和 `setPower`：页面切换发起一次转场，模型更新只改变时间/进度，tick 推进动画。同状态刷新不能反复重启动画；旧转场被替换后不得由过期回调切回旧页面。

当前生成代码尚未接入产品构建，也没有屏幕驱动。电脑预览只能验证布局与运行入口，不能验证实屏帧率、I²C 带宽、灰度转换或 MCU 内存占用。产品待决策和异常场景见 `../../docs/firmware_decisions.md`。
