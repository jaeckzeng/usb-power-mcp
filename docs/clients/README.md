# 把 USB Power 加到当前工程

先在 Windows 打开 USB Power MCP 并启动服务。首次可选模拟设备。Ubuntu 上打开自己的固件工程，将 [AI 配置提示词](AI-setup.md) 中的 `WINDOWS_IP` 替换为 Windows 地址后复制给 Codex 或 Cursor。没有密钥时只需改这一处。客户端模板只配置 `usb-power`。

## 安装脚本

在目标固件工程根目录执行。将 `KIT` 指向已下载的本项目 `docs/clients` 目录，保留整个目录结构。使用 Python 3.11 或更新版本，按客户端选一条命令。脚本只写当前工程，不连接设备。

~~~bash
KIT="$HOME/usb-power-mcp/docs/clients"
python3 "$KIT/install.py" --client codex --host WINDOWS_IP
python3 "$KIT/install.py" --client cursor --host WINDOWS_IP
~~~

Windows 本机可在解压后的便携包目录使用内置 Python，指定目标工程。运行脚本前先将路径换成自己的工程。

~~~powershell
.\runtime\python.exe -B .\docs\clients\install.py --client codex --project "D:\Firmware\BoardA"
~~~

| 参数 | 行为 |
| --- | --- |
| `--client codex` 或 `--client cursor` | 只安装所选客户端 |
| `--project` | 默认为当前工作目录，必须已存在 |
| `--host`、`--port` | 默认 `127.0.0.1`、`8766`。远程填 Windows 实际 IPv4 |
| `--token` | 交互式隐藏输入令牌，回车留空使用 HTTP 直连。非空时写入所选客户端的项目级 env |
| `--dry-run` | 预览，不写文件 |

配置合并前将原文件备份至用户目录 `~/.usb-power-mcp/backups/`，备份可能含其他服务的凭据，请勿提交。重复运行保留已有 Skill、规则、项目记录和其他服务。若同名服务设置不同，脚本停止，请核对后手动合并。Cursor 配置需为标准 JSON，含注释时请手动合并。不要把同一服务重复添加到项目和全局配置。

## 手动安装清单

只选本机或局域网其中一种 MCP 模板。将 `WINDOWS_IP` 替换为实际 IP，局域网模板也使用右侧列出的正式文件名。所有目标路径相对于固件工程根目录。

| 内容 | Codex | Cursor |
| --- | --- | --- |
| 本机配置 | [config.toml](codex/config.toml) → `.codex/config.toml` | [mcp.json](cursor/mcp.json) → `.cursor/mcp.json` |
| 局域网配置 | [config.lan.toml](codex/config.lan.toml) → `.codex/config.toml` | [mcp.lan.json](cursor/mcp.lan.json) → `.cursor/mcp.json` |
| 带令牌配置 | [config.token.toml](codex/config.token.toml) → `.codex/config.toml` | [mcp.token.json](cursor/mcp.token.json) → `.cursor/mcp.json` |
| AI 操作说明和接线记录 | [USB-POWER.md](codex/USB-POWER.md) → `.codex/USB-POWER.md` | [USB-POWER.md](cursor/USB-POWER.md) → `.cursor/USB-POWER.md` |
| 项目 Skill | [SKILL.md](codex/skills/usb-power/SKILL.md) → `.agents/skills/usb-power/SKILL.md` | [SKILL.md](cursor/skills/usb-power/SKILL.md) → `.cursor/skills/usb-power/SKILL.md` |
| 引用方式 | 顶层 `developer_instructions` 和项目 Skill | [usb-power.mdc](cursor/rules/usb-power.mdc) → `.cursor/rules/usb-power.mdc` |

Codex 需在可信工程中加载项目配置。已有顶层 `developer_instructions` 时，脚本保留原值，提示手动合并引导句。不要重复定义同名键。Codex 原生发现路径见 [Skills 文档](https://developers.openai.com/codex/skills/)。其他参考见 [Codex MCP](https://developers.openai.com/codex/mcp/) 和 [Cursor MCP](https://cursor.com/docs/context/mcp)。

## 可选认证与只读验收

**留空**时使用原来的 HTTP 模板，客户端不发送令牌，白名单仍生效。服务端开启认证时会返回 401。

**填写令牌**时推荐在前面的安装命令末尾加 `--token`，在终端提示后输入原始令牌。脚本会安装[转发脚本](usb_power_stdio.py)并写入客户端配置，无需 export、修改 shell 配置或系统环境变量。

Codex 的 `env` 是给本地 stdio 进程的配置。带令牌时两个客户端均启动本地 Python 脚本，从各自的服务 `env` 读取令牌，再发送带 Bearer 头的请求到 Windows。脚本仅使用标准库，适用于本项目的无状态 JSON HTTP 服务，不开放额外端口。参见 [Codex MCP 的 STDIO 和 HTTP 配置区别](https://developers.openai.com/codex/mcp/)。

手工安装时仅选择带令牌模板，复制脚本至 `.codex/usb_power_stdio.py` 或 `.cursor/usb_power_stdio.py`。替换 `WINDOWS_IP`、`BRIDGE_PATH` 和 `TOKEN_VALUE`，使用实际 Python 和脚本绝对路径。不要混用 HTTP 的 `url` 与 stdio 的 `command`。只在受信任的工程使用经核对的脚本。

- Codex 写入 `.codex/config.toml` 中 `[mcp_servers.usb-power]` 的 `env = { USB_POWER_MCP_TOKEN = "TOKEN_VALUE" }`。
- Cursor 写入 `.cursor/mcp.json` 中 `mcpServers.usb-power` 的 `"env": {"USB_POWER_MCP_TOKEN": "TOKEN_VALUE"}`。
- 令牌在客户端配置和可能的备份中是明文。避免加入版本控制，已跟踪的文件仅加入 .gitignore 不会停止跟踪。令牌更换后更新该项并重载。若要关闭认证，先确认服务端允许，再用直连条目替换该服务，不要只清空 env。
- 移动工程后核对绝对路径。已有不同的同名服务时安装脚本会保留原值，按上述说明手动合并。

重新打开工程。Codex 用 `/mcp`，Cursor 在 MCP 设置中确认服务。首次可以这样提问：

> 请读取 USB Power 操作说明和项目接线记录，只用 usb_status 报告模式、供电和数据状态、别名及写权限，不改变设备。

`mock` 只代表模拟设备。`serial` 表示串口模式，仍需核实目标板。401 检查认证，403 检查来源地址和权限。使用远程开发或容器时，以实际发起 MCP 请求的进程和 Windows 看到的来源地址为准。
