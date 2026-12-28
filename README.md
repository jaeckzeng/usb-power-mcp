# USB Power MCP

Windows 桌面工具，通过 CH340（1A86:7523）分别控制 USB 5V 和 D+/D−。
默认使用 9600 baud、8N1，HTTP 地址为 http://127.0.0.1:8766/mcp。

[产品与 Windows 桌面需求及验收记录](docs/windows-desktop-requirements.md)

## 启动

本地开发版依赖 runtime 和 build/app，更新源码后退出应用并运行 ./build-local.ps1 重新构建。run-local.cmd 同样使用独立 EXE。

本机双击 [USB-Power-MCP.exe](USB-Power-MCP.exe) 打开窗口，选择 COM20 并点击“保存并启动”。再次打开会唤回原窗口。请从该窗口手动固定到任务栏。串口变更或换设备后先核实硬件，
CH340 的 VID/PID 也会被其他串口设备使用。没有序列号时，排除项和别名按 COM 口保存。
服务独占串口，启动只查询，停止不改变开关。关闭窗口会收至托盘，停止服务或退出程序会释放串口。

从源码运行可在 Windows x64 Python 3.12 环境执行以下命令，手动选择模拟或真实设备。

~~~powershell
python -m pip install -r requirements-desktop.txt
python desktop.py
~~~

无界面模式请复制 config.example.json 为 config.json，选择 mock 或 serial，设置 com、baudrate 和 outputs，
再运行 python server.py。不要和桌面服务同时使用同一端口或设备。
桌面设置和日志独立保存在 %LOCALAPPDATA%\USB-Power-MCP。
允许写入的通道由勾选框或 outputs 决定，取消勾选后仍可查询。
局域网需选择具体 IPv4、限定来源网段，设置至少 32 字符令牌（无界面使用 USB_POWER_MCP_TOKEN）。
桌面令牌不保存。HTTP 明文传输，仅限可信网络。

## Codex

~~~powershell
codex mcp add usb-power --url http://127.0.0.1:8766/mcp
~~~

服务运行后在新会话中可要求“查询 USB 电源和数据状态”或“仅断开数据，保持供电”。

| 工具 | 参数 | 用途 |
| --- | --- | --- |
| usb_status | 无 | 两路状态、别名和写权限 |
| power_switch | action | CH1 5V |
| data_switch | action | CH2 D+ 和 D− 同步切换 |
| usb_write | channel, level | POWER、DATA 或自定义别名，0 关闭，1 开启 |
| serial_command | hex_frame | 单帧 HEX，如 A0 01 05 A6 |

action 可用 query、on、off、toggle。开关写入默认检查反馈。若超时请先查询实际状态，避免重复翻转。

| 操作 | CH1 POWER | CH2 DATA |
| --- | --- | --- |
| 关，无反馈 | A0 01 00 A1 | A0 02 00 A2 |
| 开，无反馈 | A0 01 01 A2 | A0 02 01 A3 |
| 关，带反馈 | A0 01 02 A3 | A0 02 02 A4 |
| 开，带反馈 | A0 01 03 A4 | A0 02 03 A5 |
| 翻转 | A0 01 04 A5 | A0 02 04 A6 |
| 查询 | A0 01 05 A6 | A0 02 05 A7 |

帧尾为前三字节之和的低 8 位。反馈第三字节 00 表示关，01 表示开。
无反馈命令返回 state=null，不能据此确认开关状态。
桌面 HEX 输入框和 MCP 使用同一套校验和权限。

## 验证

运行 python test_protocol.py 和 python test_acl.py 验证模拟协议和访问控制。
本机默认服务启动后，python smoke.py 通过 MCP 执行只读检查。
Windows 便携包由 .github/workflows/preview.yml 构建。


## Release

推送 main 自动构建 Windows x64 便携包。手动运行 Windows portable release，选择 preview 发布预览版，选择 stable 并填写与窗口一致的版本号发布正式版。发布包不包含 .h 文件。详见[打包与验收要求](docs/windows-desktop-requirements.md)第 6 节。

## v1.0.0 下载

[Windows x64 便携包](https://github.com/jaeckzeng/usb-power-mcp/releases/download/v1.0.0/usb-power-mcp-win64.zip) · [SHA-256 校验文件](https://github.com/jaeckzeng/usb-power-mcp/releases/download/v1.0.0/SHA256SUMS.txt)

完整解压，保留 runtime 目录，双击 USB-Power-MCP.exe。便携包无需单独安装 Python 或 Go。
