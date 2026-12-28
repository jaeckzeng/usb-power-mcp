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
| `--token` | 无需传值。开启后引用 `USB_POWER_MCP_TOKEN`。默认本机和局域网均不带认证头 |
| `--dry-run` | 预览，不写文件 |

配置合并前将原文件备份至用户目录 `~/.usb-power-mcp/backups/`，备份可能含其他服务的凭据，请勿提交。重复运行保留已有 Skill、规则、项目记录和其他服务。若同名服务设置不同，脚本停止，请核对后手动合并。Cursor 配置需为标准 JSON，含注释时请手动合并。不要把同一服务重复添加到项目和全局配置。

## 手动安装清单

只选本机或局域网其中一种 MCP 模板。将 `WINDOWS_IP` 替换为实际 IP，局域网模板也使用右侧列出的正式文件名。所有目标路径相对于固件工程根目录。

| 内容 | Codex | Cursor |
| --- | --- | --- |
| 本机配置 | [config.toml](codex/config.toml) → `.codex/config.toml` | [mcp.json](cursor/mcp.json) → `.cursor/mcp.json` |
| 局域网配置 | [config.lan.toml](codex/config.lan.toml) → `.codex/config.toml` | [mcp.lan.json](cursor/mcp.lan.json) → `.cursor/mcp.json` |
| AI 操作说明和接线记录 | [USB-POWER.md](codex/USB-POWER.md) → `.codex/USB-POWER.md` | [USB-POWER.md](cursor/USB-POWER.md) → `.cursor/USB-POWER.md` |
| 项目 Skill | [SKILL.md](codex/skills/usb-power/SKILL.md) → `.agents/skills/usb-power/SKILL.md` | [SKILL.md](cursor/skills/usb-power/SKILL.md) → `.cursor/skills/usb-power/SKILL.md` |
| 引用方式 | 顶层 `developer_instructions` 和项目 Skill | [usb-power.mdc](cursor/rules/usb-power.mdc) → `.cursor/rules/usb-power.mdc` |

Codex 需在可信工程中加载项目配置。已有顶层 `developer_instructions` 时，脚本保留原值，提示手动合并引导句。不要重复定义同名键。Codex 原生发现路径见 [Skills 文档](https://developers.openai.com/codex/skills/)。其他参考见 [Codex MCP](https://developers.openai.com/codex/mcp/) 和 [Cursor MCP](https://cursor.com/docs/context/mcp)。

## 可选认证与只读验收

开启认证时，手动安装可在 Codex 的 `[mcp_servers.usb-power]` 中加 `bearer_token_env_var = "USB_POWER_MCP_TOKEN"`，Cursor 的 `usb-power` 对象中加 `"headers": {"Authorization": "Bearer ${env:USB_POWER_MCP_TOKEN}"}`。不要填写密钥原文。

在 Ubuntu 中可用以下方式输入密钥，并从该终端启动客户端。已运行的客户端不会自动继承变量。

~~~bash
read -rsp 'USB Power token: ' USB_POWER_MCP_TOKEN; echo
export USB_POWER_MCP_TOKEN
~~~

重新打开工程。Codex 用 `/mcp`，Cursor 在 MCP 设置中确认服务。首次可以这样提问：

> 请读取 USB Power 操作说明和项目接线记录，只用 usb_status 报告模式、供电和数据状态、别名及写权限，不改变设备。

`mock` 只代表模拟设备。`serial` 表示串口模式，仍需核实目标板。401 检查认证，403 检查来源地址和权限。使用远程开发或容器时，以实际发起 MCP 请求的进程和 Windows 看到的来源地址为准。
