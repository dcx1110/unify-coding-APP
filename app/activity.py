"""Bounded read-only message counts. The standalone probe can run on SSH stdin.

Use the Mac's local day boundaries on both ends, even across DST changes.
Only grouped counts, agent names, working directories and dates leave the reader.
"""

from bisect import bisect_right
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import unquote, urlsplit


_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
_AGENTS = ("Codex", "Claude", "AGY")
_UI = {"accent": ("ocean", "ice", "iris"), "layout": ("standard", "compact", "focus")}
_MAX_ROWS = 8192
_MIB = 1024 * 1024


def appearance(prefs):
    return {k: prefs[k] if prefs.get(k) in choices else choices[0] for k, choices in _UI.items()}


def set_appearance(prefs, request):
    for k, choices in _UI.items():
        if k in request:
            if request[k] not in choices:
                raise ValueError("无效的配色或工作台布局。")
            prefs[k] = request[k]


def excluded_devices(prefs, local):
    aliases = prefs.get("excludedDevices")
    if not isinstance(aliases, list):
        return set()
    return {a for a in aliases if isinstance(a, str) and a != local}


def set_excluded(prefs, request, hosts, local):
    if "excluded" not in request:
        return
    alias = request.get("alias")
    if (not isinstance(alias, str) or alias == local or alias not in hosts
            or type(request["excluded"]) is not bool):
        raise ValueError("请选择有效的 SSH 设备。")
    excluded = excluded_devices(prefs, local)
    (excluded.add if request["excluded"] else excluded.discard)(alias)
    prefs["excludedDevices"] = sorted(excluded)


def window():
    start = date.today() - timedelta(days=364)
    return start.isoformat(), [
        int(datetime.combine(start + timedelta(days=i), datetime.min.time()).timestamp())
        for i in range(366)
    ]


def _cwd(path):
    return (isinstance(path, str) and path.startswith(("/", "~/")) and len(path) <= 4096
            and not re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", path))


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError()
    stamp = re.sub(r"(?<=\d\d:\d\d:\d\d)\.\d+", "", value.replace("Z", "+00:00"))
    dt = datetime.fromisoformat(stamp)
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()


class _Counts:
    def __init__(self, period):
        start, self.boundaries = period
        first = date.fromisoformat(start)
        self.days = [(first + timedelta(days=i)).isoformat() for i in range(365)]
        self.rows = Counter()
        self.partial = False
        self.stop = time.monotonic() + 5
        self.remaining = 128 * _MIB

    def add(self, agent, cwd, stamp):
        try:
            when = stamp if type(stamp) is int else _timestamp(stamp)
        except (OSError, ValueError, OverflowError):
            self.partial = True
            return
        day = bisect_right(self.boundaries, when) - 1
        if 0 <= day < 365:
            if not _cwd(cwd) or len(self.rows) >= _MAX_ROWS:
                self.partial = True
                return
            self.rows[self.days[day], agent, cwd] += 1

    def result(self):
        return dict(partial=self.partial, rows=[
            dict(date=day, agent=agent, cwd=cwd, count=count)
            for (day, agent, cwd), count in sorted(self.rows.items(), reverse=True)
        ])


def validated(data, period):
    """Allowlist the wire format, including responses from untrusted hosts."""
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) > _MAX_ROWS or type(data.get("partial")) is not bool:
        raise ValueError("工作活跃度数据无效。")
    result = _Counts(period)
    result.partial = data["partial"]
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("工作活跃度记录无效。")
        day, agent, cwd, count = (row.get(k) for k in ("date", "agent", "cwd", "count"))
        if (agent not in _AGENTS or day not in result.days or not _cwd(cwd)
                or type(count) is not int or not 0 < count <= 10**7
                or (day, agent, cwd) in result.rows):
            raise ValueError("工作活跃度记录无效。")
        result.rows[day, agent, cwd] = count
    return result.result()


def cached(directory):
    """Count synchronized user events only. The GUI cache retains a recent subset."""
    result = _Counts(window())
    result.partial = True

    def mapping(filename):
        path = directory / filename
        if path.is_file() and not path.is_symlink():
            with path.open("rb") as stream:
                raw = stream.read(48 * _MIB + 1)
            if len(raw) <= 48 * _MIB:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    return obj
        return {}

    try:
        specs = {**mapping("sessions.json"), **mapping("extra.json")}
        state = mapping("state.json")
    except (OSError, ValueError, RecursionError):
        return result.result()
    seen = set()
    for key, spec in specs.items():
        item = state.get(key)
        if not isinstance(spec, dict) or not isinstance(item, dict) or spec.get("parent"):
            continue
        agent, sid, entries = spec.get("agent"), spec.get("id"), item.get("messages")
        if (agent not in _AGENTS or not isinstance(sid, str) or not sid or item.get("id", sid) != sid
                or (agent, sid) in seen or not isinstance(entries, list)):
            continue
        seen.add((agent, sid))
        for event in entries:
            if isinstance(event, dict) and event.get("kind") == "user":
                result.add(agent, spec.get("cwd"), event.get("at"))
    return result.result()


def _claude_user(row):
    # Tool results also arrive with role=user, as do generated context summaries.
    if row.get("type") != "user" or any(row.get(tag) for tag in (
            "isMeta", "isSidechain", "isCompactSummary", "isVisibleInTranscriptOnly",
            "sourceToolAssistantUUID", "parentToolUseID")):
        return False
    message = row.get("message")
    if not isinstance(message, dict) or message.get("role") != "user":
        return False
    parts = message.get("content")
    if isinstance(parts, str):
        return bool(parts.strip())
    kinds = [v.get("type") for v in parts if isinstance(v, dict)] if isinstance(parts, list) else []
    return "tool_result" not in kinds and any(k in ("text", "image", "document") for k in kinds)


def _transcript(result, path, agent, seen):
    size = path.stat().st_size
    allowance = min(12 * _MIB, result.remaining)
    result.remaining -= min(size, allowance)
    with path.open("rb") as stream:
        # Read the header plus the newest records when a file contains large tool outputs.
        cwd = None
        if agent == "Codex":
            header = json.loads(stream.readline(min(allowance, _MIB)))
            meta = header.get("payload") if isinstance(header, dict) else None
            if not isinstance(meta, dict) or header.get("type") != "session_meta":
                raise ValueError()
            sid, cwd, source = meta.get("id"), meta.get("cwd"), meta.get("source")
            if not isinstance(sid, str) or not _UUID.fullmatch(sid):
                raise ValueError()
            if isinstance(source, dict) and "subagent" in source:
                return
            if meta.get("forked_from_id"):
                # A fork can repeat the entire history of its parent.
                result.partial = True
                return
        else:
            sid = path.stem
        key = agent, sid.lower()
        if key in seen:
            return
        seen.add(key)
        if size > allowance:
            result.partial = True
            stream.seek(max(stream.tell(), size - allowance + stream.tell()))
            stream.readline(allowance)
        limit = min(size, stream.tell() + allowance)
        marker = b'"user_message"' if agent == "Codex" else b'"user"'
        ids = set()
        while stream.tell() < limit:
            if time.monotonic() > result.stop:
                result.partial = True
                break
            raw = stream.readline(limit - stream.tell())
            if not raw:
                break
            if marker not in raw:
                continue
            try:
                event = json.loads(raw)
            except (ValueError, RecursionError):
                result.partial = True
                continue
            if not isinstance(event, dict):
                continue
            if agent == "Codex":
                # Only canonical prompt events. response_item also includes injected context.
                payload = event.get("payload")
                if (event.get("type") != "event_msg" or not isinstance(payload, dict)
                        or payload.get("type") != "user_message"):
                    continue
            else:
                if not _claude_user(event) or event.get("sessionId", sid) != sid:
                    continue
                uid = event.get("uuid")
                if isinstance(uid, str):
                    if uid in ids:
                        continue
                    ids.add(uid)
                cwd = event.get("cwd")
            result.add(agent, cwd, event.get("timestamp"))


def _protobuf_field(data, tag):
    """Read a single varint or length-delimited field from AGY step metadata."""
    offset = 0

    def number():
        nonlocal offset
        value = 0
        for shift in range(0, 64, 7):
            byte = data[offset]
            offset += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError()

    while offset < len(data):
        key = number()
        wire = key & 7
        if wire == 0:
            value = number()
        elif wire in (1, 2, 5):
            length = number() if wire == 2 else (8 if wire == 1 else 4)
            if offset + length > len(data):
                raise ValueError()
            value = data[offset:offset + length]
            offset += length
        else:
            raise ValueError()
        if key >> 3 == tag:
            return value
    return None


def _query(path, sql, deadline):
    if not path.is_file() or path.is_symlink():
        return
    uri = path.absolute().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True, timeout=.2)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        yield from db.execute(sql)


def _agy(result, root):
    folders = """SELECT conversation_id, workspace_uris FROM conversation_summaries
                 WHERE length(workspace_uris) < 32768 ORDER BY last_modified_time DESC LIMIT 513"""
    steps = """SELECT metadata FROM steps WHERE step_type=14 AND status=3 AND length(metadata)<65536
               ORDER BY idx DESC LIMIT 4097"""
    seen = set()
    for sid, locations in _query(root / "conversation_summaries.db", folders, result.stop):
        if len(seen) >= 512 or time.monotonic() > result.stop:
            result.partial = True
            break
        if not isinstance(sid, str) or not _UUID.fullmatch(sid) or sid in seen:
            continue
        seen.add(sid)
        try:
            paths = json.loads(locations)
            cwd = None
            for item in paths if isinstance(paths, list) else ():
                if not isinstance(item, str):
                    continue
                uri = urlsplit(item)
                if uri.scheme == "file" and uri.netloc in ("", "localhost"):
                    cwd = unquote(uri.path, errors="strict")
                    break
            db = root / "conversations" / (sid + ".db")
            if not db.is_file() or Path(str(db) + "-wal").exists():
                result.partial = True
            for i, (meta,) in enumerate(_query(db, steps, result.stop)):
                if i >= 4096 or time.monotonic() > result.stop:
                    result.partial = True
                    break
                try:
                    stamp = _protobuf_field(meta, 7) or _protobuf_field(meta, 1)
                    result.add("AGY", cwd, _protobuf_field(stamp, 1))
                except (TypeError, IndexError, ValueError):
                    result.partial = True
        except (ValueError, RecursionError, OSError, sqlite3.Error, TypeError):
            result.partial = True


def scan(home, period=None):
    result = _Counts(period or window())
    try:
        _agy(result, home / ".gemini/antigravity-cli")
    except (OSError, sqlite3.Error):
        result.partial = True
    candidates = []
    for agent, folder, pattern in (("Codex", ".codex/sessions", "*/*/*/rollout-*.jsonl"),
                                    ("Claude", ".claude/projects", "*/*.jsonl")):
        try:
            for path in (home / folder).glob(pattern):
                if len(candidates) >= 4096 or time.monotonic() > result.stop:
                    result.partial = True
                    break
                if agent == "Claude" and not _UUID.fullmatch(path.stem):
                    continue
                if not path.is_symlink() and path.is_file():
                    mtime = path.stat().st_mtime
                    if mtime >= result.boundaries[0]:
                        candidates.append((mtime, path, agent))
        except OSError:
            result.partial = True
    seen = set()
    for _, path, agent in sorted(candidates, reverse=True):
        if result.remaining < _MIB or time.monotonic() > result.stop:
            result.partial = True
            break
        try:
            _transcript(result, path, agent, seen)
        except (OSError, ValueError, RecursionError):
            result.partial = True
    return result.result()


if __name__ == "__main__":
    period = json.loads(sys.argv[1]) if len(sys.argv) > 1 else window()
    print(json.dumps(scan(Path.home(), period), separators=(",", ":")))
