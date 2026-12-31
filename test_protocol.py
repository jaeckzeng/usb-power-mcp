import unittest
from unittest.mock import Mock
from control import Controller, PINS, frame


class ProtocolTests(unittest.TestCase):
    def test_activity(self):
        ctrl = Controller("mock", PINS)
        ctrl.write("POWER", 2, "本机")
        self.assertEqual(ctrl.history[0][1:], ("本机", "POWER", "开", "TX: A0 01 04 A5", "RX: A0 01 01 A2"))
        ctrl.write("POWER", 2, "本机")
        self.assertEqual(ctrl.history[0][1:], ("本机", "POWER", "关", "TX: A0 01 04 A5", "RX: A0 01 00 A1"))
        ctrl.command("A00201A3", "本机 HEX")
        self.assertEqual(ctrl.history[0][1:4], ("本机", "DATA", "未确认"))
        self.assertEqual(ctrl.history[0][-1], "RX: —")
        for source in ("MCP 读", "MCP 写", "MCP HEX", "REST"):
            ctrl.read(source)
            self.assertEqual(ctrl.history[0][1:4], (source.split()[0], "DATA", "开"))

    def test_unplug_policy(self):
        from service import Service
        from devices import DeviceMissing
        for enabled in (True, False):
            worker = Service(dict(com="COM20", auto_reconnect=enabled), "")
            worker.http = Mock(should_exit=False)
            old, new = Mock(), Mock()
            old.read.side_effect = IOError("unplugged")
            old.write.return_value = new.write.return_value = 4
            new.read.side_effect = [frame(1, 1), frame(2, 0)]
            reopen = Mock(side_effect=[DeviceMissing("gone"), DeviceMissing("gone"), new])
            ctrl = worker.controller = Controller("serial", PINS, old, reopen=reopen)
            ctrl.on_missing = worker.device_missing
            for _ in range(3):
                ctrl.retry_at = 0
                with self.assertRaises(IOError):
                    ctrl.read(None)
            self.assertEqual(worker.http.should_exit, not enabled)
            self.assertEqual(worker.cancel.is_set(), not enabled)
            self.assertEqual(sum("COM20 设备已断开" in " ".join(line) for line in ctrl.history), 1)
            ctrl.retry_at = 0
            if enabled:
                ctrl.read(None)
                self.assertFalse(ctrl.missing)
                self.assertEqual(ctrl.raw, 1)
                self.assertIn("重连成功", ctrl.history[0])
            else:
                with self.assertRaises(IOError):
                    ctrl.read(None)
                self.assertEqual(reopen.call_count, 1)
            ctrl.close()

    def test_commands(self):
        for ch, name in enumerate(PINS, 1):
            ctrl = Controller("mock", PINS)
            for op, expected in enumerate((None,None,0,1,0,0)):
                tx = f"A0 0{ch} 0{op} A{ch+op}"
                result = ctrl.command(tx)
                self.assertEqual(result["state"], expected)
                self.assertEqual(result["tx"], tx)
                self.assertEqual(ctrl.read()["levels"][name], (0,1,0,1,0,0)[op])
            self.assertEqual(ctrl.raw, 0)

    def test_alias_and_permissions(self):
        ctrl = Controller("mock", ["DATA"], aliases={"DATA":"dmdp"})
        ctrl.write("DMDP",1)
        self.assertEqual(ctrl.read()["levels"], {"POWER":0,"DATA":1})
        for cmd in ("A00103A4","A00101A2","A00104A5","A00205A6","A00305A8","FF","xx"):
            with self.assertRaises((ValueError,PermissionError)):
                ctrl.command(cmd)

    def test_reconnect_queries_both_channels_without_replaying_toggle(self):
        old, partial, new = Mock(), Mock(), Mock()
        for port in (old, partial, new):
            port.write.return_value = 4
        old.read.side_effect = IOError("GetOverlappedResult failed (WinError 31)")
        partial.read.side_effect = [frame(1, 1), b""]
        new.read.side_effect = [frame(1, 1), frame(2, 0)]
        reopen = Mock(side_effect=[ValueError("missing"), partial, new])
        ctrl = Controller("serial", PINS, old, reopen=reopen)
        ctrl.commands.put(("POWER", 2))
        with self.assertRaises(IOError):
            ctrl.write("POWER", 2)
        old.close.assert_called_once()
        self.assertTrue(ctrl.commands.empty())
        with self.assertRaises(IOError):
            ctrl.write("POWER", 2)
        reopen.assert_not_called()
        for _ in range(2):
            ctrl.retry_at = 0
            with self.assertRaises(IOError):
                ctrl.read(None)
            self.assertTrue(ctrl.reconnecting)
            self.assertIsNone(ctrl.raw)
        partial.close.assert_called_once()
        ctrl.retry_at = 0
        self.assertEqual(ctrl.read(None)["levels"], {"POWER": 1, "DATA": 0})
        self.assertFalse(ctrl.reconnecting)
        self.assertFalse(ctrl.error)
        self.assertIn("WinError 31", ctrl.history[-1][-1])
        self.assertEqual([c.args[0] for c in new.write.call_args_list],
                         [frame(1, 5), frame(2, 5)])
        ctrl.close()
        new.close.assert_called_once()

    def test_reply(self):
        dev = Mock()
        dev.write.return_value = 4
        ctrl = Controller("serial", PINS, dev)
        for rx in (b"",frame(2,1),frame(1,0),bytes.fromhex("A00101FF")):
            dev.read.return_value = rx
            with self.assertRaises(IOError):
                ctrl.write("POWER",1)
        dev.write.assert_called_with(bytes.fromhex("A00103A4"))
        dev.read.reset_mock()
        ctrl.command("A00201A3")
        dev.read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
