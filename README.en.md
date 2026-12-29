<div align="center">
  <img src="docs/icon.png" alt="Unify Coding" width="96">
  <h1>Unify Coding</h1>
  <p>A macOS workspace for local terminals, SSH projects, AI CLI sessions and NVIDIA GPUs.</p>
  <a href="README.md">中文主页</a> · <a href="docs/usage.md">Guide in Chinese</a> · <a href="docs/design.md">Architecture</a> · <a href="LICENSE">MIT</a>
</div>

![Workspace with fictional projects and hosts](docs/workspace.png)

## Build

Use macOS 13 or later with Xcode Command Line Tools and Python 3.9+ at `/usr/bin/python3`. Install the tools with `xcode-select --install` if needed. Download and extract the repository or clone it, then run the following in the repository root.

```sh
./build.sh
open "build/Unify Coding.app"
```

The build creates a locally signed Universal 2 app. It has no Apple notarization. Move it to Applications after quitting if desired. The interface is in Chinese.

## Connect and work

1. To start locally, choose **打开终端** and select **这台 Mac**, Shell and `~/`. Run `pwd`.
2. For SSH, add a named host to `~/.ssh/config`. Use a hostname and account you control.

   ```sshconfig
   Host gpu-lab
       HostName gpu.example.org
       User researcher
   ```

3. In Terminal, run `ssh gpu-lab`. Verify the server fingerprint with its administrator before accepting it. Confirm your account and exit. Refresh the device list, then select the host and **连接并检测**. If you need a password, use **系统终端登录** first. Authentication takes place in the system terminal.
4. Install and sign in to Codex, Claude Code or Antigravity CLI on the machine where it will run. Choose **新建会话** for a new session or **AI 会话** to resume a supported session by ID. **⌘K** searches projects and sessions, including matching recent VS Code folders.
5. Press **⇧⌘G** to see GPU snapshots on connected Linux machines with Python 3 and `nvidia-smi`. Switch to **按用户** for per-account usage. Starting a session on a card sets `CUDA_VISIBLE_DEVICES` for that terminal. It does not reserve a GPU or submit a job.

![GPU memory and utilization for three fictional hosts](docs/gpu.png)

## Scope and privacy

The Swift window loads a local WKWebView UI. An authenticated Python service on loopback manages OpenSSH, PTYs and read-only discovery probes. Tool credentials stay with the selected CLI on its host. Your CLI may send code and messages to its configured provider. The screenshots use synthetic data.

Standalone mode works without AgentDeck. Graphical conversations and Keychain controls require a separately installed and explicitly trusted compatibility component. It is excluded from this distribution. The remote workflow was inspired by [AgentDeck](https://github.com/Kagura-0001/AgentDeck).

Run `/usr/bin/python3 -B -m unittest discover -s tests` for the offline test suite. See the [MIT license](LICENSE) and [third-party notices](THIRD-PARTY-NOTICES.txt).
