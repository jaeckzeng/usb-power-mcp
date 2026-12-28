import socket
import threading
import traceback
import uvicorn
from server import build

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

    def stop(self):
        self.cancel.set()
        if self.http:
            self.http.should_exit = True

    def run(self):
        hardware = None
        cfg = self.cfg
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind((cfg["listen"], cfg["port"]))
                if self.cancel.is_set():
                    return
                app, hardware = build(cfg, self.token)
                self.controller = hardware
                hardware.monitor.start()
                self.http = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, ws="none",
                    access_log=False, timeout_graceful_shutdown=4, log_level="warning"))
                if not self.cancel.is_set():
                    self.http.run(sockets=[sock])
                    if not self.http.started and not self.cancel.is_set():
                        self.error = "服务初始化失败，请检查日志"
        except (Exception, SystemExit) as exc:
            traceback.print_exc()
            self.error = str(exc)
        finally:
            if hardware:
                try:
                    hardware.close()
                except Exception as exc:
                    self.error = "释放设备失败，请检查硬件 " + str(exc)
