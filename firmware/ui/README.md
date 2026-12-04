# 界面设计与预览

2026-12-04：可烧录初版UI已在 `firmware/src/ui/OledUiBackend.cpp` 使用U8g2实现，见 [UI设计](../../UI/README.md) 和 [上板测试](../../UI/TESTING.md)。本目录EEZ工程仍为工具练习，未生成这版UI。

安装 EEZ Studio 后，双击 `FlipTick_UI_Sandbox/FlipTick_UI_Sandbox.eez-project`，或本目录的 `open_editor.cmd` 即可打开。启动脚本通过 Windows 文件关联打开工程，不依赖软件安装位置或仓库所在路径。若系统询问打开方式，选择 EEZ Studio。工程已在 0.29.0 验证。

## 使用范围

当前是最小布局试验工程，使用 LVGL 8.4.0 + EEZ Flow 模板，只有静态 `25:00` 标签。128×128是早期临时画布，尚未改为实测屏幕的128×64；该工程仅作工具练习，不作为最终布局。实屏按单色绘制，灰色用静态网点。默认模板的字体和颜色也不代表最终 OLED 效果。启用 Flow 用于后续探索时间轴，不代表已决定把 Flow 运行时加入 ESP32-C3。

在 Edit 模式中选择元素，调整右侧位置和尺寸，或从 Components Palette 添加组件；Ctrl+S 保存，F5 进入 Run 预览，Shift+F5 返回编辑，Show timeline 打开时间轴。当前没有倒计时逻辑或已设计完成的转场动画。

Build 的目标是工程内部 `generated/`，不会覆盖 `firmware/src/ui`。设计源文件可进入版本控制；生成产物和个人编辑器视图状态由本目录 `.gitignore` 忽略。

## 脚本与命令行

`.eez-project` 是 JSON，可以通过 Python、PowerShell 或 Node.js 修改页面、元素和属性。应保留对象 ID 与引用关系，并在修改后由 EEZ 检查、构建及目视预览；脚本写文件前先保存并关闭该工程，避免编辑器内的旧内容覆盖文件。

通常直接在编辑器内使用 Build 即可。安装版也自带 `--build-project <工程文件路径>`，无需另装 CLI；自动化时先保存并退出编辑器，再调用已安装的 EEZ Studio 可执行文件。

该参数调用 EEZ 自身的工程构建/代码生成，不是编译 ESP32 固件。自动化时还应重定向并检查构建日志中的成功/错误信息，不能只依赖进程退出码。编辑器与 CLI 同时使用同一用户目录时，本机曾出现 Chromium 缓存访问错误，尽管该次工程生成成功；当前采用退出编辑器后构建的流程。尚未验证命令行导出动画视频或自动渲染截图的接口。

## 与固件衔接

产品业务状态继续由 `Lifecycle` 管理。OLED 后端实现 `UiBackend::showPage`、`updateModel`、`tick` 和 `setPower`：页面切换发起一次转场，模型更新只改变时间/进度，tick 推进动画。同状态刷新不能反复重启动画；旧转场被替换后不得由过期回调切回旧页面。

当前EEZ生成代码尚未接入产品构建，产品使用独立U8g2后端。电脑预览只能验证布局与运行入口，不能验证实屏帧率、I²C 带宽、灰度转换或 MCU 内存占用。产品待决策和异常场景见 `../../docs/firmware_decisions.md`。
