"""Regression tests with an isolated HOME, fake CLI programs and no SSH traffic."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app import native
from app.native import Native

SID = "009a1fed-a2ce-4200-b911-eecba650a19d"


class NativeTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name).resolve()
        self.bin = self.home / "bin '$(touch bad)'"
        self.bin.mkdir()
        self.cwd = self.home / "代码 ' ; touch bad ; $(touch bad)"
        self.cwd.mkdir()
        env = patch.dict(os.environ, {"HOME": str(self.home), "PATH": str(self.bin),
                                      "SHELL": "/bin/sh"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        # System-wide Homebrew/npm installations should not influence this fixture.
        probe = patch.object(native, "_PROBE", native._PROBE.replace(":/opt/homebrew/bin:/usr/local/bin", ""))
        probe.start()
        self.addCleanup(probe.stop)
        self.native = Native(["@local", "cluster-test", "-oProxyCommand=oops", "cluster-test;echo bad"])
        self.addCleanup(self.native.close)
        for tool in ("codex", "agy", "claude", "python3"):
            self.fake(tool, 'printf "%s\\n" "$PWD" "${CUDA_VISIBLE_DEVICES-unset}" "$@"')
        self.fake("uname", "echo Darwin")
        self.info = self.native.inspect("@local")

    def fake(self, name, script):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + script + "\n", encoding="utf-8")
        path.chmod(0o700)

    def test_inspect_local_and_remote(self):
        self.assertEqual(self.info, {
            "os": "macOS", "python": str(self.bin / "python3"),
            "paths": {name: str(self.bin / name.lower()) for name in ("Codex", "AGY", "Claude")},
        })
        with patch.object(self.native, "run", return_value=(
            "login banner\nUNIFY_TOOLS\0Linux\0/usr/bin/python3\0codex\0/home/test/agy\0\0"
        )):
            remote = self.native.inspect("cluster-test")
        self.assertEqual(remote["os"], "Linux")
        self.assertEqual(remote["paths"], {"Codex": "", "AGY": "/home/test/agy", "Claude": ""})
        with patch.object(self.native, "run", return_value="no record"), self.assertRaises(RuntimeError):
            self.native.inspect("cluster-test")

    def test_launch_passes_literal_arguments_and_gpu_even_when_zero(self):
        for alias in ("@local", "cluster-test"):
            for agent, resume in (("Codex", "resume"), ("AGY", "--conversation"), ("Claude", "--resume")):
                with self.subTest(alias=alias, agent=agent):
                    argv, cwd = self.native.launch(alias, self.info, agent, "~/" + self.cwd.name, SID, 0)
                    if alias == "cluster-test":
                        self.assertEqual(argv[-2], alias)
                        self.assertIn("StrictHostKeyChecking=yes", argv)
                        self.assertIn("BatchMode=yes", argv)
                        self.assertIn("-tt", argv)
                        # Model the receiving login shell, without running an SSH client.
                        argv, cwd = ["/bin/sh", "-c", argv[-1]], self.home
                    output = subprocess.check_output(argv, cwd=cwd, timeout=5).decode()
                    self.assertEqual(output.splitlines(), [str(self.cwd), "0", resume, SID])
                    self.assertFalse((self.home / "bad").exists())
                    self.assertFalse((self.cwd / "bad").exists())
                    self.assertNotIn("CUDA_VISIBLE_DEVICES", os.environ)

    def test_shell_needs_no_tool_info(self):
        argv, cwd = self.native.launch("@local", None, "Shell", "")
        self.assertEqual((argv, cwd), (["/bin/sh", "-l"], str(self.home)))
        argv, cwd = self.native.launch("cluster-test", None, "Shell", "~/", gpu=2)
        self.assertIn("BatchMode=yes", argv)
        self.assertEqual(shlex.split(argv[-1])[-2:], ["~/", "2"])
        argv, cwd = self.native.launch("@local", self.info, "Codex", "~")
        output = subprocess.check_output(argv, cwd=cwd, timeout=5).decode()
        self.assertEqual(output.splitlines(), [str(self.home), "unset"])

    def test_gui_path_finds_a_node_install_without_loading_shell_profiles(self):
        node = self.home / ".nvm/versions/node/v22.0.0/bin"
        node.mkdir(parents=True)
        (self.bin / "codex").rename(node / "codex")
        (self.home / ".profile").write_text("exit 7\n")
        info = self.native.inspect("@local")
        self.assertEqual(info["paths"]["Codex"], str(node / "codex"))
        with patch.dict(os.environ, {"PATH": ""}):
            argv, cwd = self.native.launch("@local", info, "Codex", "~/")
        self.assertIn("PATH=" + str(node) + ":", argv[1])
        self.assertNotIn("::", argv[1])
        output = subprocess.check_output(argv, cwd=cwd, timeout=5).decode()
        self.assertEqual(output.splitlines(), [str(self.home), "unset"])

    def test_long_ssh_alias_and_liveness_limits(self):
        alias = "a" * 255
        client = Native([alias, alias + "b"])
        self.addCleanup(client.close)
        argv, _ = client.launch(alias, None, "Shell", "~/")
        self.assertEqual(argv[-2], alias)
        self.assertLess(len(argv[argv.index("-S") + 1]), 90)
        self.assertIn("ConnectTimeout=10", argv)
        self.assertIn("ServerAliveInterval=20", argv)
        self.assertIn("ServerAliveCountMax=3", argv)
        with self.assertRaises(ValueError):
            client.launch(alias + "b", None, "Shell", "~/")

    def test_rejects_injection_before_spawning(self):
        with patch("app.native.subprocess.run") as run:
            for alias in ("unknown", "-oProxyCommand=oops", "cluster-test;echo bad", None):
                with self.assertRaises(ValueError):
                    self.native.inspect(alias)
            for invalid in ("--help", SID + ";touch bad", SID + "\n", "123", 1):
                with self.assertRaises(ValueError):
                    self.native.launch("cluster-test", self.info, "Codex", "/", invalid)
            for invalid in (-1, "1", "1;touch bad", 1.5, True):
                with self.assertRaises(ValueError):
                    self.native.launch("cluster-test", self.info, "Codex", "/", gpu=invalid)
            for invalid in ("~someone", "relative", "-P", "/tmp\0oops", "/tmp\noops"):
                with self.assertRaises(ValueError):
                    self.native.launch("cluster-test", self.info, "Codex", invalid)
            for agent in ("Shell", "other"):
                with self.assertRaises(ValueError):
                    self.native.launch("cluster-test", self.info, agent, "/", SID)
            for binary in ("", "-o", "relative", "/bin/sh\0oops"):
                with self.assertRaises(ValueError):
                    self.native.launch("cluster-test", {"paths": {"AGY": binary}}, "AGY", "/")
            run.assert_not_called()

    @patch("app.native.subprocess.run")
    def test_remote_source_uses_stdin(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "完成".encode(), b"")
        source = b"print('fixture')\n"
        command = [str(self.bin / "python3"), "-I", "-B", "-"]
        self.assertEqual(self.native.run("cluster-test", command, source, 11), "完成")
        argv = run.call_args.args[0]
        self.assertEqual(shlex.split(argv[-1]), ["exec", *command])
        self.assertEqual(argv[-2], "cluster-test")
        for flag in ("-T", "BatchMode=yes", "StrictHostKeyChecking=yes", "ForwardAgent=no"):
            self.assertIn(flag, argv)
        self.assertEqual(run.call_args.kwargs["input"], source)
        self.assertEqual(run.call_args.kwargs["timeout"], 11)
        run.side_effect = subprocess.TimeoutExpired("ssh", 11)
        with self.assertRaisesRegex(RuntimeError, "超时"):
            self.native.run("cluster-test", command, source, 11)

    @patch("app.native.subprocess.run")
    def test_uses_only_private_control_socket_and_closes_once(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
        self.assertTrue(self.native.login("@local")["ready"])
        self.assertFalse(self.native.connected("cluster-test"))
        run.assert_not_called()
        self.assertTrue(self.native.login("cluster-test")["ready"])
        argv = run.call_args.args[0]
        self.assertIn("ControlPersist=5m", argv)
        self.assertIn("ControlMaster=auto", argv)
        self.assertEqual(argv[-2:], ["cluster-test", "true"])
        self.assertIn("BatchMode=yes", argv)
        control = Path(argv[argv.index("-S") + 1])
        self.assertEqual(control.parent.stat().st_mode & 0o777, 0o700)
        control.touch()
        self.assertTrue(self.native.connected("cluster-test"))
        self.assertEqual(run.call_args.args[0][-3:], ["-O", "check", "cluster-test"])
        self.native.close()
        self.assertEqual(run.call_args.args[0][-3:], ["-O", "exit", "cluster-test"])
        self.assertFalse(control.parent.exists())
        self.native.close()
        self.assertEqual(run.call_count, 3)
        with self.assertRaises(RuntimeError):
            self.native.inspect("@local")

    @patch("app.native.sys.platform", "darwin")
    @patch("app.native.subprocess.run")
    def test_password_prompt_belongs_to_terminal(self, run):
        run.side_effect = [
            subprocess.CompletedProcess([], 255, b"", b"Permission denied (publickey,password)."),
            subprocess.CompletedProcess([], 0, b"", b""),
        ]
        self.assertFalse(self.native.login("cluster-test")["ready"])
        terminal = run.call_args.args[0]
        self.assertEqual(terminal[0], "/usr/bin/osascript")
        self.assertNotIn("cluster-test", terminal[2])
        command = shlex.split(terminal[-1])
        self.assertIn("BatchMode=no", command)
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertEqual(command[-2:], ["cluster-test", "true"])
        self.assertTrue(all(call.kwargs["input"] == b"" for call in run.call_args_list))

    @patch("app.native.sys.platform", "linux")
    @patch("app.native.os.access", return_value=True)
    @patch("app.native.subprocess.Popen")
    @patch("app.native.subprocess.run")
    def test_linux_terminal_receives_an_argument_vector(self, run, popen, access):
        run.return_value = subprocess.CompletedProcess([], 255, b"", b"Permission denied")
        self.assertFalse(self.native.login("cluster-test")["ready"])
        command = popen.call_args.args[0]
        self.assertEqual(command[:3], ["/usr/bin/x-terminal-emulator", "-e", "/usr/bin/ssh"])
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertIn("BatchMode=no", command)
        self.assertEqual(command[-2:], ["cluster-test", "true"])

    @patch("app.native.subprocess.run")
    def test_unknown_key_does_not_open_terminal(self, run):
        run.return_value = subprocess.CompletedProcess([], 255, b"", b"Host key verification failed.")
        with self.assertRaisesRegex(RuntimeError, "指纹"):
            self.native.login("cluster-test")
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
