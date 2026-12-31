# USB Power MCP

Windows 桌面工具，通过 CH340（1A86:7523）分别控制 USB 5V 和 D+/D−。
默认使用 9600 baud、8N1，HTTP 地址为 http://127.0.0.1:8766/mcp。

[产品与 Windows 桌面需求及验收记录](docs/windows-desktop-requirements.md)

[用 AI 快速配置 Codex 或 Cursor，只需 Windows IP](docs/clients/AI-setup.md)

## 启动

本地开发版依赖 runtime 和 build/app，更新源码后退出应用并运行 ./build-local.ps1 重新构建。run-local.cmd 同样使用独立 EXE。

本机双击 [USB-Power-MCP.exe](USB-Power-MCP.exe) 打开窗口，选择 COM20 并点击“保存并启动”。再次打开会唤回原窗口。请从该窗口手动固定到任务栏。串口变更或换设备后先核实硬件，
CH340 的 VID/PID 也会被其他串口设备使用。没有序列号时，排除项和别名按 COM 口保存。
服务独占串口，启动只查询，停止不改变开关。关闭窗口会收至托盘，停止服务或退出程序会释放串口。

v1.1.1 默认勾选「COM 拔出后自动重连」。取消勾选后，检测到原设备移除会自动停止服务。重连只查询两路状态，不重发失败的开关指令。
最近操作按时间、来源（本机、MCP、REST）、通道、状态、发送帧 TX、回复帧 RX 分列。选中记录可查看并复制完整详情。无回复指令显示「未确认」。

从源码运行可在 Windows x64 Python 3.12 环境执行以下命令，手动选择模拟或真实设备。

~~~powershell
python -m pip install -r requirements-desktop.txt
python desktop.py
~~~

无界面模式请复制 config.example.json 为 config.json，选择 mock 或 serial，设置 com、baudrate 和 outputs，
再运行 python server.py。不要和桌面服务同时使用同一端口或设备。
桌面设置和日志独立保存在 %LOCALAPPDATA%\USB-Power-MCP。
允许写入的通道由勾选框或 outputs 决定，取消勾选后仍可查询。
## v1.1.0 局域网及 Ubuntu 调用

旧版 v1.0.0 不支持以下 REST 和持久令牌功能。请先停止服务，修改设置，再保存并启动。

1. 监听 IPv4 选择 Windows 网卡地址，将下文 WINDOWS_IP 替换为该地址。端口 8766。
2. 允许来源可填 127.0.0.1,10.0.0.93,10.0.0.25 或混合 CIDR，如 127.0.0.1,10.0.0.93,192.168.6.0/24。支持中英文逗号、分号、空格，单 IP 等价于 /32。
3. 选用局域网地址且允许 127.0.0.1 时，同时监听本机回环。两个入口共用权限和令牌。防火墙仅放行需要的地址。
4. 点击生成即启用认证。令牌用 Windows DPAPI 加密保存在当前用户 %LOCALAPPDATA%\USB-Power-MCP\token.dpapi，退出或升级后继续使用。复制可取回令牌，重新生成需确认并同步更新客户端。取消勾选只关闭校验，重新勾选复用旧值。
5. 关闭认证后白名单中的客户端均可按写权限操作设备。局域网免令牌启动需确认。HTTP 明文传输，仅限可信网络。服务冷启动仍需手动启动。
6. 无界面模式 config.json 的 allow 可使用字符串数组。token_enabled 为 true 时必须设置环境变量 USB_POWER_MCP_TOKEN（至少 32 个无空格可打印 ASCII 字符），false 时忽略令牌。旧配置未指定该项时，局域网仍强制令牌。
7. Codex 和 Cursor 使用各自项目配置内的 `env`，无需设置系统环境变量。见[客户端安装说明](docs/clients/README.md)。

Ubuntu 示例（默认免令牌，启用认证时再设置 USB_POWER_MCP_TOKEN）

~~~bash
base=http://WINDOWS_IP:8766
auth=()
if [[ -n "${USB_POWER_MCP_TOKEN:-}" ]]; then
  auth=(-H "Authorization: Bearer $USB_POWER_MCP_TOKEN")
fi
curl -fsS "${auth[@]}" "$base/api/status"
~~~

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| POST | /api/power/on、/api/power/off、/api/power/toggle、/api/power/query | 5V 开关 |
| POST | /api/data/on、/api/data/off、/api/data/toggle、/api/data/query | D+ 和 D− 开关 |
| POST | /api/power/cycle | 可选 JSON {"delay_ms":3000}，允许 100 至 30000 毫秒，期间其他硬件操作等待 |
| POST | /api/serial | JSON {"hex_frame":"A0 01 05 A6"} |

401 表示认证失败，403 表示来源或权限受限。通信异常先查询实际状态，避免重复翻转。

## Ubuntu 远程嵌入式开发 · Codex 与 Cursor

**只填 Windows IP 即可。** 打开[AI 配置提示词](docs/clients/AI-setup.md)，替换 `WINDOWS_IP`，粘贴到当前项目的 Codex 或 Cursor。密钥留空时只配置 URL。令牌可留空。非空时使用客户端配置内的 `env`。如不希望将令牌发给 AI，使用安装脚本的 `--token` 隐藏输入。

本例中 `10.0.0.93` 是 Ubuntu 开发机，只用于 Windows 端的允许来源。客户端自动使用当前工作区，无需提供 Ubuntu 地址或工程目录。

### 连接模型

~~~mermaid
flowchart LR
    subgraph U["Ubuntu 开发机 · 10.0.0.93"]
      A["Codex / Cursor"]
      B["固件源码、编译和测试"]
      A --> B
    end
    subgraph W["Windows 硬件主机 · WINDOWS_IP"]
      P["USB Power MCP · 8766"]
    end
    A -->|"HTTP /mcp"| P
    P -->|"CH340 串口"| S["USB 开关"]
    S -->|"CH1 5V · CH2 D+/D−"| D["目标开发板"]
    B -.->|"固件交付"| F["可访问烧录器的主机及烧录工具"]
    F -.->|"实际烧录链路"| D
~~~

Windows 主机负责把网络请求转成 USB 串口操作。**控制通道与固件传输通道需要分别确认。** CH2 控制 D+/D− 通断，不能通过 MCP 把 Windows 的 USB 设备映射到 Ubuntu。

- 烧录器接在 Ubuntu 时，在 Ubuntu 执行项目已有的烧录命令。若依赖 CH2，先核对数据线的上游主机确为 Ubuntu。
- 烧录器只在 Windows 可见时，需要另行配置固件传输和 Windows 端烧录工具。本项目未提供远程命令执行或 USB 转发。
- 仅连接 MCP 时无需填写板卡信息。实物通断前确认目标设备，避免中断正在执行的烧录或写入。

### Windows 端准备

1. USB Power 选择实际串口，监听 `WINDOWS_IP:8766`。允许来源示例为 `127.0.0.1,10.0.0.93`。请换成实际地址。如果客户端经 SSH 远程开发、容器或代理运行，确认 Windows 看到的实际源 IP。
2. 启动 USB Power 服务，仅对所需客户端放行端口。Ubuntu 使用 Windows 的 IP，`127.0.0.1` 指向客户端自身。

### 让 AI 安装 MCP、Skill 和项目说明

在固件工程中打开 [AI 配置提示词](docs/clients/AI-setup.md)，只需替换 Windows IP。也可以按[完整安装清单](docs/clients/README.md)使用脚本或手动合并。默认无认证，填写令牌时使用 [Codex 认证模板](docs/clients/codex/config.token.toml) 或 [Cursor 认证模板](docs/clients/cursor/mcp.token.json) 与本地转发脚本。请勿提交含明文令牌的配置。

| 客户端 | 本机 / 远程 MCP | 项目说明 | Skill 与规则 |
| --- | --- | --- | --- |
| Codex | [本机](docs/clients/codex/config.toml) / [局域网](docs/clients/codex/config.lan.toml) | [USB-POWER.md](docs/clients/codex/USB-POWER.md) | [Skill](docs/clients/codex/skills/usb-power/SKILL.md) |
| Cursor | [本机](docs/clients/cursor/mcp.json) / [局域网](docs/clients/cursor/mcp.lan.json) | [USB-POWER.md](docs/clients/cursor/USB-POWER.md) | [Skill](docs/clients/cursor/skills/usb-power/SKILL.md) · [规则](docs/clients/cursor/rules/usb-power.mdc) |

重载后只调用 `usb_status` 验证。`mock` 代表模拟设备，`serial` 代表串口模式。配置阶段不改变设备状态。

**相关项目**　需要控制 BOOT、RESET 等板级 IO 时，可参考独立的 [FTDI GPIO MCP](https://github.com/jaeckzeng/ftdi-gpio-mcp)。

## Windows 本机 Codex

以下命令只添加 MCP，不安装项目 Skill。已按上表安装时无需重复执行。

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
