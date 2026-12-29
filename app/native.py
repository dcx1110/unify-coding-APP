"""Local and OpenSSH process adapters for Unify Coding. Python 3.9+."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import threading


_LOCAL = "@local"
_SSH = "/usr/bin/ssh"
_SSH_OPTIONS = (
    "-o", "StrictHostKeyChecking=yes",
    "-o", "ConnectTimeout=10",
    "-o", "ServerAliveInterval=20",
    "-o", "ServerAliveCountMax=3",
    "-o", "ClearAllForwardings=yes",
    "-o", "ForwardAgent=no",
    "-o", "ForwardX11=no",
    "-o", "PermitLocalCommand=no",
    "-o", "RemoteCommand=none",
    "-o", "UpdateHostKeys=no",
)
_HOST = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,254}")
_UUID = re.compile(r"[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}")
_RESUME = {"Codex": "resume", "AGY": "--conversation", "Claude": "--resume"}
_EXTRA_PATH = (
    "$HOME/.local/bin:$HOME/.npm-global/bin:$HOME/.cargo/bin:$HOME/.volta/bin:"
    "$HOME/.bun/bin:$HOME/Library/pnpm:$HOME/.local/share/mise/shims:"
    "$HOME/.asdf/shims:$HOME/.nvm/current/bin:/opt/homebrew/bin:/usr/local/bin"
)

# Absolute paths only. A shell function or alias cannot be used with execve.
_PROBE = """
PATH="${PATH:-/usr/bin:/bin}:%s"
for bin in "$HOME"/.nvm/versions/node/*/bin; do
    if [ -d "$bin" ]; then PATH="$PATH:$bin"; fi
done
export PATH
find_tool() {
    path=$(command -v "$1" 2>/dev/null) || return 0
    case "$path" in
        /*) if [ -f "$path" ] && [ -x "$path" ]; then printf %%s "$path"; fi ;;
    esac
}
printf '\\nUNIFY_TOOLS\\000%%s\\000%%s\\000%%s\\000%%s\\000%%s\\000' \\
    "$(uname -s)" "$(find_tool python3)" "$(find_tool codex)" "$(find_tool agy)" "$(find_tool claude)"
""" % _EXTRA_PATH

# All dynamic values are positional arguments. Never evaluate the working directory.
_REMOTE_LAUNCH = """
case "$1" in
    '~') cd "$HOME" || exit 1 ;;
    '~/'*) cd "$HOME/${1#??}" || exit 1 ;;
    *) cd "$1" || exit 1 ;;
esac
if [ -n "$2" ]; then export CUDA_VISIBLE_DEVICES="$2"; fi
shift 2
if [ "$#" = 0 ]; then exec "${SHELL:-/bin/sh}" -l; fi
export PATH="${1%%/*}:${PATH:-/usr/bin:/bin}:%s"
exec "$@"
""" % _EXTRA_PATH

_TERMINAL = """
on run argv
    tell application "Terminal"
        activate
        do script (item 1 of argv)
    end tell
end run
"""


def _execute(argv, source=b"", timeout=25):
    """Pipe stdin explicitly, including when empty. No task inherits the UI's stdin."""
    try:
        result = subprocess.run(argv, input=source, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("操作超时，请检查网络和主机状态。") from exc
    except OSError as exc:
        raise RuntimeError(f"无法启动 {argv[0]}，请检查路径与权限。") from exc
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip()
        if "Host key verification failed" in message or "REMOTE HOST IDENTIFICATION HAS CHANGED" in message:
            raise RuntimeError("SSH 主机密钥未通过校验，请先在系统终端核对主机指纹。")
        if argv[0] == _SSH and result.returncode == 255 and "Permission denied" in message:
            raise PermissionError("SSH 身份验证失败，请检查密钥或使用系统终端登录。")
        raise RuntimeError(f"命令退出码 {result.returncode}。{message[-500:]}")
    return result.stdout.decode("utf-8", "replace")


def _path(value):
    return (isinstance(value, str) and value.startswith("/") and len(value) <= 4096
            and not re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value))


def valid_session_id(value):
    return isinstance(value, str) and _UUID.fullmatch(value) is not None


def _gpu_value(gpu):
    if gpu is None:
        return ""
    if type(gpu) is int and gpu >= 0:
        return str(gpu)
    raise ValueError("GPU 编号应为非负整数。")


class Native:
    """Own only this instance's SSH control sockets. Do not alter ~/.ssh/config."""

    def __init__(self, aliases):
        self._aliases = {a: str(i) for i, a in enumerate(aliases)
                         if isinstance(a, str) and (a == _LOCAL or _HOST.fullmatch(a))}
        self._lock = threading.RLock()
        # Keep sockaddr_un short, including on Macs with a long per-user TMPDIR.
        self._directory = tempfile.TemporaryDirectory(prefix="unify-", dir="/tmp")
        self._closed = False

    def _check(self, alias):
        if self._closed:
            raise RuntimeError("连接管理器已关闭。")
        if not isinstance(alias, str) or alias not in self._aliases:
            raise ValueError("请选择可用的 SSH 主机或本机。")

    def _socket(self, alias):
        return os.path.join(self._directory.name, self._aliases[alias])

    def _ssh(self, alias, *options, interactive=False):
        batch = "no" if interactive else "yes"
        return [_SSH, *_SSH_OPTIONS, "-S", self._socket(alias), "-o", "BatchMode=" + batch,
                *options, alias]

    def connected(self, alias):
        """Check our own master without starting a connection."""
        self._check(alias)
        if alias == _LOCAL:
            return True
        if not os.path.exists(self._socket(alias)):
            return False
        try:
            _execute(self._ssh(alias, "-O", "check"), timeout=3)
            return True
        except (RuntimeError, PermissionError):
            return False

    def login(self, alias):
        """Use configured keys first. OpenSSH alone handles the interactive prompt."""
        with self._lock:
            if self.connected(alias):
                return {"ready": True}
            # A short session with ControlPersist exits cleanly even if another
            # login wins the socket race or the application closes mid-prompt.
            options = ("-o", "ControlMaster=auto", "-o", "ControlPersist=5m", "-T")
            try:
                _execute([*self._ssh(alias, *options), "true"], timeout=15)
                return {"ready": True}
            except PermissionError:
                pass
            command = [*self._ssh(alias, *options, interactive=True), "true"]
            if sys.platform == "darwin":
                _execute(["/usr/bin/osascript", "-e", _TERMINAL, "exec " + shlex.join(command)])
            else:
                for program, flag in (("/usr/bin/x-terminal-emulator", "-e"),
                                      ("/usr/bin/gnome-terminal", "--"),
                                      ("/usr/bin/konsole", "-e"), ("/usr/bin/xterm", "-e")):
                    if os.access(program, os.X_OK):
                        terminal = subprocess.Popen(
                            [program, flag, *command], start_new_session=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                        threading.Thread(target=terminal.wait, daemon=True).start()
                        break
                else:
                    raise RuntimeError("找不到系统终端，请先配置 SSH 密钥或 ssh-agent。")
            return {"ready": False}

    def run(self, alias, argv, source, timeout=25, *, existing_only=False):
        """Run a trusted command, piping source through stdin instead of shell text."""
        self._check(alias)
        if not argv or not _path(argv[0]):
            raise ValueError("命令必须使用绝对路径。")
        if alias != _LOCAL:
            # A background activity read must not fall back to a new connection
            # if the previously checked master expires before ssh runs.
            fallback = ("-o", "ProxyCommand=/usr/bin/false") if existing_only else ()
            argv = [*self._ssh(alias, "-o", "ControlMaster=no", *fallback, "-T"), "exec " + shlex.join(argv)]
        return _execute(argv, source, timeout)

    def inspect(self, alias):
        data = self.run(alias, ["/bin/sh", "-c", _PROBE], b"")
        # Login banners and shell startup messages may surround the record.
        _, marker, fields = data.rpartition("UNIFY_TOOLS\0")
        parts = fields.split("\0", 5)
        if not marker or len(parts) != 6 or parts[0] not in ("Darwin", "Linux"):
            raise RuntimeError("无法识别主机环境，目前仅支持 macOS 和 Linux。")
        _, python, codex, agy, claude, _ = parts
        return {
            "os": "macOS" if parts[0] == "Darwin" else "Linux",
            "python": python if _path(python) else "",
            "paths": {name: path if _path(path) else ""
                      for name, path in zip(_RESUME, (codex, agy, claude))},
        }

    def launch(self, alias, info, agent, cwd, sid="", gpu=None):
        """Return the PTY child's argument vector and its local working directory."""
        self._check(alias)
        if not isinstance(cwd, str) or not (cwd in ("", "~") or cwd.startswith(("~/", "/"))):
            raise ValueError("工作目录应使用绝对路径或 ~/ 开头的路径。")
        if len(cwd) > 4096 or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", cwd):
            raise ValueError("工作目录包含无效字符。")
        cwd = cwd or "~"
        device = _gpu_value(gpu)
        if sid != "" and (agent == "Shell" or not valid_session_id(sid)):
            raise ValueError("仅能使用有效的会话 UUID 续接命令行工具。")
        command = []
        if agent != "Shell":
            if not isinstance(agent, str) or agent not in _RESUME:
                raise ValueError("不支持该命令行工具。")
            binary = (info or {}).get("paths", {}).get(agent)
            if not _path(binary):
                raise ValueError(f"未找到 {agent}，请检查安装和 PATH。")
            command = [binary]
            if sid:
                command.extend([_RESUME[agent], sid])

        if alias != _LOCAL:
            remote = ["/bin/sh", "-c", _REMOTE_LAUNCH, "unify", cwd, device, *command]
            return [*self._ssh(alias, "-o", "ControlMaster=no", "-tt"), "exec " + shlex.join(remote)], "/"

        directory = os.path.expanduser(cwd)
        if not os.path.isdir(directory):
            raise ValueError("本机工作目录不存在或不可访问。")
        env = ["CUDA_VISIBLE_DEVICES=" + device] if device else []
        if command:
            path = os.environ.get("PATH") or os.defpath
            extra = _EXTRA_PATH.replace("$HOME", str(Path.home()))
            env.append(f"PATH={os.path.dirname(command[0])}:{path}:{extra}")
        else:
            shell = os.environ.get("SHELL")
            command = [shell if _path(shell) else "/bin/sh", "-l"]
        return (["/usr/bin/env", *env, *command] if env else command), directory

    def close(self):
        """Disconnect only masters started here. Repeated shutdown is safe."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            for alias in self._aliases:
                if alias != _LOCAL and os.path.exists(self._socket(alias)):
                    try:
                        _execute(self._ssh(alias, "-O", "exit"), timeout=3)
                    except (RuntimeError, PermissionError):
                        pass
            self._directory.cleanup()
