# 复制给 Codex 或 Cursor 的配置提示词

只需替换下面的 `WINDOWS_IP`。如果启用了令牌，把“密钥”一栏填为 `USB_POWER_MCP_TOKEN`，实际密钥放到客户端环境变量中。没有密钥就留空。可将下载的 `docs/clients` 目录一起提供给 AI。

~~~text
请在当前固件工程配置 USB Power MCP 和配套 Skill。
Windows IP：WINDOWS_IP
密钥（可选，仅填环境变量名）：

自动识别当前客户端和工程根目录，不要询问 Ubuntu IP、工程目录或板卡参数。只配置 usb-power，地址为 http://<上方IP>:8766/mcp。密钥留空不加认证字段，不追问密钥，不改服务端。任何时候都不要输出或保存密钥明文。

优先使用已提供的 docs/clients 模板。若没有，请在 https://github.com/jaeckzeng/usb-power-mcp/tree/main/docs/clients 查找对应文件。先核对内容，备份原配置，保留其他服务、指令、规则及已有项目记录。只改当前项目，不覆盖不同的同名服务。
- Codex：合并 codex/config.lan.toml 到 .codex/config.toml，替换模板 IP。保留已有顶层 developer_instructions 并合并引导句。安装 codex/USB-POWER.md 到 .codex/USB-POWER.md，安装 codex/skills/usb-power/SKILL.md 到 .agents/skills/usb-power/SKILL.md。
- Cursor：合并 cursor/mcp.lan.json 到 .cursor/mcp.json，替换模板 IP。将 cursor/USB-POWER.md、cursor/skills/usb-power/SKILL.md 和 cursor/rules/usb-power.mdc 按原相对结构放入 .cursor。
- 仅在提供密钥变量时，Codex 设置 bearer_token_env_var，Cursor 设置 headers.Authorization 为 Bearer ${env:变量名}。不自动批准工具调用。
- 若取不到模板，仍可用 Codex 的 [mcp_servers.usb-power] 或 Cursor 的 mcpServers.usb-power 配置 url，并明确报告缺失的 Skill 和文档。
校验配置，列出实际安装文件和重载步骤。只调用 usb_status 验证，报告模式、POWER、DATA、别名与写权限。不可写入、翻转或发送串口命令。未验证的项目明确标记。
~~~
