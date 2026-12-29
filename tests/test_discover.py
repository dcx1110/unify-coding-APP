import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.discover import inventory, sessions


FIRST = "aaaaaaaa-0000-4000-8000-000000000001"
SECOND = "bbbbbbbb-0000-4000-8000-000000000002"
THIRD = "cccccccc-0000-4000-8000-000000000003"
CODE = "Library/Application Support/Code/User"
AGY = ".gemini/antigravity-cli/conversation_summaries.db"


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.home = Path(sandbox.name)

    def create(self, name, contents):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not isinstance(contents, str):
            contents = json.dumps(contents)
        path.write_text(contents, encoding="utf-8")
        return path

    def database(self, name, schema, records):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        placeholders = ",".join("?" for _ in records[0])
        with closing(sqlite3.connect(str(path))) as db:
            db.execute("CREATE TABLE " + schema)
            db.executemany(f"INSERT INTO {schema.split('(')[0]} VALUES ({placeholders})", records)
            db.commit()
        return path

    def test_missing_and_corrupt_files_leave_no_new_files(self):
        self.assertEqual(inventory(self.home), [{"alias": "@local", "folders": []}])
        self.assertEqual(sessions(self.home), [])
        self.assertEqual(list(self.home.iterdir()), [])
        self.create(".codex/state_5.sqlite", "invalid")
        self.create(".claude/projects/old/sessions-index.json", "{")
        self.create(AGY, "invalid")
        before = list(self.home.rglob("*"))
        self.assertEqual(sessions(self.home), [])
        self.assertEqual(list(self.home.rglob("*")), before)

    def test_literal_names_and_includes_without_executing_ssh(self):
        marker = self.home / "executed"
        config = self.create(".ssh/config", f'''
            Host=* !internal dev-? -x "[abc]" alpha ALPHA # comment
            Include "team files/*.conf" ~/more.conf
            Match exec "touch {marker}"
                Include conditional.conf
            HoST beta gamma
                ProxyCommand touch {marker}
            Host "unfinished
        ''')
        self.create(".ssh/team files/b.conf", "Host b")
        self.create(".ssh/team files/a.conf", "Include config\nHost a")
        self.create(".ssh/conditional.conf", "Host hidden")
        self.create("more.conf", "Host=delta")
        before = config.read_bytes()
        self.assertEqual([host["alias"] for host in inventory(self.home)],
                         ["@local", "alpha", "a", "b", "delta", "beta", "gamma"])
        self.assertFalse(marker.exists())
        self.assertEqual(config.read_bytes(), before)

    def test_vscode_folders_stay_on_their_own_hosts(self):
        self.create(".ssh/config", "Host Build node")
        descriptor = json.dumps({"hostName": "node"}).encode().hex()
        entries = [
            {"folderUri": "file:///work/hello%20world/"},
            {"folderUri": "vscode-remote://ssh-remote%2Bbuild/work/%E7%A4%BA%E4%BE%8B"},
            {"folderUri": f"vscode-remote://ssh-remote+{descriptor}/work/project"},
            {"folderUri": "vscode-remote://ssh-remote+unknown/etc"},
            {"folderUri": "vscode-remote://dev-container+other/work/no"},
            {"folderUri": "file:///ignore%00this"},
            {"fileUri": "file:///work/file.txt"},
            {"workspace": {"configPath": "file:///src/demo.code-workspace"}},
        ]
        self.database(CODE + "/globalStorage/state.vscdb", "ItemTable(key, value)", [
            ("history.recentlyOpenedPathsList", json.dumps({"entries": entries})),
            ("other.key", "ignored"),
        ])
        self.create(CODE + "/globalStorage/storage.json", {
            "backupWorkspaces": {"folders": [{"folderUri": "file:///work/hello%20world"}]},
        })
        self.create(CODE + "/workspaceStorage/abc/workspace.json", {
            "folder": "vscode-remote://ssh-remote+Build/src/foo%23bar",
        })
        self.assertEqual(inventory(self.home), [
            {"alias": "@local", "folders": ["/work/hello world", "/src"]},
            {"alias": "Build", "folders": ["/work/示例", "/src/foo#bar"]},
            {"alias": "node", "folders": ["/work/project"]},
        ])

    def test_combined_indexes_are_sorted_deduplicated_and_metadata_only(self):
        self.database(".codex/state_5.sqlite", "threads(id, cwd, updated_at, archived, title)", [
            (FIRST.upper(), "/work/a", 1704067203, 0, "private"),
            (SECOND, "/work/archived", 1704067204, 1, "private"),
            ("invalid", "/work/b", 1704067202, 0, "private"),
            (THIRD, "relative", 1704067202, 0, "private"),
        ])
        self.create(".claude/projects/work-b/sessions-index.json", {
            "originalPath": "/work/b",
            "entries": [
                {"sessionId": SECOND, "firstPrompt": "private",
                 "modified": "2024-01-01T00:00:02.175328496Z"},
                {"sessionId": SECOND, "projectPath": "/old", "fileMtime": 1704067200000},
            ],
        })
        self.database(AGY, "conversation_summaries(conversation_id, workspace_uris, "
                           "last_modified_time, summary)", [
            (THIRD, '["file:///work/c%20c"]', 1704067201000000, "private"),
            (FIRST, "not json", 1704067200000000, "private"),
        ])
        expected = [
            dict(agent="Codex", id=FIRST, cwd="/work/a", updated=1704067203),
            dict(agent="Claude", id=SECOND, cwd="/work/b", updated=1704067202),
            dict(agent="AGY", id=THIRD, cwd="/work/c c", updated=1704067201),
        ]
        self.assertEqual(sessions(self.home), expected)
        self.assertEqual(sessions(self.home, limit=2), expected[:2])
        self.assertEqual(sessions(self.home, limit=0), [])

    def test_invalid_entries_do_not_consume_the_result_limit(self):
        self.database(".codex/state_6.sqlite", "threads(id, cwd, updated_at_ms)", [
            (FIRST, "/invalid\npath", 1704067203000),
            ("invalid", "/work", 1704067202000),
            (SECOND, "/work", 1704067201000),
        ])
        self.database(AGY, "conversation_summaries(conversation_id, workspace_uris, "
                           "last_modified_time)", [
            (FIRST, '["file://other/path"]', 1704067205),
            (SECOND, '["file:///path"]', 1704067204),
        ])
        self.assertEqual(sessions(self.home, 1), [
            dict(agent="AGY", id=SECOND, cwd="/path", updated=1704067204),
        ])
        self.assertEqual(sessions(self.home, 2)[1],
                         dict(agent="Codex", id=SECOND, cwd="/work", updated=1704067201))

    def test_isolated_stdin_scan_uses_the_supplied_remote_home(self):
        codex = self.create(".codex/sessions/2024/01/01/rollout-example.jsonl", json.dumps({
            "type": "session_meta", "payload": {"id": FIRST, "cwd": "/demo/one"},
        }) + '\n{"type":"message","text":"private"}\n')
        claude = self.create(".claude/projects/demo/" + SECOND + ".jsonl",
                             '{"type":"snapshot"}\n' + json.dumps({
                                 "sessionId": SECOND, "cwd": "/demo/two", "message": "private",
                             }))
        os.utime(codex, (1704067201, 1704067201))
        os.utime(claude, (1704067200, 1704067200))
        source = Path(__file__).resolve().parents[1] / "app/discover.py"
        result = subprocess.run([sys.executable, "-I", "-B", "-"], check=True,
                                input=source.read_bytes(), env={"HOME": str(self.home)},
                                cwd=self.home, capture_output=True, timeout=10)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(json.loads(result.stdout), [
            dict(agent="Codex", id=FIRST, cwd="/demo/one", updated=1704067201),
            dict(agent="Claude", id=SECOND, cwd="/demo/two", updated=1704067200),
        ])


if __name__ == "__main__":
    unittest.main()
