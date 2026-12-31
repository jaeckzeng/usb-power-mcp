import re
from devices import DeviceMissing
from threading import Lock, Event, Thread
from queue import SimpleQueue, Empty
from time import strftime, sleep, monotonic

PINS = ("POWER", "DATA")
def validate_aliases(values):
    if not isinstance(values, dict):
        raise ValueError("aliases 必须是通道到名称的映射")
    used = set(PINS)
    aliases = {}
    for pin, value in values.items():
        if pin not in PINS or not isinstance(value, str):
            raise ValueError("无效的通道或别名")
        name = value.strip()
        if not name:
            continue
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name):
            raise ValueError(f"{pin} 别名须以英文字母开头，仅允许英文字母、数字、下划线，最多 32 个字符")
        if name.upper() in used:
            raise ValueError(f"{name} 与通道原名或其他别名冲突")
        used.add(name.upper())
        aliases[pin] = name
    return aliases


class Controller:
    def __init__(self, mode, outputs, device=None, aliases=None, reopen=None):
        self.aliases = validate_aliases({} if aliases is None else aliases)
        self.names = {pin:pin for pin in PINS}
        self.names.update({name.upper():pin for pin,name in self.aliases.items()})
        self.device, self.mode = device, mode
        self.outputs = list(outputs)
        self.reopen = reopen
        self.reconnecting = False
        self.retry_at = 0
        self.on_missing = None
        self.missing = False
        self.latch = 0
        self.lock = Lock()
        self.raw = None
        self.history = ()
        self.error = ""
        self.commands = SimpleQueue()
        self.done = Event()
        self.monitor = Thread(target=self.poll,daemon=True)

    def note(self, source, text):
        if source:
            # Publish a complete snapshot without making the UI wait on USB I/O.
            prefix = "" if source in ("本机", "本机 HEX") else source + " "
            line = f"{strftime('%H:%M:%S')} {prefix}{text}"
            self.history = (line,) + self.history[:99]

    def exchange(self, channel, op, source, restoring=False):
        bit = 1 << (channel - 1)
        if op != 5 and PINS[channel-1] not in self.outputs:
            raise PermissionError("Read-only channel")
        if self.reconnecting and (self.device is None or op != 5):
            raise IOError(self.error or "Reconnecting")
        tx = frame(channel, op)
        try:
            if self.done.is_set() and not restoring:
                raise RuntimeError("Controller stopped")

            if self.device:
                self.device.reset_input_buffer()
                if self.device.write(tx) != 4:
                    raise IOError("Incomplete serial write")
                rx = self.device.read(4) if op >= 2 else b""
            else:
                if op == 4:
                    self.latch ^= bit
                elif op < 4:
                    self.latch = (self.latch & ~bit) | ((op & 1) * bit)
                rx = frame(channel, int(bool(self.latch & bit))) if op >= 2 else b""
            state = None
            if op >= 2:
                if rx not in (frame(channel, 0), frame(channel, 1)):
                    raise IOError("Invalid reply or timeout: " + rx.hex(" "))
                state = rx[2]
                if op in (2,3) and state != op-2:
                    raise IOError("Unexpected switch state")
            self.raw = None if state is None or self.raw is None else (self.raw & ~bit) | (state * bit)
            if not self.reconnecting:
                self.error = ""
            sent, reply = tx.hex(" ").upper(), rx.hex(" ").upper()
            status = ("关", "开")[state] if state is not None else "未确认"
            self.note(source, f"{PINS[channel-1]} {status} {tx.hex().upper()}→{rx.hex().upper() or '—'}")
            return dict(mode=self.mode, channel=PINS[channel-1], state=state, tx=sent, rx=reply)
        except Exception as exc:
            self.error, self.raw = str(exc), None
            if self.reopen and not self.done.is_set():
                if not self.reconnecting:
                    self.note(source or "USB", f"{PINS[channel-1]} 失败 {tx.hex().upper()} {exc}")
                self.disconnect()
            else:
                self.note(source, f"{tx.hex(' ')}   {exc}")
            raise

    def disconnect(self):
        # Called under lock. Never replay a command whose reply was lost.
        retry_delay = 1 if self.reconnecting else 0
        self.reconnecting = True
        while True:
            try:
                self.commands.get_nowait()
            except Empty:
                break
        device, self.device = self.device, None
        if device is not None:
            try:
                device.close()
            except Exception as exc:
                self.note("USB", f"close: {exc}")
        self.retry_at = monotonic() + retry_delay

    def read(self, source="MCP 读"):
        with self.lock:
            if self.reconnecting:
                if self.done.is_set() or monotonic() < self.retry_at:
                    raise IOError(self.error)
                try:
                    self.device = self.reopen()
                except Exception as exc:
                    self.retry_at = monotonic() + 1
                    self.error = str(exc)
                    if isinstance(exc, DeviceMissing) and not self.missing:
                        self.missing = True
                        if self.on_missing:
                            self.on_missing()
                    elif not self.missing and self.history and not self.history[0].endswith(self.error):
                        self.note("USB", f"重连失败 {exc}")
                    raise IOError(self.error) from exc
            levels = {name:self.exchange(i, 5, source)["state"] for i,name in enumerate(PINS,1)}
            self.raw = levels["POWER"] | (levels["DATA"] << 1)
            if self.reconnecting:
                self.reconnecting = False
                self.error = ""
                self.missing = False
                self.note("USB", "重连成功")
            return dict(mode=self.mode, aliases=self.aliases, outputs=self.outputs, levels=levels)

    def command(self, hex_frame, source="MCP HEX"):
        try:
            tx = bytes.fromhex(hex_frame)
        except ValueError:
            tx = b""
        if len(tx) != 4 or tx[1] not in (1,2) or tx[2] > 5 or tx != frame(tx[1],tx[2]):
            self.note(source, "Invalid command or checksum")
            raise ValueError("Invalid command or checksum")
        with self.lock:
            return self.exchange(tx[1],tx[2],source)

    def write(self, pin, level, source="MCP 写"):
        pin = self.names.get(pin.upper())
        if pin is None or level not in (0,1,2,3):
            raise ValueError("Invalid channel or action")
        with self.lock:
            return self.exchange(PINS.index(pin)+1,level+2,source)

    def cycle(self, delay_ms):
        if type(delay_ms) is not int or not 100 <= delay_ms <= 30000:
            raise ValueError("delay_ms must be 100..30000")
        # Serialize the whole cycle, including restoration during graceful shutdown.
        with self.lock:
            self.exchange(1,2,"REST")
            sleep(delay_ms / 1000)
            return self.exchange(1,3,"REST", restoring=True)

    def poll(self):
        while not self.done.is_set():
            try:
                self.read(None)
            except Exception:
                pass
            try:
                cmd = self.commands.get(timeout=.3)
            except Empty:
                continue
            if cmd and not self.done.is_set():
                try:
                    if isinstance(cmd,str):
                        self.command(cmd,"本机 HEX")
                    else:
                        self.write(*cmd,source="本机")
                except Exception:
                    pass

    def close(self):
        self.done.set()
        self.commands.put(None)
        if self.monitor.ident is not None:
            self.monitor.join()
        with self.lock:
            if self.device:
                self.device.close()


def frame(channel, op):
    if channel not in (1,2) or op not in range(6):
        raise ValueError("Unsupported channel or opcode")
    return bytes((0xA0, channel, op, 0xA0 + channel + op))

