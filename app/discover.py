"""Read project and session metadata. This file can also run over SSH on stdin."""

import glob
import json
import math
import posixpath
import re
import shlex
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from heapq import nlargest
from itertools import islice
from pathlib import Path
from urllib.parse import unquote, urlsplit


def _read(path, limit=2 * 1024 * 1024):
    """Skip special files and oversized metadata records."""
    try:
        if not path.is_file() or path.stat().st_size > limit:
            return b""
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        return data if len(data) <= limit else b""
    except (OSError, ValueError):
        return b""


def _object(data):
    try:
        value = json.loads(data)
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError, RecursionError):
        return {}


def _host_name(name):
    return isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,254}", name)


def _aliases(home):
    """Enumerate literal Host names in order. Never evaluate Match conditions."""
    base = home / ".ssh"
    seen = set()
    names = {}

    def visit(path, depth):
        if depth > 16 or len(seen) >= 256:
            return
        try:
            key = path.resolve()
        except (RuntimeError, OSError, ValueError):
            return
        if key in seen:
            return
        seen.add(key)
        in_match = False
        for line in _read(path).decode("utf-8-sig", "replace").splitlines():
            directive = re.match(r"^\s*(Host|Include|Match)(?:\s*=\s*|\s+)(.*)$", line, re.I)
            if not directive:
                continue
            keyword = directive[1].lower()
            if keyword == "match":
                in_match = True
                continue
            try:
                args = shlex.split(directive[2], comments=True)
            except ValueError:
                continue
            if keyword == "host":
                in_match = False
                for alias in args:
                    if _host_name(alias):
                        names.setdefault(alias.casefold(), alias)
            elif not in_match:
                for arg in args:
                    if not arg or "\x00" in arg or len(seen) >= 256:
                        continue
                    pattern = home / arg[2:] if arg.startswith("~/") else base / arg
                    for match in sorted(islice(glob.iglob(str(pattern)), 256)):
                        visit(Path(match), depth + 1)

    visit(base / "config", 0)
    return list(names.values())


def _rows(path, query, params=()):
    """Read an on-disk snapshot without creating SQLite journal or lock files."""
    try:
        if not path.is_file():
            return
        uri = path.absolute().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as database:
            database.execute("PRAGMA trusted_schema=OFF")
            database.execute("PRAGMA temp_store=MEMORY")
            yield from database.execute(query, params)
    except (sqlite3.Error, OSError, ValueError):
        return


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0


def _recent_paths(root, pattern, limit):
    try:
        return nlargest(limit, root.glob(pattern), key=_mtime)
    except OSError:
        return []


def _code_entries(user):
    storage = user / "globalStorage"
    key = "history.recentlyOpenedPathsList"
    for (data,) in _rows(storage / "state.vscdb", "SELECT value FROM ItemTable WHERE key=?", (key,)):
        yield from _items(_object(data).get("entries"))

    legacy = _object(_read(storage / "storage.json"))
    for field in (key, "openedPathsList", "backupWorkspaces"):
        paths = legacy.get(field)
        if isinstance(paths, str):
            paths = _object(paths)
        if isinstance(paths, dict):
            yield from _items(paths.get("entries"))
            yield from _items(paths.get("folders"))
    for file in _recent_paths(user / "workspaceStorage", "*/workspace.json", 500):
        yield _object(_read(file))


def _items(value):
    return value if isinstance(value, list) else ()


def _path(value):
    if (isinstance(value, str) and value.startswith("/") and len(value) <= 4096
            and not re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value)):
        return value.rstrip("/") or "/"
    return None


def _ssh_authority(value):
    prefix = "ssh-remote+"
    if not isinstance(value, str) or not value.startswith(prefix):
        return None
    host = value[len(prefix):]
    # VS Code also encodes a JSON host descriptor as hexadecimal bytes.
    if host.startswith("7b") and len(host) <= 4096:
        try:
            decoded = _object(bytes.fromhex(host))
            host = decoded.get("hostName", host)
        except ValueError:
            pass
    return host.casefold() if _host_name(host) else None


def _folder(entry):
    if isinstance(entry, str):
        entry = {"folderUri": entry}
    if not isinstance(entry, dict):
        return None, None
    uri = entry.get("folderUri") or entry.get("folder")
    workspace = entry.get("workspace")
    if not uri and workspace:
        uri = workspace.get("configPath") if isinstance(workspace, dict) else workspace
    if not isinstance(uri, str) or len(uri) > 16384:
        return None, None
    try:
        parsed = urlsplit(uri)
        if parsed.scheme == "vscode-remote":
            host = _ssh_authority(unquote(parsed.netloc))
        elif parsed.scheme in ("file", "") and parsed.netloc in ("", "localhost"):
            authority = entry.get("remoteAuthority")
            host = _ssh_authority(authority) if authority else "@local"
        else:
            return None, None
        folder = unquote(parsed.path, errors="strict") if parsed.scheme else uri
        if workspace and folder.endswith(".code-workspace"):
            folder = posixpath.dirname(folder)
        return host, _path(folder)
    except ValueError:
        return None, None


def inventory(home: Path) -> list:
    """Associate recent folders with local or explicitly configured SSH hosts."""
    aliases = ["@local"] + _aliases(home)
    folders = {alias.casefold(): {} for alias in aliases}
    for base in (home / "Library/Application Support", home / ".config"):
        for product in ("Code", "Code - Insiders"):
            for entry in _code_entries(base / product / "User"):
                host, folder = _folder(entry)
                if folder and host in folders:
                    folders[host][folder] = None
    return [{"alias": alias, "folders": list(folders[alias.casefold()])} for alias in aliases]


_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def _seconds(value):
    """Accept ISO timestamps and Unix timestamps in seconds through nanoseconds."""
    if isinstance(value, dict):
        value = value.get("seconds")
    try:
        seconds = float(value)
        if math.isfinite(seconds) and seconds > 0:
            while seconds >= 1e11:
                seconds /= 1000
            return int(seconds)
    except (ValueError, TypeError, OverflowError):
        if isinstance(value, str):
            try:
                iso = re.sub(r"(?<=\d\d:\d\d:\d\d)\.\d+", "", value.replace("Z", "+00:00"))
                dt = datetime.fromisoformat(iso)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return max(0, int(dt.timestamp()))
            except (ValueError, OverflowError, OSError):
                pass
    return 0


def _header(path, lines):
    """Read a bounded JSONL prefix only when a CLI lacks a complete index."""
    try:
        if not path.is_file():
            return
        with path.open("rb") as stream:
            remaining = 256 * 1024
            for _ in range(lines):
                line = stream.readline(remaining)
                if not line:
                    break
                remaining -= len(line)
                yield _object(line)
    except OSError:
        return


def _codex(root, limit):
    for db in _recent_paths(root, "state_*.sqlite", 8):
        columns = {row[1] for row in _rows(db, "PRAGMA table_info(threads)")}
        if not {"id", "cwd"} <= columns:
            continue
        clock = "updated_at" if "updated_at" in columns else "updated_at_ms"
        if clock not in columns:
            continue
        active = "WHERE archived=0" if "archived" in columns else ""
        query = f"SELECT id, cwd, {clock} FROM threads {active} ORDER BY {clock} DESC"
        yield from _rows(db, query)
        return

    for path in _recent_paths(root / "sessions", "*/*/*/rollout-*.jsonl", limit + 32):
        for entry in _header(path, 1):
            meta = entry.get("payload")
            if entry.get("type") == "session_meta" and isinstance(meta, dict):
                yield meta.get("id"), meta.get("cwd"), _mtime(path)


def _claude(root, limit):
    for path in _recent_paths(root / "sessions", "*.json", limit):
        active = _object(_read(path))
        yield active.get("sessionId"), active.get("cwd"), _mtime(path)
    unindexed = []
    for directory in _recent_paths(root / "projects", "*", max(100, limit)):
        index = directory / "sessions-index.json"
        project = _object(_read(index, 8 * 1024 * 1024))
        indexed = set()
        for item in _items(project.get("entries")):
            if not isinstance(item, dict):
                continue
            sid = item.get("sessionId")
            cwd = item.get("projectPath") or project.get("originalPath")
            if isinstance(sid, str) and _path(cwd):
                indexed.add(sid)
                yield sid, cwd, item.get("modified") or item.get("fileMtime") or item.get("created")
        for path in _recent_paths(directory, "*.jsonl", limit + 32):
            if path.stem not in indexed and _UUID.fullmatch(path.stem):
                unindexed.append(path)
    # Bound the number of headers opened across all projects, not per project.
    for path in nlargest(limit + 32, unindexed, key=_mtime):
        for entry in _header(path, 8):
            if entry.get("sessionId") == path.stem and _path(entry.get("cwd")):
                yield path.stem, entry["cwd"], _mtime(path)
                break


def _agy(root):
    query = """SELECT conversation_id, workspace_uris, last_modified_time
               FROM conversation_summaries ORDER BY last_modified_time DESC"""
    for sid, encoded, updated in _rows(root / "conversation_summaries.db", query):
        try:
            locations = json.loads(encoded)
        except (ValueError, TypeError, RecursionError):
            continue
        for uri in _items(locations):
            host, folder = _folder(uri)
            if host == "@local" and folder:
                yield sid, folder, updated
                break


def sessions(home: Path, limit=180) -> list:
    """Expose only the fields needed to resume conversations on this machine."""
    if limit <= 0:
        return []
    result = {}
    sources = (
        ("Codex", _codex(home / ".codex", limit)),
        ("Claude", _claude(home / ".claude", limit)),
        ("AGY", _agy(home / ".gemini/antigravity-cli")),
    )
    for agent, records in sources:
        before = len(result)
        for sid, path, updated in records:
            cwd = _path(path)
            if not (cwd and isinstance(sid, str) and _UUID.fullmatch(sid)):
                continue
            key = agent, sid.lower()
            timestamp = _seconds(updated)
            if key not in result or timestamp > result[key]["updated"]:
                result[key] = dict(agent=agent, id=key[1], cwd=cwd, updated=timestamp)
            # SQLite cursors are ordered, while Claude indexes span projects.
            if agent != "Claude" and len(result) - before >= limit:
                break
    return sorted(result.values(), key=lambda item: item["updated"], reverse=True)[:limit]


if __name__ == "__main__":
    print(json.dumps(sessions(Path.home()), separators=(",", ":")))
