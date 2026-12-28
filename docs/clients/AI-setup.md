# 复制给 Codex 或 Cursor 的配置提示词

只填 Windows IP 即可。**令牌留空时客户端不发送认证头，填写后 AI 将令牌写入所选客户端的项目级 `env`。** 服务端仍会执行自己的令牌及白名单检查。

令牌填入聊天会进入对话，项目配置和备份也会含明文。更私密的方式是使用[安装脚本](README.md)的 `--token` 隐藏输入。请勿提交带令牌的文件。

~~~text
请在当前固件工程配置 USB Power MCP 和配套 Skill。
Windows IP：WINDOWS_IP
令牌（可选，留空则不使用令牌认证）：

自动识别当前客户端和工程根目录，不要询问 Ubuntu IP、工程目录或板卡参数。只配置 usb-power，地址为 http://<上方IP>:8766/mcp。不要让我设置系统或 shell 环境变量，不要修改 Windows 服务端。令牌不回显、不写入命令行参数、日志或任何其他项目文档，不提交配置。不要在回复中展示含密钥的 diff。

优先使用已提供的 docs/clients 模板。若没有，请在 https://github.com/jaeckzeng/usb-power-mcp/tree/main/docs/clients 查找对应文件。先核对内容，备份原配置，保留其他服务、指令、规则及已有项目记录。只改当前项目，不覆盖不同的同名服务。
- Codex：合并 codex 对应模板 到 .codex/config.toml，替换模板 IP。保留已有顶层 developer_instructions 并合并引导句。安装 codex/USB-POWER.md 到 .codex/USB-POWER.md，安装 codex/skills/usb-power/SKILL.md 到 .agents/skills/usb-power/SKILL.md。
- Cursor：合并 cursor 对应模板 到 .cursor/mcp.json，替换模板 IP。将 cursor/USB-POWER.md、cursor/skills/usb-power/SKILL.md 和 cursor/rules/usb-power.mdc 按原相对结构放入 .cursor。
- 令牌为空或只有空格：使用 codex/config.lan.toml 或 cursor/mcp.lan.json，直接连接 HTTP，不配置认证头、env 或转发脚本，不追问令牌。若服务端要求认证，报告 401。
- 令牌非空：使用 codex/config.token.toml 或 cursor/mcp.token.json。将 docs/clients/usb_power_stdio.py 复制到所选客户端的 .codex 或 .cursor 目录。核对脚本后将 command 设置为当前主机 Python 3 的绝对路径，args 中 BRIDGE_PATH 换成脚本绝对路径，WINDOWS_IP 换成上方 IP。将令牌原值写到该服务 env.USB_POWER_MCP_TOKEN，替换 TOKEN_VALUE，不加 Bearer 前缀。不要在此项再写 url、headers 或 bearer_token_env_var。不要把令牌写入脚本。只在该配置可保持私有时写入，若已纳入 Git 跟踪，先提示我处理。
- 无法取得认证模板或脚本时不要降级为免认证，也不要猜测配置。保留原配置并说明缺失项。不要自动批准工具调用。
校验语法、路径和变量是否已填，列出安装文件与重载步骤。仅调用 usb_status 验证，报告模式及两路状态，不操作硬件。标明未验证项。
~~~
