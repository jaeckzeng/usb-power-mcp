"""Desktop translations. Keep protocol values and stored GPIO history unchanged."""
import re

EN = {
    "COM 拔出后自动重连": "Reconnect on COM removal",
    "设备已断开，等待重连": "Disconnected, waiting to reconnect",
    "设备已断开，服务已自动停止": "Disconnected, service stopped automatically",
    "串口异常，正在恢复": "Serial error, recovering",
    "复制详情": "Copy details", "串口异常，正在自动重连…": "Serial error, reconnecting…",
    "发送":"Send", "翻转":"Toggle",
    "打开设置": "Open settings", "停止服务": "Stop service", "退出程序": "Exit",
    "设备与通道": "Device and switches", "刷新": "Refresh", "串口 / 设备": "Port / device",
    "检测设备": "Probe device", "加入排除列表": "Exclude", "管理排除列表": "Manage exclusions",
    "设备管理": "Actions", "允许写入": "Writable",
    "HTTP 监听与访问权限": "HTTP and access control", "监听 IPv4": "Listen IPv4",
    "端口": "Port", "允许来源": "Allow from",
    "多个 IP 或 CIDR 用逗号分隔。加入 127.0.0.1 可同时本机访问。":
        "Comma-separated IPs/CIDRs. Add 127.0.0.1 for local access.",
    "启用令牌认证":"Require token",
    "无法读取已保存的令牌，请检查 Windows 用户或重新生成。":"Cannot load token. Check Windows account or regenerate.",
    "重新生成将使旧令牌失效，继续？":"Replace the existing token? Clients will need the new token.",
    "未启用令牌，以下来源可直接控制设备。确认启动？":"No token required. These sources can control your device. Start?",
    "请先生成令牌。":"Generate a token first.",
    "生成": "Generate", "访问令牌": "Access token", "复制": "Copy",
    "令牌加密保存，关闭认证不删除。HTTP 仅限可信网络。":"Token retained when disabled. Use HTTP on trusted networks only.",
    "服务状态": "Service status", "已停止": "Stopped", "MCP 地址": "MCP URL",
    "复制地址": "Copy URL", "保存并启动": "Save and start", "最小化到托盘": "Hide to tray",
    "退出": "Exit", "USB 开关": "USB switches", "通道": "Channel",
    "英文别名（可选）": "Alias (optional)", "方向": "Mode", "状态": "State",
    "关闭": "Off", "打开": "On", "未连接": "Disconnected",
    "最近操作（最新 100 条）": "Recent activity (last 100)",
    "留空使用原名。英文字母开头，可含数字和下划线，最多 32 字符。":
        "Leave blank for the pin name. Start with a letter. Use A–Z, a–z, digits or _ (32 characters max).",
    "尚未排除任何设备。": "No devices are excluded.",
    "勾选要解除排除的序列号，确定后立即生效。": "Select serial numbers to restore, then click OK.",
    "设备检测": "Device probe", "正在启动…": "Starting…", "正在停止…": "Stopping…",
    "请选择具体的监听地址和来源网段": "Specify a listen address and allowed source networks.",
    "输出": "Out", "输入": "In", "0  关": "0  Off", "1  开": "1  On",
    "读取失败，请检查设备": "Read failed. Check the device.",
    "模拟状态": "Simulated states", "通道采样": "Switch states", "每 300 ms 刷新": "Refresh every 300 ms",
    "模拟设备  ·  无需硬件": "Simulator  ·  No hardware required", "模拟设备": "Simulator",
    "运行中": "Running", "系统标识 ": "System ID ", "（可能无序列号）": " (possibly no serial)",
    "服务已启动，保存配置失败 ": "Service started, but settings could not be saved. ",
    "排除 {com}（{sn}）？\n无序列号的设备按 COM 口排除。":
        "Exclude {com} ({sn})?\nDevices without a serial are excluded by COM port.",
    "正在检测 {com}…": "Probing {com}…",
    "双通道查询通过，服务未启动": "Switches verified. Service is stopped.", "检测失败": "Probe failed",
    "已停止   ·   发现 {count} 个候选设备   ·   已排除 {blocked} 个序列号":
        "Stopped   ·   Candidates: {count}   ·   Excluded serials: {blocked}",
    "无输出": "No outputs",
}

# These fragments also occur inside diagnostics and timestamped activity lines.
DETAILS = {
    "设备已断开，等待重连": "Disconnected, waiting to reconnect",
    "设备已断开，正在停止服务": "Disconnected, stopping service",
    "服务已自动停止": "Service stopped automatically",
    "重连失败": "Reconnect failed",
    "重连成功": "Reconnected",
    "MCP 读": "MCP read", "MCP 写": "MCP write", "本机": "Local",
    "读取全部": "Read all", "读取失败": "Read failed", "写入成功": "Write OK", "写入失败": "Write failed",
    "别名须以英文字母开头，仅允许英文字母、数字、下划线，最多 32 个字符":
        "alias must start with a letter and contain only ASCII letters, digits or _ (32 characters max).",
    "与通道原名或其他别名冲突": "conflicts with a pin name or another alias.",
    "无效的通道或别名": "Invalid pin or alias.",
    "排除列表格式错误，暂停硬件访问": "Invalid exclusion list. Hardware access suspended.",
    "此序列号已排除，禁止启动和检测。": "Excluded serial. Starting and probing are disabled.",
    "设备缺失、序列号重复或 COM 口已变化，请刷新后重新选择。": "Device missing, duplicate serial or changed COM port. Refresh and select again.",
    "服务初始化失败，请检查日志": "Service initialization failed. Check the log.",
    "释放设备失败，请检查硬件 ": "Device release failed. Check hardware. ",
}
_PATTERN = re.compile("|".join(map(re.escape, DETAILS)))


def diagnostic(text):
    state = {"未确认": "Unconfirmed", "开": "On", "关": "Off", "失败": "Failed"}.get(str(text))
    if state:
        return state
    return _PATTERN.sub(lambda match: DETAILS[match.group()], str(text))