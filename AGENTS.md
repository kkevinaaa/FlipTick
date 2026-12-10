# Project guidance

## Repository layout

- `experiments/` contains focused PlatformIO projects and hardware records. Reuse the motion and display experiments across parameter iterations; do not create a new project for every adjustment.
- `firmware/` contains the integrated product firmware and stable project-specific libraries.
- `hardware/` contains KiCad and production files. Do not modify these files during firmware-only tasks.
- `docs/` contains design decisions, hardware logs, and reference material.

## Firmware conventions

- Use PlatformIO with the Arduino framework for ESP32-C3.
- Keep `firmware/src/main.cpp` focused on initialization and application orchestration.
- Put reusable, hardware-tested modules under `firmware/lib/<module>/`.
- Keep pin assignments, bus addresses, and board-specific constants in one configuration header once they are confirmed.
- Do not invent hardware pin assignments or electrical parameters. Read the hardware documents or ask for confirmation.
- Avoid blocking delays in production logic unless they are required during startup or hardware stabilization.

## Experiment promotion

- Current priorities are accelerometer values/thresholds and OLED UI/animation, followed by integration on the MCU with breadboard wiring. Routine product logic can be developed directly in `firmware/` from `LIFECYCLE.md`.
- Use seconds-scale debug durations for business timers on the MCU, keeping the production state logic and real gesture/animation timing. Do not require a desktop lifecycle simulator or native unit-test stage. Restore normal durations for final checks.
- Record wiring, dependencies, test steps, observations, and conclusions in the experiment README.
- Promote code only after repeatable hardware validation and when the code has a clear consumer in the integrated firmware.
- Move reusable behavior behind a small interface; do not copy the same implementation into both an experiment and the firmware.
- Keep one-off diagnostics in `experiments/` rather than turning every test into a library.

## Verification and Git

- 网页服务固定使用 `http://127.0.0.1:8771`；更新时在同一端口停止旧版并启动新版，禁止自动另开新端口。当前正在录制时先保留录制，不中断后换端口。

- Build every PlatformIO project changed by a task when PlatformIO is available.
- State clearly when hardware verification or a local build could not be performed.
- Review `git diff` before staging. Do not include unrelated KiCad or user changes in firmware commits.
- Prefer small commits that represent one verified step. Do not commit unless the user requests it.

## Progress log

- 用户要求在项目根目录维护 `Logs.md`，按北京时间 `YYYY-MM-DD` 日期组织，同日内容合并到同一日期下。
- 后续完成实质工作、验证、设计决定或发现影响进度的阻碍时，自动更新日志，无需逐次询问。
- 只记录影响实验、设计或进度判断的内容：问题与原因、采用的修改、必要条件、结果、证据及未验证项，区分用户反馈与工具验证。
- 省略常规串口连接/释放、服务启停、文件整理、构建上传、写入校验、ready状态和提交准备；只有它们造成故障或改变实验条件时才写明。
- 不记录不影响实验结论的口误、记错规则、道歉及其纠正过程，也不记录临时脚本报错、重试等执行细节；若确实使测试无效或改变结果，只保留原因和对结论的影响。
- 同日同主题合并为连贯记录，删除重复的背景、参数、验证声明和过程说明。保留改变结论的失败条件、硬件损伤、版本差异及必要证据入口，不能把未验证写成通过，也不能用新规则覆盖旧实验的实际条件。
- 使用简洁自然的中文，以实验和设计事实为主。更新文档或整理日志本身不写进实验日志；日志不复述聊天，也不需要逐项声明没有改硬件、没有提交或没有推送。
- 记录密度以“测得什么、当时条件、证据在哪”为准；未验证项直接写具体内容，不反复追加“不等于精度通过”等泛化限定。
- 用户于2026-12-06要求将 `/Logs.md` 移出 `.gitignore` 并纳入 Git 同步；后续日志随授权提交一起同步。日志更新不构成自动提交授权。
