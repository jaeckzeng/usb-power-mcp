---
name: usb-power
description: Inspect or switch USB 5V power and D+/D− data via USB Power MCP. 用于 USB 供电、数据通断、状态查询、断电重启和循环测试。
---

# USB Power 操作

1. 读取项目根目录的 `.cursor/USB-POWER.md`。只使用 `usb-power` 服务。配置、连接测试和查询只调用 `usb_status`。工具缺失时检查客户端加载和授权。
2. 核对 `mode`、`levels`、`aliases`、`outputs`。`mock` 是模拟，`serial` 是串口模式，不能据此确认板卡身份。按实时别名对应物理通道。目标不明、记录冲突或正在烧录时暂停写入并说明。
3. 仅执行用户明确要求且属于 `outputs` 的操作。POWER 用 `power_switch`，DATA 用 `data_switch`，参数 `{"action":"on"}` 或 `{"action":"off"}`。只在要求翻转时使用 `toggle`。按别名操作可用 `usb_write`，参数为 `channel` 和整数 `level`（0 或 1）。不附带改变另一通道。
4. 写后核对反馈并调用 `usb_status`，报告模式、操作前后两路状态。超时、回读不符或断线时停止循环，先查询，不盲目重发。供电开启不证明系统已启动，数据接通不证明已枚举。
5. 循环测试需明确通道、通断时长、次数和最终状态。逐次执行并记录成功次数，说明网络延迟会影响精度。没有专用 MCP cycle 工具。
6. 仅明确要求 HEX 操作时使用 `serial_command` 的 `hex_frame`。指令 00、01 无反馈，必须另查状态。不要将密钥写入聊天、日志或工程文件。
