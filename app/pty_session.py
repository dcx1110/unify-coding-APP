"""A POSIX terminal with a bounded, byte-addressed output history."""

import base64
import fcntl
import os
import selectors
import signal
import struct
import subprocess
import sys
import termios
import threading
import time


# Run the tty setup in a fresh interpreter. A preexec_fn could deadlock in
# the multithreaded server. Popen has already called setsid for this child.
_ATTACH = """
import fcntl, os, signal, sys, termios
try:
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    os.execvp(sys.argv[1], sys.argv[1:])
except OSError as exc:
    print("Terminal startup failed:", exc.strerror, file=sys.stderr)
    sys.exit(126)
"""


def _set_size(fd, cols, rows):
    if any(type(n) is not int or not 1 <= n <= 65535 for n in (cols, rows)):
        raise ValueError("invalid terminal dimensions")
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


class Terminal:
    _HISTORY = 1024 * 1024
    _CHUNK = 64 * 1024

    def __init__(self, argv: list[str], cwd: str, cols=100, rows=30):
        if not argv or isinstance(argv, str) or not all(isinstance(a, str) for a in argv):
            raise ValueError("expected a command and its arguments")
        self._changed = threading.Condition()
        self._writing = threading.Lock()
        self._closing = threading.Event()
        self._history = bytearray()
        self._end = 0
        self._done = False
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._fd, slave = os.openpty()
        try:
            os.set_blocking(self._fd, False)
            _set_size(slave, cols, rows)
            self._child = subprocess.Popen(
                [sys.executable, "-I", "-S", "-c", _ATTACH, *argv],
                cwd=cwd, stdin=slave, stdout=slave, stderr=slave,
                env=dict(os.environ, TERM="xterm-256color"),
                start_new_session=True, close_fds=True,
            )
        except BaseException:
            os.close(self._fd)
            raise
        finally:
            os.close(slave)
        try:
            self._reader.start()
        except BaseException:
            self._shutdown()
            raise

    def _pump(self):
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(self._fd, selectors.EVENT_READ)
                while not self._closing.is_set():
                    if not selector.select(0.1) and self._child.poll() is None:
                        continue
                    # A final write can race the select timeout and poll.
                    # Drain those bytes before marking the history complete.
                    try:
                        block = os.read(self._fd, self._CHUNK)
                    except BlockingIOError:
                        if self._child.returncode is not None:
                            break
                        continue
                    if not block:
                        break
                    with self._changed:
                        self._history.extend(block)
                        self._end += len(block)
                        if len(self._history) > self._HISTORY:
                            del self._history[:-self._HISTORY]
                        self._changed.notify_all()
        except OSError:
            # A closed slave returns EOF on macOS and often EIO on Linux.
            pass
        finally:
            self._shutdown()

    def _shutdown(self):
        self._closing.set()
        with self._changed:
            os.close(self._fd)
        try:
            child = self._child
            # Only this thread reaps the child. Keep its PID reserved until
            # the last group signal, and never signal a reaped child's PID.
            if child.returncode is None:
                try:
                    if os.getpgid(child.pid) == child.pid != os.getpgrp():
                        os.killpg(child.pid, signal.SIGHUP)
                        time.sleep(0.12)
                        os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
        finally:
            with self._changed:
                self._done = True
                self._changed.notify_all()

    def read(self, offset: int) -> dict:
        """Poll from an absolute byte offset. A gap restarts at the oldest byte."""
        if type(offset) is not int or offset < 0:
            raise ValueError("invalid terminal offset")
        with self._changed:
            self._changed.wait_for(lambda: self._done or offset != self._end, 0.6)
            start = self._end - len(self._history)
            gap = not start <= offset <= self._end
            if gap:
                offset = start
            pos = offset - start
            data = self._history[pos:pos + self._CHUNK]
            cursor = offset + len(data)
            done = self._done and cursor == self._end
        return dict(next=cursor, gap=gap, done=done,
                    data=base64.b64encode(data).decode("ascii"))

    def write(self, text: str):
        data = memoryview(text.encode("utf-8"))
        with self._writing:
            deadline = time.monotonic() + 2
            while data:
                with self._changed:
                    if self._closing.is_set():
                        raise BrokenPipeError("terminal closed")
                    try:
                        sent = os.write(self._fd, data)
                    except BlockingIOError:
                        sent = 0
                if sent:
                    data = data[sent:]
                elif time.monotonic() >= deadline:
                    raise TimeoutError("terminal input blocked")
                else:
                    self._closing.wait(0.01)

    def interrupt(self):
        # Send the tty's interrupt character, including through interactive SSH.
        self.write("\x03")

    def resize(self, cols, rows):
        with self._changed:
            if self._closing.is_set():
                raise BrokenPipeError("terminal closed")
            _set_size(self._fd, cols, rows)

    def close(self):
        self._closing.set()
        self._reader.join()
