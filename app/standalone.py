"""RPC adapter for the standalone desktop application, without external services."""

from contextlib import ExitStack
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading

if __package__:
    from . import activity, discover, gpu
    from .native import Native, valid_session_id
    from .pty_session import Terminal
else:
    import activity
    import discover
    import gpu
    from native import Native, valid_session_id
    from pty_session import Terminal


_LOCAL = "@local"
_THEMES = ("auto", "light", "dark")
_AGENTS = ("Codex", "Claude", "AGY")


def _host_id(alias):
    return "local" if alias == _LOCAL else "ssh-" + alias.casefold()


def _load(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (ValueError, OSError) as exc:
        raise ValueError("无法读取偏好设置，请检查文件内容和权限。") from exc
    if not isinstance(value, dict):
        raise ValueError("偏好设置应为 JSON 对象。")
    return value


def _save(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
        os.replace(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def _hidden(prefs):
    values = prefs.get("native_hidden")
    return {item for item in values if isinstance(item, str)} if isinstance(values, list) else set()


def _remote(client, alias, info, module):
    """Only the bundled, read-only probe source travels over SSH stdin."""
    python = info["python"]
    if not python:
        raise ValueError("远程主机上未检测到 Python 3。")
    source = Path(module.__file__).read_bytes()
    argv = [python, "-I", "-B", "-"]
    if module is activity:
        period = activity.window()
        argv.append(json.dumps(period, separators=(",", ":")))
        raw = client.run(alias, argv, source, timeout=12, existing_only=True)
    else:
        raw = client.run(alias, argv, source, timeout=25)
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("远程检测结果过大。")
    try:
        # All probes emit a single final JSON line after any SSH login banner.
        data = json.loads(raw.rstrip().rpartition("\n")[2])
    except (ValueError, RecursionError) as exc:
        raise ValueError("无法解析远程检测结果，请检查远程 Python 环境。") from exc
    return activity.validated(data, period) if module is activity else data


def _text(value, limit):
    return (isinstance(value, str) and len(value) <= limit
            and not re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value))


def _integer(value, maximum=2**53 - 1):
    # Python bool is an int subclass, but the browser must receive a JSON number.
    return type(value) is int and 0 <= value <= maximum


def _sessions(records):
    """Do not pass arbitrary host fields into the UI's session object."""
    if not isinstance(records, list):
        raise ValueError("远程会话索引格式不正确。")
    valid = []
    for row in records[:180]:
        if not isinstance(row, dict):
            continue
        agent, sid, cwd, updated = (row.get(key) for key in ("agent", "id", "cwd", "updated"))
        if (agent in _AGENTS and valid_session_id(sid) and _text(cwd, 4096)
                and cwd.startswith("/") and _integer(updated, 253402300799)):
            valid.append(dict(agent=agent, id=sid.lower(), cwd=cwd, updated=updated))
    return valid


def _gpu_snapshot(data):
    """Reject an invalid snapshot as a unit. A missing owner can imply a free GPU."""
    error = "远程 GPU 数据格式不正确。"
    if (not isinstance(data, dict) or not _integer(data.get("at"), 253402300799)
            or not isinstance(data.get("cards"), list) or len(data["cards"]) > 1024):
        raise ValueError(error)
    user = "" if data.get("user") is None else data["user"]
    notice, owner_notice = data.get("notice", ""), data.get("ownerNotice", "")
    if not (_text(user, 256) and _text(notice, 512) and _text(owner_notice, 512)):
        raise ValueError(error)
    cards = []
    seen = set()
    for card in data["cards"]:
        if (not isinstance(card, dict) or not _integer(card.get("index"), 1023)
                or card["index"] in seen or not _text(card.get("name"), 256)
                or type(card.get("ownersKnown")) is not bool
                or not isinstance(card.get("owners"), list) or len(card["owners"]) > 4096):
            raise ValueError(error)
        seen.add(card["index"])
        result = dict(index=card["index"], name=card["name"], ownersKnown=card["ownersKnown"], owners=[])
        for field in ("total", "used", "free", "util"):
            value = card.get(field)
            if value is not None and not _integer(value, 100 if field == "util" else 2**53 - 1):
                raise ValueError(error)
            result[field] = value
        for owner in card["owners"]:
            if (not isinstance(owner, dict) or not _text(owner.get("user"), 256) or not owner["user"]
                    or not _integer(owner.get("count")) or owner["count"] == 0
                    or (owner.get("used") is not None and not _integer(owner["used"]))):
                raise ValueError(error)
            result["owners"].append(dict(user=owner["user"], count=owner["count"], used=owner.get("used")))
        cards.append(result)
    return dict(user=user, at=data["at"], notice=notice, ownerNotice=owner_notice, cards=cards)


class Connector:
    def __init__(self, origin):
        self.origin = origin
        self.key = secrets.token_urlsafe(36)
        self.home = Path.home()
        self.pref = self.home / "Library/Application Support/Unify Coding/preferences.json"
        self._lock = threading.RLock()
        self._closed = False
        self._hosts = {}
        self._clients = {}
        self._info = {}
        self._activity_python = {}
        self._terms = {}

    def _check(self):
        if self._closed:
            raise ValueError("服务已停止。")

    def _refresh(self):
        # Keep existing SSH masters and PTYs alive across a configuration reload.
        self._hosts = {item["alias"]: item["folders"] for item in discover.inventory(self.home)}
        self._info.clear()
        # Refresh interactive tool discovery independently of previously inspected
        # activity readers. The latter still require a live app-owned SSH master.
        self._activity_python = {a: p for a, p in self._activity_python.items() if a in self._hosts}

    def _validate(self, alias):
        if not self._hosts:
            self._refresh()
        if not isinstance(alias, str) or alias not in self._hosts:
            raise ValueError("未找到此设备，请刷新 SSH 配置。")

    def _client(self, alias):
        with self._lock:
            self._check()
            self._validate(alias)
            if alias not in self._clients:
                self._clients[alias] = Native([alias])
            return self._clients[alias]

    def _inventory(self):
        with self._lock:
            self._refresh()
            prefs = _load(self.pref)
            hidden = _hidden(prefs)
            excluded = activity.excluded_devices(prefs, _LOCAL)
            removed = []
            account = getpass.getuser()
            hosts = []
            for alias, folders in self._hosts.items():
                if alias in excluded:
                    removed.append(alias)
                    continue
                local = alias == _LOCAL
                uid = _host_id(alias)
                client = self._clients.get(alias)
                hosts.append(dict(
                    id=uid, alias=alias, local=local, folders=folders,
                    connected=local or (client is not None and client.connected(alias)),
                    saved=False, user=account if local else "",
                    monitor=not local and uid not in hidden, managed=[], groups={},
                ))
            default = prefs.get("native_default")
            if default not in [item["id"] for item in hosts]:
                default = "local"
            theme = prefs.get("theme")
            return dict(compat=False, account=account, hosts=hosts, default=default, removed=removed,
                        theme=theme if theme in _THEMES else "auto", **activity.appearance(prefs))

    def _preferences(self, req):
        with self._lock:
            prefs = _load(self.pref)
            activity.set_appearance(prefs, req)
            if "excluded" in req:
                self._validate(req.get("alias"))
                activity.set_excluded(prefs, req, self._hosts, _LOCAL)
            if "theme" in req:
                if req["theme"] not in _THEMES:
                    raise ValueError("无效的主题。")
                prefs["theme"] = req["theme"]
            if "monitor" in req:
                alias = req.get("alias")
                self._validate(alias)
                if alias == _LOCAL or type(req["monitor"]) is not bool:
                    raise ValueError("请选择远程设备并指定是否开启 GPU 监测。")
                hidden = _hidden(prefs)
                (hidden.discard if req["monitor"] else hidden.add)(_host_id(alias))
                prefs["native_hidden"] = sorted(hidden)
            if "default" in req:
                if not self._hosts:
                    self._refresh()
                if req["default"] not in [_host_id(alias) for alias in self._hosts]:
                    raise ValueError("所选默认设备不可用。")
                prefs["native_default"] = req["default"]
            _save(self.pref, prefs)
            return {}

    def _environment(self, client, alias, refresh=False):
        with self._lock:
            if not refresh and alias in self._info:
                return self._info[alias]
        info = client.inspect(alias)
        with self._lock:
            self._check()
            self._info[alias] = info
        return info

    def _inspect(self, client, alias):
        info = self._environment(client, alias, refresh=True)
        sessions = []
        if alias == _LOCAL:
            sessions = discover.sessions(self.home)
        else:
            with self._lock:
                self._activity_python.pop(alias, None)
            if info["python"]:
                sessions = _sessions(_remote(client, alias, info, discover))
                with self._lock:
                    if alias in self._hosts:
                        self._activity_python[alias] = info["python"]
        return dict(info, sessions=sessions)

    def _launch(self, client, alias, req):
        agent = "Shell" if req["op"] == "shell" else req.get("agent")
        if req["op"] == "launch" and agent not in _AGENTS:
            raise ValueError("请选择已支持的命令行工具。")
        cwd, sid, device = req.get("cwd"), req.get("id", ""), req.get("gpu")
        if not _text(cwd, 4096) or not cwd.startswith(("/", "~/")):
            raise ValueError("工作目录应使用绝对路径或 ~/ 开头的路径。")
        if sid != "" and (agent == "Shell" or not valid_session_id(sid)):
            raise ValueError("无效的会话 UUID。")
        if device is not None:
            if alias == _LOCAL or type(device) is not int or not 0 <= device < 1024:
                raise ValueError("无效的 GPU 编号。")
            if sid:
                raise ValueError("续接会话请保持原设备环境。")
        info = None if agent == "Shell" else self._environment(client, alias)
        argv, directory = client.launch(alias, info, agent, cwd, sid, device)
        with self._lock:
            self._check()
            if len(self._terms) >= 16:
                raise ValueError("请关闭一些终端后重试。")
            key = secrets.token_hex(14)
            self._terms[key] = Terminal(argv, directory)
        return dict(key=key, agent=agent, alias=alias, cwd=cwd, id=sid)

    def _terminal(self, op, req):
        key = req.get("key")
        with self._lock:
            if not isinstance(key, str) or key not in self._terms:
                raise ValueError("终端已关闭或不存在。")
            term = self._terms.pop(key) if op == "close" else self._terms[key]
        # Do not block input or other PTYs while a long poll is waiting for output.
        if op == "read":
            return term.read(req.get("offset", 0))
        if op == "input":
            if not isinstance(req.get("text"), str):
                raise ValueError("无效的终端输入。")
            term.write(req["text"])
        elif op == "size":
            term.resize(req.get("cols"), req.get("rows"))
        elif op == "interrupt":
            term.interrupt()
        else:
            term.close()
        return {}

    def perform(self, req):
        self._check()
        op = req.get("op")
        if op == "inventory":
            return self._inventory()
        if op == "preferences":
            return self._preferences(req)
        if op in ("read", "input", "size", "interrupt", "close"):
            return self._terminal(op, req)
        if op not in ("recent", "activity", "login", "inspect", "gpu", "shell", "launch"):
            raise ValueError("不支持此操作。")
        alias = req.get("alias")
        if op == "activity":
            with self._lock:
                self._validate(alias)
                client = self._clients.get(alias)
                reader = self._activity_python.get(alias)
            if alias == _LOCAL:
                return activity.scan(self.home)
            if client and reader and client.connected(alias):
                try:
                    return _remote(client, alias, dict(python=reader), activity)
                except (RuntimeError, PermissionError):
                    pass
            return dict(rows=[], partial=True)
        client = self._client(alias)
        if op == "recent":
            return dict(managed=[], groups={})
        try:
            if op == "login":
                with self._lock:
                    self._activity_python.pop(alias, None)
                return client.login(alias)
            if op == "inspect":
                return self._inspect(client, alias)
            if op == "gpu":
                if alias == _LOCAL or _host_id(alias) in _hidden(_load(self.pref)):
                    raise ValueError("未启用此设备的资源监测。")
                info = self._environment(client, alias)
                if info["os"] != "Linux":
                    raise ValueError("仅支持远程 Linux 主机的 GPU 检测。")
                return _gpu_snapshot(_remote(client, alias, info, gpu))
            return self._launch(client, alias, req)
        except (RuntimeError, PermissionError) as exc:
            raise ValueError(str(exc)) from exc

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            clients, terms = self._clients, self._terms
            self._clients, self._terms = {}, {}
        with ExitStack() as cleanup:
            for client in clients.values():
                cleanup.callback(client.close)
            for term in terms.values():
                cleanup.callback(term.close)
