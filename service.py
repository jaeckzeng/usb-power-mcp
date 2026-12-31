import threading
import traceback
import uvicorn
from server import build, listeners

from server import open_device
from control import Controller

def probe_device(com, serial, baudrate):
    with open_device(dict(com=com, serial=serial, baudrate=baudrate)) as device:
        ctrl = Controller("serial", [], device)
        ctrl.read()
        return ctrl.raw

class Service(threading.Thread):
    def __init__(self, cfg, token):
        super().__init__()
        self.cfg, self.token = cfg, token
        self.http = self.controller = None
        self.error = ""
        self.cancel = threading.Event()
        self.unplugged_stop = False

    def device_missing(self):
        if self.cancel.is_set():
            return
        com = self.cfg["com"]
        if self.cfg.get("auto_reconnect", True):
            self.controller.note(com, "设备已断开，等待重连")
        else:
            self.unplugged_stop = True
            self.controller.note(com, "设备已断开，正在停止服务")
            self.controller.done.set()
            self.stop()

    def stop(self):
        self.cancel.set()
        if self.http:
            self.http.should_exit = True

    def run(self):
        hardware = None
        cfg = self.cfg
        try:
            with listeners(cfg) as sockets:
                if self.cancel.is_set():
                    return
                app, hardware = build(cfg, self.token)
                self.controller = hardware
                hardware.on_missing = self.device_missing
                hardware.monitor.start()
                self.http = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, ws="none",
                    access_log=False, timeout_graceful_shutdown=4, log_level="warning"))
                if not self.cancel.is_set():
                    self.http.run(sockets=sockets)
                    if not self.http.started and not self.cancel.is_set():
                        self.error = "服务初始化失败，请检查日志"
        except (Exception, SystemExit) as exc:
            traceback.print_exc()
            self.error = str(exc)
        finally:
            if hardware:
                try:
                    hardware.close()
                    if self.unplugged_stop:
                        hardware.note(cfg["com"], "服务已自动停止")
                except Exception as exc:
                    self.error = "释放设备失败，请检查硬件 " + str(exc)
