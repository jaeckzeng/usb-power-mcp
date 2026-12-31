"""Exercise the packaged activity list with real wx controls on Windows."""
import os
import sys
import tempfile

with tempfile.TemporaryDirectory() as folder:
    os.environ["LOCALAPPDATA"] = folder
    import desktop
    import wx
    from control import Controller, PINS

    log = sys.stderr
    sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
    log.close()
    app = wx.App(False)
    window = desktop.Frame()
    try:
        ctrl = Controller("mock", PINS)
        ctrl.write("POWER", 2, "本机")
        window.update_history(ctrl.history)
        assert window.details.Value.endswith("本机  POWER  开  TX: A0 01 04 A5  RX: A0 01 01 A2")
        window.history.SetSelection(0)
        ctrl.read()
        ctrl.note("COM20", "设备已断开，等待重连")
        window.update_history(ctrl.history)
        assert window.history.GetSelection() == 3
        assert window.history.rows[1][1] == "MCP"
        bitmap = wx.Bitmap(900, 40)
        dc = wx.MemoryDC(bitmap)
        for english in (False, True):
            window.english = english
            window.apply_language()
            for index in range(4):
                window.history.OnDrawItem(dc, wx.Rect(0, 0, 900, 40), index)
            assert len(window.history.widths) == 5
            assert ("Local  POWER  On" if english else "本机  POWER  开") in window.details.Value
        dc.SelectObject(wx.NullBitmap)
        ctrl.note("USB", "Error " + "x" * 240 + " WinError 31")
        window.update_history(ctrl.history)
        window.history.SetSelection(0)
        window.show_details()
        assert window.details.Value.endswith("WinError 31")
    finally:
        window.finish()
        wx.Yield()
