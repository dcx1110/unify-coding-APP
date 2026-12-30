**[English](README.md)** | [简体中文](README.zh-CN.md)

<div align="center">
  <img src="docs/icon.png" alt="Unify Coding" width="104" height="104">
  <h1>Unify Coding</h1>
  <p><strong>Pick up a coding session on your Mac or an SSH host, right where you left it.</strong></p>
  <p>macOS 13+ · Apple Silicon &amp; Intel · v1.1.1 · MIT</p>
  <p><a href="docs/usage.en.md">User guide</a>　·　<a href="docs/design.en.md">Architecture</a>　·　<a href="README.zh-CN.md">中文主页</a>　·　<a href="LICENSE">License</a></p>
</div>

![Dashboard with a daily message heatmap above recent sessions, projects, GPU availability and the current device](docs/workspace.png)

Press **⌘K** to find a project you opened in VS Code. Pick the machine and directory, then start Codex, Claude Code, Antigravity CLI (AGY) or a shell. If a task needs GPU memory, **⇧⌘G** shows the cards on your connected servers and the accounts using them.

Unify Coding runs each tool on the selected machine with that machine’s files and CLI configuration. You can work entirely on your Mac, add one SSH host, or switch between several. The app interface is in Simplified Chinese. The English guide pairs each control with its on-screen label.

**New in 1.1** · On **工作台** (Dashboard), filter the activity heatmap by device, tool or date range. Click a day to see which projects you worked on. The chart counts user messages in available history. Missing records can leave gaps, and message counts cannot measure hours worked. Open **外观与布局** (Appearance and layout) in the top right to choose a blue palette and dashboard layout.

**Fixed in 1.1.1** · In compatibility mode, the embedded session sidebar now shows the Unify Coding logo and name. The page title also keeps the Unify Coding name when you switch sessions. The optional AgentDeck adapter still requires a separate installation.

## Get started

Download `Unify-Coding-1.1.1-macOS.zip` from **Releases → Unify Coding 1.1.1**, or build from source. Both paths require macOS 13+, Xcode Command Line Tools and Python 3.9+ at `/usr/bin/python3`. Install the tools with `xcode-select --install` if needed.

**Upgrading?** Save your work and check any running terminal jobs before quitting. Unzip the download, replace `Unify Coding.app` in Applications and reopen it. The new version uses your existing preferences.

To build, choose **Code → Download ZIP** on GitHub or clone the repository. Open Terminal in the folder containing `build.sh` and run the following commands.

```sh
./build.sh
open "build/Unify Coding.app"
```

The build uses local tools and includes the frontend dependencies. Quit the app before moving it to Applications. The Universal 2 build is ad hoc signed and has no Apple notarization. It has been tested on Apple Silicon. Intel hardware testing is pending. If macOS cannot verify a downloaded copy, use the source build.

**Try a local shell first.** Choose **打开终端** (Open terminal), select **这台 Mac** (This Mac), set the folder to `~/` and choose Shell. Run `pwd` to check the working directory.

## Before using an AI tool

> [!IMPORTANT]
> **Sign in on the machine that will run the CLI.** SSH signs you in to the server. Each AI tool needs its own authentication under that server account. Signing in on your Mac does not sign you in on the server. Check each host and user you plan to use. Only set up the tools you need. If your organization already supplies working credentials, keep that setup.

After connecting, open **交互终端 → Shell** (Interactive terminal → Shell) on the selected host. Confirm `hostname` and `whoami`, then check the tool's status. If it needs authentication, follow the vendor's instructions.

| Tool | Check first | Sign in if needed |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/cli/reference/) | `codex login status` | `codex login` |
| [Antigravity CLI (AGY)](https://antigravity.google/docs/cli/reference/) | `agy login --status` | `agy login` |
| [Claude Code](https://code.claude.com/docs/en/cli-reference) | `claude auth status` | `claude auth login` |

For a headless server, see the [remote sign-in steps](docs/usage.en.md). A successful CLI check confirms authentication at that moment. Model access and API connectivity still depend on the account and network.

## Connect your first server

Use an existing SSH alias or add a block like this to `~/.ssh/config` on your Mac. Substitute the hostname and account supplied by your administrator.

```sshconfig
Host gpu-lab
    HostName gpu.example.org
    User researcher
    Port 22
```

1. Run `ssh gpu-lab` in Terminal. Verify the host key fingerprint with your administrator before accepting it. Use `hostname` and `whoami` to check the remote environment, then type `exit`.
2. Click refresh in the top right. Expand **我的设备** (My devices), then select **gpu-lab → 连接并检测** (Connect and inspect). For password authentication, use **系统终端登录** (Sign in through Terminal) first, then run the inspection again.
3. Install and sign in to the tools you need on the machine where they will run. See the official guides for [Codex](https://developers.openai.com/codex/cli/), [Claude Code](https://code.claude.com/docs/en/quickstart) and [Antigravity CLI](https://antigravity.google/docs/cli/overview).
4. Select a recent folder in **项目目录** (Projects) or choose **新建会话** (New session), enter an existing remote directory, select a tool and open the terminal.

| To do this | Start here |
| --- | --- |
| Resume a conversation | Select **AI 会话** (AI sessions), filter by host and choose **重新检测** (Inspect again). Check the directory before choosing **终端续接** (Resume in terminal). Avoid writing to one session from two clients. |
| Reopen a VS Code project | Recent local and Remote SSH folders appear under **项目目录**. Remote folders are matched by SSH alias. Files stay on their original machine. |
| Keep several terminals open | Switch sessions in **终端** (Terminal). Hiding a page keeps its terminals alive. Quitting the app can interrupt foreground commands. |
| Change the startup host or theme | Set the default machine in **设置** (Settings). Use **外观与布局** to select light, dark or system appearance and a palette. |

[Full setup, CLI arguments and troubleshooting](docs/usage.en.md) · [How the app works](docs/design.en.md)

## Find GPU capacity

![Dark GPU view with memory and utilization per card on three example machines](docs/gpu.png)

On Linux hosts with Python 3 and `nvidia-smi`, compare memory and utilization by card or switch to **按用户** (By user) for per-account totals. The view distinguishes unknown usage from confirmed idle cards. All screenshots use fictional hosts, projects, accounts and measurements.

Starting a session from a card sets `CUDA_VISIBLE_DEVICES` for that terminal. It does not reserve a GPU or submit a job. Follow the allocation policy of your cluster.

## Architecture and privacy

- The Swift window uses AppKit and WKWebView. A Python service listens on loopback, issues a fresh launch key and connects xterm.js to local or remote pseudo-terminals.
- Standalone mode uses OpenSSH and the CLI installations on each host. The app reads project paths and session metadata. The activity reader processes supported history on its host and returns counts by date, tool and directory. Your CLI may send prompts and project content to its configured provider.
- Graphical conversations and Keychain controls require an optional, separately installed and explicitly trusted compatibility component. The public app runs independently. It ships without private profiles, SSH credentials or session databases.
- Run `/usr/bin/python3 -B -m unittest discover -s tests` for offline tests with isolated fixtures. No GPU, remote account or model credit is required.

## Acknowledgments and license

The SSH session workflow was inspired by [Kagura-0001/AgentDeck](https://github.com/Kagura-0001/AgentDeck). This project implements its own desktop interface and standalone backend. The optional adapter interacts with a separately installed application. AgentDeck source and binaries are excluded from this distribution.

Original code is distributed under the [MIT license](LICENSE), credited to **Unify Coding contributors**. See the [third-party notices](THIRD-PARTY-NOTICES.txt) for Lucide, Feather and xterm.js. Product names and trademarks belong to their respective owners.
