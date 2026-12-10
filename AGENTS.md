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
- 记录具体结果、必要测试条件、证据来源及尚未验证的边界；区分用户反馈与工具验证。避免逐次工具操作流水账。
- 用户于2026-12-06要求将 `/Logs.md` 移出 `.gitignore` 并纳入 Git 同步；后续日志随授权提交一起同步。日志更新不构成自动提交授权。
