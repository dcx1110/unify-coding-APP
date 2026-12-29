"""Exercise the desktop RPC contract without a network or an existing user profile."""

import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import native, standalone


SID = "10000000-0000-4000-8000-000000000001"
REMOTE = "demo-cluster"


class StandaloneTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name).resolve()
        env = patch.dict(os.environ, {"HOME": str(self.home), "USER": "sample",
                                      "SHELL": "/bin/sh", "PATH": str(self.home / ".local/bin") + ":/bin:/usr/bin"},
                         clear=True)
        env.start()
        self.addCleanup(env.stop)
        probe = patch.object(native, "_PROBE", native._PROBE.replace(":/opt/homebrew/bin:/usr/local/bin", ""))
        probe.start()
        self.addCleanup(probe.stop)
        self.config = self.home / ".ssh/config"
        self.config.parent.mkdir()
        self.config.write_text("Host " + REMOTE + "\nHost *\n")
        self.link = standalone.Connector("http://127.0.0.1:12345")
        self.addCleanup(self.link.close)
        self.prefs = self.home / "Library/Application Support/Unify Coding/preferences.json"

    def rpc(self, op, **args):
        return self.link.perform(dict(op=op, **args))

    def test_inventory_and_preference_round_trip(self):
        self.prefs.parent.mkdir(parents=True)
        legacy = dict(default="existing", hidden=["legacy"], other={"nested": 42})
        self.prefs.write_text(json.dumps(legacy))
        with patch.object(standalone.Native, "run", side_effect=AssertionError):
            inv = self.rpc("inventory")
        self.assertFalse(inv["compat"])
        self.assertEqual(inv["default"], "local")
        self.assertEqual(inv["account"], "sample")
        local, remote = inv["hosts"]
        self.assertEqual((local["id"], local["alias"], local["connected"]), ("local", "@local", True))
        self.assertEqual((remote["alias"], remote["connected"], remote["monitor"]), (REMOTE, False, True))
        self.rpc("preferences", theme="dark", default=remote["id"], alias=REMOTE, monitor=False)
        self.assertEqual(json.loads(self.prefs.read_text()), dict(
            legacy, theme="dark", native_default=remote["id"], native_hidden=[remote["id"]]))
        self.assertEqual(self.prefs.stat().st_mode & 0o777, 0o600)
        updated = self.rpc("inventory")
        self.assertEqual((updated["default"], updated["theme"]), (remote["id"], "dark"))
        self.assertFalse(updated["hosts"][1]["monitor"])
        with patch.object(standalone.Native, "inspect", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "监测"):
                self.rpc("gpu", alias=REMOTE)
        self.rpc("preferences", alias=REMOTE, monitor=True)
        self.assertTrue(self.rpc("inventory")["hosts"][1]["monitor"])
        self.config.write_text("Host replacement\n")
        self.assertEqual(self.rpc("inventory")["default"], "local")
        with self.assertRaises(ValueError):
            self.rpc("login", alias=REMOTE)

    def test_preserves_malformed_preferences(self):
        self.prefs.parent.mkdir(parents=True)
        self.prefs.write_text("[")
        with self.assertRaises(ValueError):
            self.rpc("preferences", theme="auto")
        self.assertEqual(self.prefs.read_text(), "[")

    def test_local_session_metadata_and_real_pty(self):
        cli = self.home / ".local/bin/codex"
        cli.parent.mkdir(parents=True)
        cli.write_text('#!/bin/sh\nprintf "%s %s" "$1" "$2"\n')
        cli.chmod(0o700)
        record = self.home / ".codex/sessions/2026/01/01/rollout-test.jsonl"
        record.parent.mkdir(parents=True)
        record.write_text(json.dumps(dict(type="session_meta", payload=dict(cwd=str(self.home), id=SID))))
        info = self.rpc("inspect", alias="@local")
        self.assertEqual(info["sessions"][0]["id"], SID)
        self.assertEqual(info["paths"]["Codex"], str(cli))
        meta = self.rpc("launch", alias="@local", agent="Codex", cwd="~/", id=SID,
                        paths={"Codex": "/fake/path"})
        offset = 0
        output = b""
        for _ in range(10):
            reply = self.rpc("read", key=meta["key"], offset=offset)
            offset = reply["next"]
            output += base64.b64decode(reply["data"])
            if reply["done"]:
                break
        self.assertTrue(reply["done"])
        self.assertEqual(output.decode(), "resume " + SID)
        self.rpc("close", key=meta["key"])
        with self.assertRaises(ValueError):
            self.rpc("read", key=meta["key"], offset=offset)

    @patch.object(standalone.Native, "run")
    @patch.object(standalone.Native, "inspect")
    def test_remote_probes_use_only_bundled_sources(self, inspect, run):
        inspect.return_value = dict(os="Linux", python="/bin/python3", paths={"Codex": "/bin/codex"})
        sessions = [dict(agent="Codex", id=SID, cwd="/demo", updated=100)]
        cards = dict(user="demo", cards=[], notice="", ownerNotice="", at=100)
        run.side_effect = ["banner\n" + json.dumps(sessions) + "\n", json.dumps(cards)]
        self.assertEqual(self.rpc("inspect", alias=REMOTE)["sessions"], sessions)
        self.assertEqual(self.rpc("gpu", alias=REMOTE, source="untrusted"), cards)
        self.assertEqual(self.rpc("recent", alias=REMOTE), dict(managed=[], groups={}))
        inspect.assert_called_once_with(REMOTE)
        for call, module in zip(run.call_args_list, [standalone.discover, standalone.gpu]):
            self.assertEqual(call.args, (REMOTE, ["/bin/python3", "-I", "-B", "-"],
                                         Path(module.__file__).read_bytes()))

    @patch.object(standalone.Native, "run")
    @patch.object(standalone.Native, "inspect")
    def test_remote_session_allowlist(self, inspect, run):
        inspect.return_value = dict(os="Linux", python="/bin/python3", paths={})
        valid = dict(agent="AGY", id=SID, cwd="/demo", updated=123)
        records = [dict(valid, name="ignored", managed=True), None]
        for invalid in (dict(agent="Shell"), dict(id=SID + "x"), dict(id=[]), dict(cwd={}),
                        dict(cwd="relative"), dict(cwd="/bad\npath"), dict(cwd="/" + "x" * 4096),
                        dict(updated=True), dict(updated="123")):
            records.append(dict(valid, **invalid))
        run.return_value = json.dumps(records)
        self.assertEqual(self.rpc("inspect", alias=REMOTE)["sessions"], [valid])
        run.return_value = "{}"
        with self.assertRaises(ValueError):
            self.rpc("inspect", alias=REMOTE)

    @patch.object(standalone.Native, "run")
    @patch.object(standalone.Native, "inspect")
    def test_bad_card_or_owner_rejects_the_snapshot(self, inspect, run):
        inspect.return_value = dict(os="Linux", python="/bin/python3", paths={})
        owner = dict(user="fixture", count=1, used=400)
        card = dict(index=0, name="Sample", ownersKnown=True, owners=[owner],
                    total=1000, free=600, used=400, util=None)
        snapshot = dict(user="test", at=1, notice="", ownerNotice="", cards=[card])
        extra = dict(card, owners=[dict(owner, pid=99)], uuid="ignored")
        run.return_value = json.dumps(dict(snapshot, cards=[extra], ignored=True))
        self.assertEqual(self.rpc("gpu", alias=REMOTE), snapshot)
        invalid = [dict(index=bad) for bad in ('0" onclick="', 0.0, True, 1024, None, -1)]
        invalid.extend([dict(name={}), dict(ownersKnown=1), dict(owners=None),
                        dict(util=101), dict(total="1024"), dict(used=-1)])
        invalid.extend(dict(owners=[dict(owner, **bad)]) for bad in
                       [dict(user=[]), dict(user=""), dict(count=False), dict(used="400")])
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                run.return_value = json.dumps(dict(snapshot, cards=[dict(card, **change)]))
                self.rpc("gpu", alias=REMOTE)
        for change in (dict(cards=[card, card]), dict(at="1"), dict(user={}), dict(ownerNotice=[])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                run.return_value = json.dumps(dict(snapshot, **change))
                self.rpc("gpu", alias=REMOTE)

    @patch.object(standalone, "Terminal")
    @patch.object(standalone.Native, "login", return_value={"ready": False})
    def test_login_and_terminal_lifecycle(self, login, terminal):
        self.assertEqual(self.rpc("login", alias=REMOTE), {"ready": False})
        login.assert_called_once_with(REMOTE)
        meta = self.rpc("shell", alias=REMOTE, cwd="/demo", gpu=0)
        self.assertEqual(meta["agent"], "Shell")
        self.assertIn("BatchMode=yes", terminal.call_args.args[0])
        key = meta["key"]
        self.config.write_text("Host replacement\n")
        self.rpc("inventory")
        self.rpc("size", key=key, rows=40, cols=100)
        self.rpc("input", key=key, text="demo\n")
        self.rpc("interrupt", key=key)
        term = terminal.return_value
        term.resize.assert_called_once_with(100, 40)
        term.write.assert_called_once_with("demo\n")
        term.interrupt.assert_called_once_with()
        self.link.close()
        self.link.close()
        term.close.assert_called_once_with()
        with self.assertRaises(ValueError):
            self.rpc("inventory")

    @patch.object(standalone.Native, "inspect", side_effect=AssertionError)
    @patch.object(standalone, "Terminal", side_effect=AssertionError)
    def test_invalid_requests_do_not_start_commands(self, terminal, inspect):
        for req in (
            dict(op="workspace", alias=REMOTE),
            dict(op="shell", alias="not-in-config", cwd="/demo"),
            dict(op="shell", alias=REMOTE, cwd="relative"),
            dict(op="shell", alias="@local", cwd="~/", gpu=0),
            dict(op="launch", alias=REMOTE, cwd="/demo", agent="Codex", id=SID, gpu=1),
            dict(op="launch", alias=REMOTE, cwd="/demo", agent="Claude", id=SID + ";echo"),
            dict(op="launch", alias=REMOTE, cwd="/demo", agent="fake"),
            dict(op="preferences", default="missing"),
            dict(op="preferences", alias=REMOTE, monitor="yes"),
        ):
            with self.subTest(req=req), self.assertRaises(ValueError):
                self.link.perform(req)


if __name__ == "__main__":
    unittest.main()
