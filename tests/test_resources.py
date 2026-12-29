import base64
import json
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import gpu
from app.pty_session import Terminal


class ProbeTests(unittest.TestCase):
    devices = ('1, GPU-b, Other, 8192, 50, 8142, 20\n'
               '0, GPU-a, "Sample, large", 16384, 600, 15784, 75\n')

    def probe(self, processes, devices=None):
        if devices is None:
            devices = self.devices
        names = {10: "self", 20: "one", 30: "two"}
        uids = {"/proc/32101": 20, "/proc/32102": 20, "/proc/32103": 30}

        def stat(path):
            if path not in uids:
                raise PermissionError("private diagnostic")
            return SimpleNamespace(st_uid=uids[path])

        def query(args, **kwargs):
            self.assertEqual(args[0], "nvidia-smi")
            self.assertTrue(kwargs["check"])
            self.assertGreater(kwargs["timeout"], 0)
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
            data = {gpu._GPU: devices, gpu._APPS: processes}[args[1]]
            if isinstance(data, Exception):
                raise data
            return SimpleNamespace(stdout=data)

        fake_os = SimpleNamespace(getuid=lambda: 10, stat=stat, environ={})
        fake_pwd = SimpleNamespace(getpwuid=lambda uid: SimpleNamespace(pw_name=names[uid]))
        with patch.object(gpu, "os", fake_os), patch.object(gpu, "pwd", fake_pwd), \
                patch.object(gpu.subprocess, "run", side_effect=query):
            return gpu.snapshot()

    def test_account_totals_per_card(self):
        result = self.probe("GPU-a,32101,100\nGPU-a,32102,200\n"
                            "GPU-a,32103,300\nGPU-b,32101,50\n")
        self.assertEqual(result["user"], "self")
        self.assertEqual((result["notice"], result["ownerNotice"]), ("", ""))
        a, b = result["cards"]
        self.assertEqual(a["name"], "Sample, large")
        self.assertEqual(a["owners"], [
            dict(user="one", used=300, count=2), dict(user="two", used=300, count=1),
        ])
        self.assertEqual(b["owners"], [dict(user="one", used=50, count=1)])
        self.assertTrue(a["ownersKnown"] and b["ownersKnown"])
        result.pop("at")
        self.assertNotIn("3210", json.dumps(result))
        self.assertNotIn("GPU-a", json.dumps(result))

    def test_partial_process_visibility(self):
        result = self.probe("GPU-a,32101,100\nGPU-a,32104,500\nGPU-b,32102,50\n")
        a, b = result["cards"]
        self.assertFalse(a["ownersKnown"])
        self.assertTrue(b["ownersKnown"])
        self.assertEqual(a["owners"], [dict(user="one", count=1, used=100)])
        self.assertTrue(result["ownerNotice"])
        self.assertNotIn("private diagnostic", json.dumps(result))

    def test_unsupported_metrics_are_null(self):
        card, = self.probe("GPU-a,32101,20\nGPU-a,32102,[N/A]\n",
                           "0,GPU-a,Demo,1000,[N/A],N/A,[Not Supported]\n")["cards"]
        for field in ("util", "free", "used"):
            self.assertIsNone(card[field])
        self.assertFalse(card["ownersKnown"])
        self.assertIsNone(card["owners"][0]["used"])

    def test_unknown_processes_do_not_mean_empty(self):
        for data in ("private diagnostic", "MIG-unknown,32101,50\n",
                     subprocess.CalledProcessError(1, "private diagnostic")):
            with self.subTest(data=data):
                result = self.probe(data)
                self.assertTrue(result["ownerNotice"])
                self.assertFalse(any(card["ownersKnown"] for card in result["cards"]))
                self.assertNotIn("private diagnostic", json.dumps(result))

    def test_device_failure_does_not_expose_command(self):
        for data in ("", "invalid", FileNotFoundError(), subprocess.TimeoutExpired("private", 1)):
            with self.subTest(data=data):
                result = self.probe("", devices=data)
                self.assertEqual(result["cards"], [])
                self.assertTrue(result["notice"])
                self.assertNotIn("private", json.dumps(result))

    def test_empty_compute_list(self):
        result = self.probe("", "0,GPU-a,Demo,1000,0,1000,0\n")
        card, = result["cards"]
        self.assertTrue(card["ownersKnown"])
        self.assertEqual(card["owners"], [])
        self.assertEqual(card["util"], 0)

    def test_standalone_probe_over_stdin(self):
        # Isolate hardware, account and process lookups before the remote
        # script imports them. No SSH server or GPU is needed for this test.
        setup = """
import csv, io, json, subprocess, sys, time
from types import SimpleNamespace
sys.modules['os'] = SimpleNamespace(
    environ={}, getuid=lambda: 10, stat=lambda path: SimpleNamespace(st_uid=20))
sys.modules['pwd'] = SimpleNamespace(
    getpwuid=lambda uid: SimpleNamespace(pw_name={10:'self',20:'other'}[uid]))
def run(args, **kwargs):
    tables = {'--query-gpu':'0,GPU-a,Demo,1000,100,900,5',
              '--query-compute-apps':'GPU-a,32101,100'}
    return SimpleNamespace(stdout=tables[args[1].split('=')[0]])
subprocess.run = run
"""
        output = subprocess.run(
            [sys.executable, "-I", "-B", "-"], check=True, timeout=5,
            input=setup + Path(gpu.__file__).read_text(encoding="utf-8"),
            text=True, capture_output=True,
        )
        result = json.loads(output.stdout)
        self.assertEqual(output.stderr, "")
        self.assertIsInstance(result.pop("at"), int)
        self.assertEqual(result, dict(
            user="self", notice="", ownerNotice="", cards=[
                dict(index=0, name="Demo", total=1000, used=100, free=900, util=5,
                     ownersKnown=True, owners=[dict(user="other", used=100, count=1)])
            ],
        ))


class TerminalTests(unittest.TestCase):
    def start(self, code, cls=Terminal):
        terminal = cls([sys.executable, "-I", "-S", "-u", "-c", code], os.getcwd())
        self.addCleanup(terminal.close)
        return terminal

    def drain(self, terminal, offset=0, until=None):
        data = bytearray()
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            result = terminal.read(offset)
            chunk = base64.b64decode(result["data"], validate=True)
            if not result["gap"]:
                self.assertEqual(result["next"], offset + len(chunk))
            data.extend(chunk)
            offset = result["next"]
            if until is not None and until in data:
                return data, offset
            if result["done"]:
                self.assertIsNone(until, data)
                return data, offset
        self.fail(f"timeout reading synthetic terminal: {data!r}")

    def test_foreground_tty_input_and_resize(self):
        terminal = self.start("""
import os
assert os.tcgetpgrp(0) == os.getpid()
print("ready", *os.get_terminal_size(0))
line = input()
print("received", line, *os.get_terminal_size(0))
""")
        _, offset = self.drain(terminal, until=b"ready 100 30")
        terminal.resize(120, 43)
        terminal.write("你好\r")
        data, _ = self.drain(terminal, offset)
        self.assertIn("received 你好 120 43".encode(), data)

    def test_interrupt_reaches_foreground(self):
        terminal = self.start("""
import time
try:
    print("waiting")
    time.sleep(30)
except KeyboardInterrupt:
    print("interrupted")
""")
        _, offset = self.drain(terminal, until=b"waiting")
        terminal.interrupt()
        data, _ = self.drain(terminal, offset)
        self.assertIn(b"interrupted", data)

    def test_output_gap_and_final_pages(self):
        class SmallHistory(Terminal):
            _HISTORY = 64
            _CHUNK = 13

        terminal = self.start("print('x' * 128 + 'end')", cls=SmallHistory)
        _, offset = self.drain(terminal)
        first = terminal.read(0)
        self.assertTrue(first["gap"])
        self.assertFalse(first["done"])
        remaining, end = self.drain(terminal)
        self.assertEqual(offset, end)
        self.assertEqual(len(remaining), 64)
        self.assertTrue(remaining.rstrip().endswith(b"end"))

    def test_concurrent_launch_and_isolated_shutdown(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(self.start, [
                "import signal,time;signal.signal(signal.SIGHUP,signal.SIG_IGN);"
                "print('ready');time.sleep(30)",
                "print('ready');print('received',input())",
            ])
        self.drain(first, until=b"ready")
        _, offset = self.drain(second, until=b"ready")
        first.close()
        first.close()
        self.assertTrue(first.read(0)["done"])
        with self.assertRaises(BrokenPipeError):
            first.write("x")
        with self.assertRaises(BrokenPipeError):
            first.resize(80, 24)
        second.write("ok\r")
        data, _ = self.drain(second, offset)
        self.assertIn(b"received ok", data)
