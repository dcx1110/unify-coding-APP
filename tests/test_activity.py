"""Activity counts use synthetic transcripts only. No network, command or real profile access."""

from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import activity, native, standalone


SID = "10000000-0000-4000-8000-000000000002"
REMOTE = "compute-demo"
PRIVATE = "example-prompt-must-not-leave-reader"


def varint(value):
    result = bytearray()
    while value > 127:
        result.append(128 | (value & 127))
        value >>= 7
    result.append(value)
    return bytes(result)


class ActivityTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.day = date.today().isoformat()
        self.period = activity.window()
        self.when = self.period[1][-2] + 123
        self.iso = datetime.fromtimestamp(self.when, timezone.utc).isoformat()
        self.codex = self.home / ".codex/sessions/2026/01/01/rollout-example.jsonl"
        self.claude = self.home / ".claude/projects/demo" / (SID + ".jsonl")

    def put(self, path, events):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(event) + "\n" for event in events))

    def row(self, agent, count=1):
        return dict(date=self.day, cwd="/demo", agent=agent, count=count)

    def codex_events(self):
        return [
            dict(type="session_meta", payload=dict(cwd="/demo", id=SID)),
            dict(type="response_item", payload=dict(role="user", content=PRIVATE), timestamp=self.iso),
            dict(type="event_msg", payload=dict(type="user_message", message=PRIVATE),
                 timestamp=self.iso),
            dict(type="event_msg", payload=dict(type="agent_message", message=PRIVATE),
                 timestamp=self.iso),
        ]

    def test_cli_counts_do_not_double_count_or_include_tools(self):
        events = self.codex_events()
        self.put(self.codex, events)
        self.put(self.codex.with_name("rollout-copy.jsonl"), events)
        user = dict(uuid="test", type="user", message=dict(role="user", content=PRIVATE),
                    timestamp=self.iso, cwd="/demo", sessionId=SID)
        self.put(self.claude, [
            user, user, dict(user, uuid="summary", isCompactSummary=True),
            dict(user, uuid="subagent", isSidechain=True), dict(user, uuid="meta", isMeta=True),
            dict(user, uuid="tool", message=dict(role="user", content=[dict(type="tool_result")])),
            dict(user, uuid="text", message=dict(role="user", content=[dict(type="text", text=PRIVATE)])),
        ])
        result = activity.scan(self.home)
        self.assertFalse(result["partial"])
        self.assertCountEqual(result["rows"], [self.row("Codex"), self.row("Claude", 2)])
        self.assertNotIn(PRIVATE, json.dumps(result))

    def test_partial_on_truncation_bad_dates_and_unsupported_files(self):
        self.put(self.codex, self.codex_events())
        with self.codex.open("a") as f:
            f.write(" " * (13 * 1024 * 1024) + "\n")
            f.write(json.dumps(self.codex_events()[2]) + "\n")
            f.write(json.dumps(dict(self.codex_events()[2], timestamp="invalid")) + "\n")
        self.assertEqual(activity.scan(self.home), dict(rows=[self.row("Codex")], partial=True))
        self.put(self.codex, ["bad header"])
        self.assertEqual(activity.scan(self.home), dict(rows=[], partial=True))

    def test_cached_gui_event_scope_and_cutoffs(self):
        spec = dict(agent="AGY", cwd="/demo", id=SID)
        specs = dict(one=spec, duplicate=spec, sub=dict(spec, id="child", parent=SID),
                     stale=dict(spec, id="old"))
        def events(sid):
            return dict(id=sid, messages=[
                dict(kind="user", text=PRIVATE, at=self.iso),
                dict(kind="progress", text=PRIVATE, at=self.iso),
                dict(kind="answer", text=PRIVATE, at=self.iso),
                dict(kind="user", text=PRIVATE, at=self.period[1][0] - 1),
                dict(kind="user", text=PRIVATE, at=self.period[1][-1]),
            ])
        self.put(self.home / "sessions.json", [specs])
        self.put(self.home / "state.json", [dict(one=events(SID), duplicate=events(SID),
                                                 sub=events("child"), stale=events("new"))])
        self.assertEqual(activity.cached(self.home), dict(partial=True, rows=[self.row("AGY")]))

    def test_agy_completed_user_step_metadata_only(self):
        root = self.home / ".gemini/antigravity-cli"
        (root / "conversations").mkdir(parents=True)
        db = sqlite3.connect(root / "conversation_summaries.db")
        db.execute("CREATE TABLE conversation_summaries(conversation_id,workspace_uris,last_modified_time)")
        db.execute("INSERT INTO conversation_summaries VALUES(?,?,?)", (SID, '["file:///demo"]', self.when))
        db.commit()
        db.close()
        db = sqlite3.connect(root / "conversations" / (SID + ".db"))
        db.execute("CREATE TABLE steps(idx,step_type,status,metadata)")
        stamp = b"\x08" + varint(self.when)
        meta = b"\x3a" + varint(len(stamp)) + stamp
        db.executemany("INSERT INTO steps VALUES(?,?,?,?)", [(0, 14, 3, meta), (1, 14, 2, meta),
                                                              (2, 15, 3, meta)])
        db.commit()
        db.close()
        self.assertEqual(activity.scan(self.home), dict(rows=[self.row("AGY")], partial=False))

    def test_stdin_probe_uses_mac_calendar(self):
        self.put(self.codex, self.codex_events())
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-", json.dumps(self.period)],
            env=dict(os.environ, HOME=str(self.home), TZ="UTC+11"), timeout=10,
            input=Path(activity.__file__).read_bytes(), capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout), dict(rows=[self.row("Codex")], partial=False))
        self.assertNotIn(PRIVATE.encode(), result.stdout + result.stderr)

    def test_remote_records_are_allowlisted(self):
        def check(rows):
            return activity.validated(dict(rows=rows, partial=False), self.period)
        row = self.row("Codex")
        self.assertEqual(check([dict(row, text=PRIVATE)]), dict(rows=[row], partial=False))
        for extra in (dict(date=(date.today()+timedelta(days=1)).isoformat()), dict(agent="unknown"),
                      dict(cwd="a"), dict(cwd="/bad\n"), dict(count=True), dict(count=-1)):
            with self.assertRaises(ValueError):
                check([dict(row, **extra)])
        with self.assertRaises(ValueError):
            check([row, row])

    def connector(self):
        self.put(self.home / ".ssh/config", [])
        (self.home / ".ssh/config").write_text("Host " + REMOTE + "\n")
        with patch.object(Path, "home", return_value=self.home):
            link = standalone.Connector("http://127.0.0.1:12345")
        self.addCleanup(link.close)
        return link.perform

    def test_preferences_round_trip_and_preserve_defaults(self):
        rpc = self.connector()
        self.assertEqual(rpc(dict(op="inventory"))["accent"], "ocean")
        rpc(dict(op="preferences", accent="iris", layout="compact", theme="dark"))
        rpc(dict(op="preferences", accent="ice"))
        inv = rpc(dict(op="inventory"))
        self.assertEqual((inv["accent"], inv["theme"], inv["layout"]), ("ice", "dark", "compact"))
        with self.assertRaises(ValueError):
            rpc(dict(op="preferences", accent="invalid", layout="focus"))
        self.assertEqual(rpc(dict(op="inventory"))["layout"], "compact")

    @patch.object(native.Native, "run")
    @patch.object(native.Native, "connected")
    @patch.object(native.Native, "inspect")
    def test_remote_requires_inspection_and_existing_connection(self, inspect, connected, run):
        rpc = self.connector()
        request = dict(op="activity", alias=REMOTE)
        empty = dict(rows=[], partial=True)
        self.assertEqual(rpc(request), empty)
        inspect.assert_not_called()
        run.assert_not_called()
        inspect.return_value = dict(python="/bin/python3", os="Linux", paths={})
        run.return_value = "[]"
        rpc(dict(op="inspect", alias=REMOTE))
        run.reset_mock()
        connected.return_value = False
        self.assertEqual(rpc(request), empty)
        run.assert_not_called()
        connected.return_value = True
        rpc(dict(op="inventory"))  # Refresh preserves previously inspected readers.
        inspect.assert_called_once()
        run.assert_not_called()
        run.return_value = json.dumps(dict(rows=[self.row("Claude")], partial=False))
        self.assertEqual(rpc(request)["rows"], [self.row("Claude")])
        self.assertTrue(run.call_args.kwargs["existing_only"])
        self.assertEqual(run.call_args.args[2], Path(activity.__file__).read_bytes())

    @patch.object(native, "_execute", return_value="ok")
    def test_expired_master_cannot_fall_back_to_a_new_connection(self, execute):
        client = native.Native([REMOTE])
        self.addCleanup(client.close)
        client.run(REMOTE, ["/bin/python3", "-"], b"pass", existing_only=True)
        self.assertIn("ProxyCommand=/usr/bin/false", execute.call_args.args[0])

    def test_device_exclusion_survives_refresh_without_changing_ssh_or_monitoring(self):
        rpc = self.connector()
        remote = rpc(dict(op="inventory"))["hosts"][1]
        ssh = self.home / ".ssh/config"
        original = ssh.read_bytes()
        rpc(dict(op="preferences", default=remote["id"], alias=REMOTE, monitor=False))
        rpc(dict(op="preferences", alias=REMOTE, excluded=True))
        for _ in range(2):
            inv = rpc(dict(op="inventory"))
            self.assertEqual(inv["removed"], [REMOTE])
            self.assertEqual([h["id"] for h in inv["hosts"]], ["local"])
            self.assertEqual(inv["default"], "local")
        self.assertEqual(ssh.read_bytes(), original)
        for alias, flag in (("@local", True), ("unknown", True), (REMOTE, 1)):
            with self.assertRaises(ValueError):
                rpc(dict(op="preferences", alias=alias, excluded=flag))
        ssh.write_text("Host other\n")
        self.assertEqual(rpc(dict(op="inventory"))["removed"], [])
        ssh.write_bytes(original)
        self.assertEqual(rpc(dict(op="inventory"))["removed"], [REMOTE])
        rpc(dict(op="preferences", alias=REMOTE, excluded=False))
        inv = rpc(dict(op="inventory"))
        self.assertEqual(inv["removed"], [])
        self.assertEqual(inv["default"], remote["id"])
        self.assertFalse(inv["hosts"][1]["monitor"])
