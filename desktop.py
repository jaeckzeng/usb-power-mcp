import os, sys, json, secrets, socket, ipaddress, traceback
from pathlib import Path

TITLE = "USB Power MCP v1.1.1"
restore_event = None

if sys.platform == "win32":
    import pywin32_bootstrap
    import ctypes
    import win32api
    import win32event
    import win32gui
    import win32process
    import winerror

    if __name__ == "__main__":
        # Create before importing wx or opening the log, including during cold starts.
        name = "Local\\USB-Power-MCP-Restore-" + win32api.GetUserName()
        restore_event = win32event.CreateEvent(None, False, False, name)
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            # Transfer foreground permission from the shell-launched process.
            hwnd = win32gui.FindWindow(None, TITLE)
            if hwnd:
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    ctypes.windll.user32.AllowSetForegroundWindow(pid)
                except win32api.error:
                    pass  # The previous window may already be closing.
            win32event.SetEvent(restore_event)
            sys.exit(0)

HOME = Path(os.environ["LOCALAPPDATA"]) / "USB-Power-MCP"
HOME.mkdir(exist_ok=True)
SETTINGS = HOME / "settings.json"
log = HOME / "desktop.log"
if log.exists() and log.stat().st_size > 1024*1024:
    log.replace(HOME / "previous.log")
sys.stderr = sys.stdout = log.open("a", encoding="utf-8", buffering=1)
import wx
from ui_text import EN, diagnostic
import wx.adv
from serial.tools.list_ports import comports
from service import Service, probe_device
from server import networks
from token_store import TokenStore
from devices import exclusions, save_exclusions
from threading import Thread
from control import PINS, validate_aliases

from artwork import ICON_SIZES, switch_bitmap


def icon(active, size=32):
    result = wx.Icon()
    result.CopyFromBitmap(switch_bitmap(size, active))
    return result


class Tray(wx.adv.TaskBarIcon):
    def __init__(self, frame):
        super().__init__()
        self.frame = frame
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_UP, frame.restore)
        self.actions = [(wx.NewIdRef(), label, fn) for label,fn in [
            ("打开设置", frame.restore), ("停止服务", frame.stop), ("退出程序", frame.quit)]]
        for key, _, fn in self.actions:
            self.Bind(wx.EVT_MENU, fn, id=int(key))

    def CreatePopupMenu(self):
        menu = wx.Menu()
        for key, label, _ in self.actions:
            menu.Append(int(key), self.frame.tr(label))
        return menu

class ActivityList(wx.VListBox):
    """Draw columns at measured offsets. Event messages span the remaining row."""
    def __init__(self, parent):
        super().__init__(parent, style=wx.BORDER_SUNKEN)
        self.rows = ()

    def OnMeasureItem(self, index):
        return self.GetCharHeight() + self.FromDIP(4)

    def OnDrawItem(self, dc, rect, index):
        dc.SetFont(self.GetFont())
        colour = wx.SYS_COLOUR_HIGHLIGHTTEXT if self.IsSelected(index) else wx.SYS_COLOUR_WINDOWTEXT
        dc.SetTextForeground(wx.SystemSettings.GetColour(colour))
        x = rect.x + self.FromDIP(4)
        y = rect.y + (rect.height - self.GetCharHeight()) // 2
        for i, value in enumerate(self.rows[index]):
            dc.DrawText(value, x, y)
            if i < len(self.widths):
                x += self.widths[i]

    def set_rows(self, rows):
        self.rows = rows
        # Measure with the active Windows font, including CJK fallback and DPI.
        self.widths = [max(self.GetTextExtent(row[i])[0] for row in rows
                           if i < len(row) - 1) + self.FromDIP(10)
                       for i in range(max(map(len, rows), default=1) - 1)]
        self.SetItemCount(len(rows))
        self.Refresh()


class Frame(wx.Frame):
    def __init__(self):
        super().__init__(None, title=TITLE)
        self.worker = None
        self.probing = self.quitting = self.running = False
        self.tray = Tray(self)
        self.icons = [icon(False), icon(True)]
        # Windows chooses the closest size for the title bar and taskbar.
        bundle = wx.IconBundle()
        for size in ICON_SIZES:
            bundle.AddIcon(icon(False, size))
        self.SetIcons(bundle)
        self.tray.SetIcon(self.icons[0], TITLE + " · 已停止")
        self.Bind(wx.EVT_CLOSE, self.close)
        try:
            self.saved = json.loads(SETTINGS.read_text("utf8"))
            if not isinstance(self.saved,dict): self.saved = {}
        except (OSError,ValueError):
            self.saved = {}
        cfg = self.saved
        self.english = cfg.get("language") == "en"
        self.status_text = ("已停止", {})
        self.device_labels = []
        p = wx.Panel(self)
        outer = wx.BoxSizer(wx.HORIZONTAL)
        box = wx.BoxSizer(wx.VERTICAL)
        outer.Add(box,1,wx.EXPAND|wx.ALL,self.FromDIP(18))
        def section(title):
            t = wx.StaticText(p,label=title)
            t.SetFont(t.GetFont().Bold())
            t.SetForegroundColour("#126457")
            box.Add(t,0,wx.BOTTOM,self.FromDIP(8))
        def row(label, *items, bottom=9):
            line = wx.BoxSizer(wx.HORIZONTAL)
            if label:
                t = wx.StaticText(p,label=label,size=self.FromDIP((92,-1)))
                line.Add(t,0,wx.ALIGN_CENTER_VERTICAL)
            for i,obj in enumerate(items):
                line.Add(obj, int(i==0), wx.ALIGN_CENTER_VERTICAL|wx.RIGHT,self.FromDIP(5))
            box.Add(line,0,wx.EXPAND|wx.BOTTOM,self.FromDIP(bottom))
        def btn(label,fn):
            b = wx.Button(p,label=label)
            b.Bind(wx.EVT_BUTTON,fn)
            return b
        section("设备与通道")
        self.device = wx.Choice(p,size=self.FromDIP((330,-1)))
        refresh = btn("刷新",self.scan)
        row("串口 / 设备", self.device,refresh)
        self.probe_btn = btn("检测设备", self.probe)
        self.exclude_btn = btn("加入排除列表", self.exclude)
        self.manage_btn = btn("管理排除列表", self.manage)
        row("设备管理", self.probe_btn, self.exclude_btn, self.manage_btn)
        self.device.Bind(wx.EVT_CHOICE, self.select)
        self.profiles = dict(cfg.get("alias_profiles", {}))
        self.saved_profiles = dict(self.profiles)
        self.profile = None
        self.pins = []
        for name in PINS:
            check = wx.CheckBox(p,label=name,size=self.FromDIP((83,-1)))
            check.SetValue(name in cfg.get("outputs",PINS))
            self.pins.append(check)
        pin_grid = wx.GridSizer(rows=1, cols=2, vgap=self.FromDIP(9), hgap=self.FromDIP(5))
        for check in self.pins:
            pin_grid.Add(check, 0, wx.EXPAND)
        pin_row = wx.BoxSizer(wx.HORIZONTAL)
        pin_row.Add(wx.StaticText(p, label="允许写入", size=self.FromDIP((92, -1))))
        pin_row.Add(pin_grid, 1, wx.EXPAND | wx.RIGHT, self.FromDIP(5))
        box.Add(pin_row, 0, wx.EXPAND | wx.BOTTOM, self.FromDIP(9))
        self.baud = wx.SpinCtrl(p,min=300,max=1000000,initial=cfg.get("baudrate",9600))
        self.reconnect = wx.CheckBox(p, label="COM 拔出后自动重连")
        self.reconnect.SetValue(cfg.get("auto_reconnect", True))
        row("Baud · 8N1", self.baud, self.reconnect)
        box.Add(wx.StaticText(p,label="CH1 POWER · USB 5V      CH2 DATA · D+ / D−"),0,wx.BOTTOM,12)
        box.AddStretchSpacer()
        section("HTTP 监听与访问权限")
        ips = ["127.0.0.1"]
        try:
            ips += sorted(set(socket.gethostbyname_ex(socket.gethostname())[2])-set(ips))
        except OSError:
            pass
        self.host = wx.ComboBox(p,choices=ips,value=cfg.get("listen",ips[0]))
        self.port = wx.SpinCtrl(p,min=1,max=65535,initial=cfg.get("port",8766))
        row("监听 IPv4", self.host,wx.StaticText(p,label="端口"),self.port)
        self.allow = wx.TextCtrl(p,value=", ".join(cfg.get("allow",["127.0.0.1/32"])))
        row("允许来源",self.allow)
        box.Add(wx.StaticText(p,label="多个 IP 或 CIDR 用逗号分隔。加入 127.0.0.1 可同时本机访问。"),0,wx.BOTTOM,8)
        self.store = TokenStore(HOME / "token.dpapi")
        try:
            stored = self.store.load()
        except Exception:
            stored = ""
            wx.CallAfter(self.alert,self.tr("无法读取已保存的令牌，请检查 Windows 用户或重新生成。"))
        self.auth = wx.CheckBox(p,label="启用令牌认证")
        self.auth.SetValue(cfg.get("token_enabled",bool(stored) or self.host.Value!="127.0.0.1"))
        self.auth.Bind(wx.EVT_CHECKBOX,self.toggle_auth)
        box.Add(self.auth,0,wx.BOTTOM,5)
        self.token = wx.TextCtrl(p,value=stored,style=wx.TE_PASSWORD|wx.TE_READONLY)
        generate = btn("生成",self.generate_token)
        row("访问令牌", self.token, generate, btn("复制",lambda e:self.copy(self.token.Value)))
        box.Add(wx.StaticText(p,label="令牌加密保存，关闭认证不删除。HTTP 仅限可信网络。"),0,wx.BOTTOM,10)
        box.AddStretchSpacer()
        section("界面语言 / Language")
        self.zh = wx.RadioButton(p, label="简体中文", style=wx.RB_GROUP)
        self.en = wx.RadioButton(p, label="English")
        (self.en if self.english else self.zh).SetValue(True)
        languages = wx.BoxSizer(wx.HORIZONTAL)
        for option in (self.zh, self.en):
            option.Bind(wx.EVT_RADIOBUTTON, self.change_language)
            languages.Add(option, 0, wx.RIGHT, self.FromDIP(28))
        box.Add(languages, 0, wx.BOTTOM, self.FromDIP(14))
        box.AddStretchSpacer()
        section("服务状态")
        self.status = wx.StaticText(p,label="已停止")
        box.Add(self.status,0,wx.BOTTOM,8)
        self.url = wx.TextCtrl(p,style=wx.TE_READONLY)
        row("MCP 地址", self.url, btn("复制地址",lambda e:self.copy(self.url.Value)))
        self.startbtn = btn("保存并启动",self.start)
        self.stopbtn = btn("停止服务",self.stop)
        self.stopbtn.Disable()
        row("",self.startbtn,self.stopbtn,btn("最小化到托盘",self.hide),btn("退出",self.quit),bottom=0)
        outer.Add(wx.StaticLine(p,style=wx.LI_VERTICAL),0,wx.EXPAND|wx.TOP|wx.BOTTOM,self.FromDIP(18))
        box = wx.BoxSizer(wx.VERTICAL)
        outer.Add(box,1,wx.EXPAND|wx.ALL,self.FromDIP(18))
        section("USB 开关")
        grid = wx.FlexGridSizer(cols=7,vgap=self.FromDIP(6),hgap=self.FromDIP(9))
        for title in ("通道","英文别名（可选）","方向","状态","关闭","打开","翻转"):
            grid.Add(wx.StaticText(p,label=title),0,wx.ALIGN_CENTER)
        self.alias_fields = {}
        self.lights = {}
        for pin in PINS:
            grid.Add(wx.StaticText(p,label=pin),0,wx.ALIGN_CENTER)
            entry = wx.TextCtrl(p,size=self.FromDIP((132,-1)))
            entry.SetToolTip("留空使用原名。英文字母开头，可含数字和下划线，最多 32 字符。")
            self.alias_fields[pin] = entry
            grid.Add(entry,0,wx.ALIGN_CENTER)
            direction = wx.StaticText(p,label="—",size=self.FromDIP((42,-1)),style=wx.ALIGN_CENTER|wx.ST_NO_AUTORESIZE)
            level = wx.StaticText(p,label="—",size=self.FromDIP((54,-1)),style=wx.ALIGN_CENTER|wx.ST_NO_AUTORESIZE)
            level.SetFont(level.GetFont().Bold())
            grid.Add(direction,0,wx.ALIGN_CENTER)
            grid.Add(level,0,wx.ALIGN_CENTER)
            buttons = []
            for value in (0,1,2):
                b = wx.Button(p,label=("0","1","↕")[value],size=self.FromDIP((46,29)))
                b.Bind(wx.EVT_BUTTON,lambda e,n=pin,v=value:self.drive(n,v))
                b.Disable()
                grid.Add(b,0,wx.ALIGN_CENTER)
                buttons.append(b)
            self.lights[pin] = (direction,level,buttons)
        self.hex_input = wx.TextCtrl(p,value="A0 01 05 A6",size=self.FromDIP((155,-1)))
        self.send_btn = btn("发送", self.send_hex)
        self.send_btn.Disable()
        row("HEX", self.hex_input, self.send_btn)
        box.Add(grid,0,wx.BOTTOM,self.FromDIP(12))
        self.health = wx.StaticText(p,label="未连接",size=self.FromDIP((303,-1)),style=wx.ST_NO_AUTORESIZE)
        box.Add(self.health,0,wx.BOTTOM,self.FromDIP(12))
        section("最近操作（最新 100 条）")
        self.history = ActivityList(p)
        self.history.SetMinSize((grid.GetMinSize().width,
                                 7 * self.history.GetCharHeight() + self.FromDIP(30)))
        self.history_rows = ()
        box.Add(self.history, 1, wx.EXPAND)
        self.details = wx.TextCtrl(p, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_CHARWRAP)
        self.details.SetMinSize(self.FromDIP((150, 82)))
        row("", self.details, btn("复制详情", lambda e:self.copy(self.details.Value)), bottom=0)
        self.history.Bind(wx.EVT_LISTBOX, lambda e:self.show_details())
        self.fields = [self.reconnect,self.baud,self.device,refresh,self.probe_btn,self.exclude_btn,self.manage_btn,*self.pins,*self.alias_fields.values(),self.host,self.port,self.allow,self.auth,self.token,generate,self.startbtn]
        self.panel = p
        self.labels = [(c, c.Label) for c in p.Children
                       if isinstance(c, (wx.StaticText, wx.Button, wx.CheckBox)) and c != self.status and c.Label in EN]
        self.alias_hint = entry.GetToolTipText()
        # Reserve space for both languages so switching never resizes the window.
        for control, source in self.labels:
            size = control.GetEffectiveMinSize()
            control.SetLabel(EN[source])
            control.InvalidateBestSize()
            size.IncTo(control.GetEffectiveMinSize())
            control.SetMinSize(size)
        self.apply_language()
        p.SetSizerAndFit(outer)
        wrap = wx.BoxSizer(wx.VERTICAL)
        wrap.Add(p,1,wx.EXPAND)
        self.SetSizerAndFit(wrap)
        self.SetMinSize(self.GetSize())
        self.Centre()
        self.scan()
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER,self.tick,self.timer)
        self.timer.Start(250)

    def tr(self, text):
        return EN.get(text, text) if self.english else text

    def detail(self, text):
        return diagnostic(text) if self.english else str(text)

    def toggle_auth(self,event):
        old = self.saved.get("token_enabled",not self.auth.Value)
        self.saved["token_enabled"] = self.auth.Value
        try:
            self.save_settings()
        except OSError as exc:
            self.saved["token_enabled"] = old
            self.auth.SetValue(old)
            self.alert(exc)

    def generate_token(self,event):
        if self.store.path.exists() and wx.MessageBox(
                self.tr("重新生成将使旧令牌失效，继续？"),TITLE,
                wx.YES_NO|wx.NO_DEFAULT|wx.ICON_WARNING,self)!=wx.YES:
            return
        try:
            self.token.ChangeValue(self.store.generate())
            self.auth.SetValue(True)
            self.toggle_auth(None)
        except Exception as exc:
            self.alert(exc)

    def save_settings(self):
        data = dict(self.saved, language="en" if self.english else "zh")
        tmp = SETTINGS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), "utf8")
        tmp.replace(SETTINGS)

    def change_language(self, event):
        self.english = self.en.Value
        self.Freeze()
        try:
            self.apply_language()
            self.panel.Layout()
        finally:
            self.Thaw()
        try:
            self.save_settings()
        except OSError as exc:
            self.alert(("Could not save language. " if self.english else "语言保存失败 ") + str(exc))

    def apply_language(self):
        for control, source in self.labels:
            control.SetLabel(self.tr(source))
        for entry in self.alias_fields.values():
            entry.SetToolTip(self.tr(self.alias_hint))
        selection = self.device.GetSelection()
        for i, label in enumerate(self.device_labels):
            self.device.SetString(i, self.device_text(label))
        if selection >= 0:
            self.device.SetSelection(selection)
        key, values = self.status_text
        self.set_status(key, **values)
        active = self.worker and self.running and not self.worker.cancel.is_set()
        self.update_panel(self.worker.controller if active else None)
        self.history.set_rows(self.display_rows(self.history_rows))
        self.show_details()

    def device_text(self, label):
        if not self.english:
            return label
        return self.tr(label).replace("系统标识 ", EN["系统标识 "]).replace("（可能无序列号）", EN["（可能无序列号）"])

    def set_status(self, key, **values):
        self.status_text = key, values
        label = self.tr(key).format(**values)
        if key == "运行中":
            label += "   ·   " + (self.worker.cfg["com"] or self.tr("模拟设备"))
        elif key == "已停止" and self.device.GetSelection() >= 0 and values.get("selected"):
            label += "   ·   " + self.device.GetStringSelection()
        if "port" in values:
            label = values["port"] + "   ·   " + label
        self.status.SetForegroundColour("#B34214" if key.startswith(("设备已断开", "串口异常")) else wx.NullColour)
        self.status.SetLabel(label)
        self.tray.SetIcon(self.icons[int(key == "运行中")], TITLE + " · " + label)

    def alert(self,msg):
        wx.MessageBox(self.detail(self.tr(str(msg))),TITLE,wx.OK|wx.ICON_WARNING,self)

    def copy(self,value):
        if value and wx.TheClipboard.Open():
            try:
                wx.TheClipboard.SetData(wx.TextDataObject(value))
                wx.TheClipboard.Flush()
            finally:
                wx.TheClipboard.Close()

    def alias_values(self):
        return {pin:field.Value.strip() for pin,field in self.alias_fields.items() if field.Value.strip()}

    def select(self,event=None):
        _, serial = self.devices[max(0,self.device.GetSelection())]
        profile = serial.upper() or "_mock"
        if self.profile != profile:
            if self.profile is not None:
                self.profiles[self.profile] = self.alias_values()
            self.profile = profile
            for pin, field in self.alias_fields.items():
                field.ChangeValue(self.profiles.get(profile, {}).get(pin, ""))
        enabled = not self.worker and not self.probing and self.device.GetSelection() > 0
        self.reconnect.Enable(enabled)
        self.probe_btn.Enable(enabled)
        self.exclude_btn.Enable(enabled)
        if event:
            self.set_status("已停止", selected=True)

    def exclude(self,event):
        if self.worker or self.probing or self.device.GetSelection() <= 0: return
        com,sn = self.devices[self.device.GetSelection()]
        if wx.MessageBox(self.tr("排除 {com}（{sn}）？\n无序列号的设备按 COM 口排除。").format(com=com, sn=sn),
                         TITLE,wx.YES_NO|wx.NO_DEFAULT,self)!=wx.YES: return
        try:
            save_exclusions(exclusions() | {sn.upper()})
            self.scan()
        except Exception as exc:
            self.alert(exc)

    def manage(self,event):
        if self.worker or self.probing: return
        try:
            names = sorted(exclusions())
            if not names:
                wx.MessageBox(self.tr("尚未排除任何设备。"),TITLE,wx.OK,self)
                return
            with wx.MultiChoiceDialog(self,self.tr("勾选要解除排除的序列号，确定后立即生效。"),self.tr("管理排除列表"),names) as dlg:
                if dlg.ShowModal()!=wx.ID_OK: return
                remove = {names[i] for i in dlg.GetSelections()}
            if remove:
                save_exclusions(set(names) - remove)
                self.scan()
        except Exception as exc:
            self.alert(exc)

    def probe(self,event):
        if self.worker or self.probing or self.device.GetSelection() <= 0: return
        com,sn = self.devices[self.device.GetSelection()]
        baud = self.baud.Value
        msg = f"Query CH1 + CH2 on {com}?" if self.english else f"查询 {com} 两路开关状态？"

        if wx.MessageBox(msg,TITLE,wx.YES_NO|wx.NO_DEFAULT|wx.ICON_WARNING,self)!=wx.YES: return
        self.probing = True
        for field in self.fields: field.Disable()
        self.set_status("正在检测 {com}…", com=com)
        def run():
            try:
                raw = probe_device(com,sn,baud)
                wx.CallAfter(self.probe_done, com, sn, raw, None)
            except Exception as exc:
                wx.CallAfter(self.probe_done, com, sn, None, exc)
        Thread(target=run).start()

    def probe_done(self, com, sn, raw, error):
        self.probing = False
        if self.quitting:
            self.finish()
            return
        for field in self.fields: field.Enable()
        self.select()
        ok = error is None
        if ok:
            levels = "   ".join(f"{pin}={(raw>>i)&1}" for i,pin in enumerate(PINS))
            msg = f"{com} · USB Power\n{levels}"

        else:
            msg = (f"{com} ({sn}) probe or recovery failed.\n{self.detail(error)}\nCheck drivers, port usage and connection."
                   if self.english else f"{com}（{sn}）检测失败或未能恢复设备。\n{error}\n请检查驱动、串口占用和连接状态。")
        self.set_status("双通道查询通过，服务未启动" if ok else "检测失败", port=com)
        self.restore()
        wx.MessageBox(msg,self.tr("设备检测"),wx.OK|(wx.ICON_INFORMATION if ok else wx.ICON_WARNING),self)

    def scan(self,event=None):
        self.devices = [("", "")]
        self.device.Clear()
        self.device_labels = ["模拟设备  ·  无需硬件"]
        self.device.Append(self.device_text(self.device_labels[0]))
        self.device.SetSelection(0)
        try:
            blocked = exclusions()
            ports = sorted(comports())
            for port in ports:
                sn = port.serial_number or port.device
                if (port.vid,port.pid) != (0x1A86,0x7523) or not sn or sn.upper() in blocked:
                    continue
                self.devices.append((port.device,sn))
                self.device_labels.append(f"{port.device}   ·   CH340 1A86:7523   ·   {sn}")

                self.device.Append(self.device_text(self.device_labels[-1]))
                if sn==self.saved.get("serial") and port.device==self.saved.get("com"):
                    self.device.SetSelection(len(self.devices)-1)
            self.set_status("已停止   ·   发现 {count} 个候选设备   ·   已排除 {blocked} 个序列号", count=len(self.devices)-1, blocked=len(blocked))
        except Exception as exc:
            self.alert(exc)

        finally:
            self.select()

    def start(self,event):
        if self.worker or self.probing: return
        try:
            com,sn = self.devices[self.device.GetSelection()]
            host = ipaddress.IPv4Address(self.host.Value.strip())
            nets = [str(n) for n in networks(self.allow.Value)]
            if host.is_unspecified or host.is_multicast or "0.0.0.0/0" in nets:
                raise ValueError("请选择具体的监听地址和来源网段")
            token = self.token.Value if self.auth.Value else ""
            if self.auth.Value and not token:
                raise ValueError(self.tr("请先生成令牌。"))
            if not host.is_loopback and not self.auth.Value:
                warning = self.tr("未启用令牌，以下来源可直接控制设备。确认启动？")
                if wx.MessageBox(warning+"\n"+", ".join(nets),TITLE,
                                 wx.YES_NO|wx.NO_DEFAULT|wx.ICON_WARNING,self)!=wx.YES:
                    return
            aliases = validate_aliases(self.alias_values())
            pins = [x.Label for x in self.pins if x.Value]
            cfg = dict(com=com,serial=sn,auto_reconnect=self.reconnect.Value,baudrate=self.baud.Value,mode="serial" if sn else "mock",outputs=pins, aliases=aliases,
                       listen=str(host),port=self.port.Value,allow=nets,token_enabled=self.auth.Value)
            if sn:
                msg = f"Start USB Power on {com}? Writable: {pins}" if self.english else f"确认 {com} 为 USB 开关设备？允许写入 {pins}"

                if wx.MessageBox(msg,TITLE,wx.YES_NO|wx.NO_DEFAULT|wx.ICON_WARNING,self)!=wx.YES:
                    return
            self.running = False
            self.worker = Service(cfg,token)
            self.worker.start()
            for x in self.fields: x.Disable()
            self.stopbtn.Enable()
            self.set_status("正在启动…")
        except Exception as exc:
            self.alert(exc)

    def send_hex(self,event):
        if self.running and self.worker:
            self.worker.controller.commands.put(self.hex_input.Value.strip())

    def drive(self,pin,level):
        w = self.worker
        if w and self.running and not w.cancel.is_set() and pin in w.cfg["outputs"]:
            w.controller.commands.put((pin,level))

    def display_rows(self, rows):
        return tuple(tuple(self.detail(value) for value in row) for row in rows)

    def show_details(self):
        index = self.history.GetSelection()
        row = self.history.rows[max(0, index)] if self.history.rows else ()
        self.details.ChangeValue("  ".join(row))

    def update_history(self, rows):
        previous = self.history_rows
        if rows is previous:
            return
        # Anchor a scrolled view even when identical operations share a timestamp.
        top = self.history.GetVisibleBegin() if previous else 0
        selected = self.history.GetSelection()
        shift = next((i for i, line in enumerate(rows)
                      if previous and line is previous[0]), len(rows))
        self.history.Freeze()
        try:
            self.history.SetSelection(wx.NOT_FOUND)
            self.history.set_rows(self.display_rows(rows))
            if selected >= 0 and selected + shift < len(rows):
                self.history.SetSelection(selected + shift)
            if rows:
                self.history.ScrollToRow(min(top + shift, len(rows)-1) if top else 0)
            self.history_rows = rows
            self.show_details()
        finally:
            self.history.Thaw()

    def update_panel(self,ctrl):
        self.send_btn.Enable(bool(ctrl and not ctrl.reconnecting))
        raw = ctrl.raw if ctrl else None
        for i,(pin,(direction,label,buttons)) in enumerate(self.lights.items()):
            out = bool(ctrl and pin in ctrl.outputs)
            direction.SetLabel(("R/W" if out else "R") if ctrl else "—")
            value = (raw >> i) & 1 if raw is not None else None
            label.SetForegroundColour({0:"#405575",1:"#087D68",None:"#888888"}[value])
            label.SetLabel(self.tr({0:"0  关",1:"1  开",None:"—"}[value]))
            for b in buttons:
                b.Enable(out and raw is not None)
        msg = "未连接"
        if ctrl:
            msg = "读取失败，请检查设备" if ctrl.error else self.tr("模拟状态" if ctrl.mode=="mock" else "通道采样") + "   ·   " + self.tr("每 300 ms 刷新")
            if ctrl.reconnecting:
                msg = self.tr("串口异常，正在自动重连…")
            self.update_history(ctrl.history)
        self.health.SetLabel(self.tr(msg))
        self.health.SetToolTip(self.detail(ctrl.error) if ctrl and ctrl.error else "")

    def tick(self,event):
        if restore_event and win32event.WaitForSingleObject(restore_event, 0) == win32event.WAIT_OBJECT_0:
            self.restore()
        w = self.worker
        if not w: return
        if not w.is_alive():
            self.worker = None
            self.running = False
            if w.controller:
                self.update_history(w.controller.history)
            self.update_panel(None)
            self.url.Value = ""
            self.set_status("已停止")
            self.stopbtn.Disable()
            for x in self.fields: x.Enable()
            self.select()
            if w.unplugged_stop:
                self.set_status("设备已断开，服务已自动停止", port=w.cfg["com"])
            if w.error:
                self.restore()
                self.alert(w.error)
            if self.quitting: self.finish()
        elif w.http and w.http.started and not self.running and not w.cancel.is_set():
            self.running = True
            cfg = self.saved = w.cfg
            self.saved_profiles[self.profile] = dict(cfg["aliases"])
            cfg["alias_profiles"] = dict(self.saved_profiles)
            self.url.Value = f"http://{cfg['listen']}:{cfg['port']}/mcp"
            self.set_status("运行中")
            try:
                self.save_settings()
            except OSError as exc:
                self.alert(self.tr("服务已启动，保存配置失败 ")+str(exc))

        if self.worker and self.running and not w.cancel.is_set():
            ctrl = w.controller
            key = ("设备已断开，等待重连" if ctrl.missing else "串口异常，正在恢复") if ctrl.reconnecting else "运行中"
            if self.status_text[0] != key:
                self.set_status(key, **({} if key == "运行中" else {"port": w.cfg["com"]}))
            self.update_panel(ctrl)

    def stop(self,event=None):
        if self.worker:
            self.set_status("正在停止…")
            self.update_panel(None)
            self.worker.stop()
            self.stopbtn.Disable()

    def restore(self,event=None):
        if self.quitting:
            return
        self.Show()
        if self.IsIconized():
            self.Iconize(False)
        self.Raise()
        if sys.platform == "win32":
            # Request foreground activation using the permission from the launcher.
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(self.GetHandle()))

    def hide(self,event):
        if self.tray.IsIconInstalled(): self.Hide()
        else: self.Iconize()

    def close(self,event):
        if event.CanVeto():
            event.Veto()
            self.hide(event)
        else:
            self.quit()

    def quit(self,event=None):
        self.quitting = True
        if self.probing: return
        if self.worker: self.stop()
        else: self.finish()

    def finish(self):
        self.timer.Stop()
        self.tray.RemoveIcon()
        self.tray.Destroy()
        self.Destroy()

if __name__ == "__main__":
    app = wx.App(False)
    frame = Frame()
    frame.Show()
    app.MainLoop()
