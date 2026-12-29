**[English](usage.en.md)** | [简体中文](usage.md)

# Unify Coding user guide

Unify Coding brings projects, command-line sessions, and NVIDIA GPU status from your Mac and SSH hosts into one window. **The device you select determines where commands run.** Each device has its own working directories, installed tools, sign-ins, and session history.

To try a local shell, follow section 1. You can do that without an SSH host or an AI account. The steps below cover the default standalone mode. They use the Chinese labels shown in the app, followed by their English meanings. For details about the local service, remote data access, and terminal lifetimes, see the [design notes](design.en.md).

## 1. Build the app and open a local shell

You need macOS 13 or later, the Xcode Command Line Tools, and Python 3.9 or later.

1. If you haven't installed the Command Line Tools, open **Terminal** on your Mac, run the following command, and follow the macOS prompts.

   ```sh
   xcode-select --install
   ```

2. In Terminal, change to the repository root, the directory containing `build.sh`. Check that the compiler and system Python are available, then build and open the app.

   ```sh
   xcode-select -p
   xcrun --find swiftc
   /usr/bin/python3 --version
   /usr/bin/python3 -I -B -c 'import sqlite3'
   ./build.sh
   open "build/Unify Coding.app"
   ```

   The build produces `build/Unify Coding.app`. The app includes its own terminal interface. Its backend uses `/usr/bin/python3` and the Python standard library. You can install Codex, Claude Code, or AGY separately when you need them.

3. On **工作台** (Dashboard), click **打开终端** (Open terminal). Set **运行位置** (Run on) to **这台 Mac** (This Mac), enter `~/` in **工作目录** (Working directory), select **Shell**, and click **打开终端** (Open terminal).
4. Run `hostname` and `pwd`. You should see your Mac's hostname and your home directory. Type `exit` to leave the shell.

> [!IMPORTANT]
> **Sign in on the machine that will run the CLI.** SSH signs you in to the server. Each AI tool needs its own authentication under that server account. Signing in on your Mac does not sign you in on the server. Check each host and user you plan to use. Only set up the tools you need. If your organization already supplies working credentials, keep that setup.

### Customize the dashboard

Open **外观与布局** (Appearance and layout) in the top right. Choose **浅色** (Light), **深色** (Dark) or **跟随系统** (System). The default palette is **海洋蓝** (Ocean). Try **冰川蓝** (Glacier) for cooler blues or **鸢尾蓝** (Iris) for a violet tint.

**双栏** (Two columns) puts the welcome panel beside the heatmap and keeps recent sessions, projects, GPU status and the current device below. **紧凑双栏** (Compact) uses less vertical space. **全宽日历** (Full-width calendar) gives the chart more room. The app remembers your choices on this Mac.

### Read the activity heatmap

1. On **工作台** (Dashboard), use **全部设备** (All devices) to choose a machine. In the chart, use **全部工具** (All tools) to narrow the results to a CLI. Open **过去一年** (Past year) to choose the last 90, 180 or 365 days.
2. Hover over a square for the date and message count. Click it to see the breakdown by project, tool and device. Each square represents a calendar day in your Mac’s time zone. A day with at least one matching user message counts as an active day.
3. Select a project in the day details to open the new session form with its device, directory and tool selected. To resume the original conversation, use **AI 会话** (AI sessions) instead.
4. Click **工作活跃度** (Activity) below the chart to see the color scale and each device’s status. In standalone mode, run **连接并检测** (Connect and detect) on the server first. Keep its SSH connection active and choose **工作活跃度 → 刷新活跃度** (Activity → Refresh activity). The server needs Python 3. Compatibility mode uses only graphical session history already synced to the Mac for remote activity.

The chart counts user messages from supported history, including messages sent outside Unify Coding when the CLI recorded them. AI replies, tool output and shell keystrokes are excluded. Missing history, limited scans, disconnected hosts and changes in CLI formats can all reduce the count. An empty square means the app found no matching messages. It cannot tell you how many hours you worked.

## 2. Connect to an SSH host

### Set up an alias and verify the host

1. On your Mac, open `~/.ssh/config`. Reuse an existing `Host` alias if you already have one. Otherwise, add an entry alongside your existing configuration. Replace the example hostname, username, and port with the values for your server.

   ```sshconfig
   Host gpu-lab
       HostName gpu.example.org
       User researcher
       Port 22
   ```

   You can also find an example under **设置** (Settings) → **设备与登录** (Devices and sign-in) → **连接指南** (Connection guide).

2. In macOS Terminal, run `ssh gpu-lab`. On the first connection, compare the host key fingerprint with the one supplied by your administrator or another trusted source. Accept the key only if the fingerprints match. If SSH reports a changed host key, investigate the change before proceeding. Leave host key verification enabled.
3. At the remote prompt, check the host, account, working directory, and Python installation. The last command returns you to your Mac.

   ```sh
   hostname
   whoami
   pwd
   python3 --version
   python3 -I -B -c 'import sqlite3'
   exit
   ```

The app can detect tools on Linux and macOS hosts. To read session indexes, it needs Python 3 with the `sqlite3` standard library module on the remote host. We recommend Python 3.9 or later there as well. You can use a plain remote shell without remote Python. GPU monitoring requires a Linux host with NVIDIA drivers.

### Connect from Unify Coding

1. Click the refresh button in the top right. Expand **我的设备** (My devices) in the sidebar and look for `gpu-lab`. The app follows `Include` directives and lists explicit aliases. If your configuration contains only patterns such as `Host *` or `Host gpu-*`, add a specific entry for the host.
2. Click `gpu-lab`, then **连接并检测** (Connect and detect). If you have a working SSH key or agent, this may be all you need.
3. For interactive authentication, click **系统终端登录** (Sign in via macOS Terminal). The app first tries your existing credentials. If you need to enter a password or respond to another prompt, OpenSSH asks you in macOS Terminal. If macOS asks for permission to control Terminal, check which app made the request before approving it. When the login command finishes, return to Unify Coding and click **连接并检测** (Connect and detect) again.
4. Review the detected tools in the device details. Click **交互终端** (Interactive terminal), check that the target is `gpu-lab`, and select **Shell**. Run `hostname`, `whoami`, and `pwd` to confirm the host, user, and directory before working on a project.

The first manual login establishes trust in the host. Unify Coding maintains its own reusable SSH connection, which may expire after about five minutes of inactivity following an interactive login. Repeat step 3 if you need to authenticate again. Standalone mode has no password-saving button.

To select a device by default, go to **设置** (Settings) → **设备与登录** (Devices and sign-in) → **启动时选择** (Select at startup). The host's authentication requirements still apply.

In the device details, choose **移除设备** (Remove device) and confirm to exclude that alias from devices, projects, sessions, GPU monitoring and the heatmap. Your SSH configuration, files and Keychain entries are preserved. To restore the alias, open **设置 → 设备与登录 → 已移除的设备** (Settings → Devices and sign-in → Removed devices).

## 3. Install, sign in to, and detect AI tools

Install the CLI you want to use **on the device and under the account where it will run**. Follow the vendor's instructions linked below. Installing a tool and signing in on your Mac does not carry over to `gpu-lab`. Configure any proxy, network access, or account permissions on the target host too.

| Tool and installation guide | Find the executable | First launch | Command used to resume |
| --- | --- | --- | --- |
| [Codex](https://developers.openai.com/codex/cli/) | `command -v codex` | `codex` | `codex resume <UUID>` |
| [Claude Code](https://code.claude.com/docs/en/quickstart) | `command -v claude` | `claude` | `claude --resume <UUID>` |
| [AGY (Google Antigravity CLI)](https://antigravity.google/docs/cli/overview) | `command -v agy` | `agy` | `agy --conversation <UUID>` |

1. Open an interactive shell on the target host and run the command in the **First launch** column. Follow the tool's sign-in and authorization prompts. You can use `--help` to check which arguments your installed version accepts.
2. Return to the device details and run detection again, or open **AI 会话** (AI sessions), select the device, and click **重新检测** (Rescan).
3. Look for **已安装** (Installed). This means the app found an executable. Run the CLI to verify your sign-in, model access, quota, and project permissions.

In the table, `<UUID>` stands for the session ID generated by the CLI. Unify Coding fills it in when you resume a session.

### Authenticate from a remote shell

After connecting, open **交互终端 → Shell** (Interactive terminal → Shell) on the selected host. Confirm `hostname` and `whoami`, then check the tool's status. If it needs authentication, follow the vendor's instructions.

| Tool | Check first | Sign in if needed |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/cli/reference/) | `codex login status` | `codex login` |
| [Antigravity CLI (AGY)](https://antigravity.google/docs/cli/reference/) | `agy login --status` | `agy login` |
| [Claude Code](https://code.claude.com/docs/en/cli-reference) | `claude auth status` | `claude auth login` |

On servers without a desktop browser, check the installed CLI’s `--help` first. If supported, use `codex login --device-auth` or `agy login --no-browser`. For Claude Code, run `claude auth login` and follow its sign-in instructions. Open only the official URL shown by the tool you started. Return any code only to the corresponding sign-in flow. Keep the terminal open until the command finishes, then repeat the status check. Never share login URLs, codes, token files or raw status output in issues.

For AGY, run `agy models` after authentication. If the list times out, check that the server itself can reach the provider's authentication and model services. A working Mac browser is insufficient. Ask your administrator about the approved outbound network or proxy. Retrying a login will not fix a blocked network connection.

### If the app can't find an installed tool

Unify Coding uses a non-interactive shell to look for executables and expects absolute paths. Shell aliases, functions, or a version manager activated only in an interactive shell may be unavailable. To check what the remote non-interactive shell can find, run this in macOS Terminal.

```sh
ssh gpu-lab 'command -v python3; command -v codex; command -v claude; command -v agy'
```

Tools you haven't installed won't print a path. The app also searches common locations such as `~/.local/bin`, `~/.npm-global/bin`, `/opt/homebrew/bin`, and `/usr/local/bin`, along with some nvm, mise, asdf, and Volta directories. If your executable lives elsewhere, add its directory to the account's non-interactive `PATH` and rescan. You can also open **Shell** in the app, activate your environment as usual, and start the CLI manually.

## 4. Start or resume a session

### Find projects from VS Code

Open a local folder in VS Code or use Remote - SSH to open a folder on `gpu-lab`. Refresh the device list in Unify Coding and open **项目目录** (Project directories). Use the device filter to distinguish projects with the same name.

- The app reads recent folders and workspace records from VS Code and VS Code Insiders on your Mac. It matches remote records by SSH alias and skips hosts missing from your current SSH configuration.
- Opening a single file in VS Code doesn't import its parent folder. For a `.code-workspace` file, the app uses the directory containing the file. You can enter other folders in a multi-root workspace manually.
- The list also includes working directories from CLI session indexes. Reading these records doesn't copy files, create folders, or sync devices. A project that has moved may still appear at its old path.

### Start a session in a project

1. Click a project row, or click **新建会话** (New session) if the directory isn't in the list.
2. Check **运行位置** (Run on) and **工作目录** (Working directory). Use an existing directory such as `~/projects/demo` or enter an absolute path. Type spaces directly, without surrounding quotes. If you switch devices, check the directory again.
3. Choose the tool and click **打开终端** (Open terminal).

### Resume a CLI session

1. In **AI 会话** (AI sessions), select the device and click **重新检测** (Rescan). Even when the filter shows **全部设备** (All devices), a rescan updates only the current device. Connect to and scan each host separately.
2. Search by path, tool, or session ID. Check that no other client is writing to the same session.
3. Click the record, verify the host and directory, and choose **终端续接** (Resume in terminal). The app starts the CLI in the original directory and passes the session ID. It sends no message on your behalf.

The CLI determines how much history it can restore. Resuming a session won't bring back the old shell process, its environment variables, or unsaved terminal output.

By default, the app returns up to 180 recent sessions per device. If a session is missing, check the original account, working directory, and the CLI's own history. Recent SQLite entries may take time to appear, and some tool versions use different index formats. If you know the session ID, you can run the corresponding resume command from section 3 in a shell on the target host.

### Manage terminals

Closing a top navigation tab hides the page. Reopen **终端** (Terminal) to switch between running terminals. Within that page, **关闭当前终端** (Close current terminal) asks for confirmation before closing the selected terminal. This may interrupt foreground processes. Standalone mode keeps up to 16 terminal tabs, including tabs whose processes have already exited.

Closing the app window quits Unify Coding. Save your work first and follow your environment's procedures for long-running jobs.

**重新连接** (Reconnect) tries to resume reading output from the same terminal. The app won't automatically resend unconfirmed input. If the SSH process has exited, sign in again and open a new terminal. Before repeating a command, check whether it already ran.

| Shortcut | Action |
| --- | --- |
| ⌘N | Start a new session |
| ⌘T | Open the Terminal page |
| ⌘K | Search projects, sessions, and devices |
| ⇧⌘G | View GPU resources |
| ⌘B | Show or hide the sidebar |
| ⌘1 through ⌘9 | Switch between top navigation tabs |
| ⌘, | Open Settings |

## 5. Monitor GPUs and select a device

1. Run `nvidia-smi` in a shell on the target Linux host to check that your account can see the GPUs. In the device details, verify that **纳入 GPU 监测** (Include in GPU monitoring) is checked. Standalone mode includes newly discovered SSH hosts by default and reads data only after you connect. Uncheck hosts you want to exclude.
2. Open **GPU 资源** (GPU resources) and check the sample time for each host. Click **全部刷新** (Refresh all) or the refresh button next to an individual host. The totals at the top include hosts that returned data successfully. Filtering the list leaves those totals unchanged.
3. Choose **按显卡** (By GPU) to filter by host, minimum free GPU memory, or **仅空闲** (Idle only). Click a GPU number for its model, utilization, and memory usage by user. Under **按用户** (By user), expand a username to see the associated hosts and GPUs. Identical usernames on different hosts may belong to different people.
4. Click **新建会话** (New session) on a GPU card. Keep the same host selected, check the `CUDA_VISIBLE_DEVICES` value in the form, and select **Shell** or your CLI. If you opened a shell from GPU 2, run `printenv CUDA_VISIBLE_DEVICES`. The expected output is `2`.

The **仅空闲** (Idle only) filter requires complete memory, utilization, and process ownership data, no compute processes, zero utilization, and zero memory in use. A dash (—) or **状态未知** (Unknown status) indicates missing data. Driver-reserved memory, process permissions, container isolation, and MIG partitions can affect the result. An idle reading applies only to the time of the sample.

**Selecting a GPU sets an environment variable for that launch only.** It doesn't lock or reserve the GPU, submit a job, start training, or change existing terminals. Shell startup files, containers, or schedulers may reset the variable. Programs may also assign different device numbers internally. On a shared cluster, obtain resources through the cluster's normal process and verify the visible devices in the environment where your job actually runs.

## 6. Troubleshooting

| Symptom | What to check |
| --- | --- |
| The build can't find the compiler or Python | Run the checks in section 1 from the repository root. Finish installing the Command Line Tools and verify that `/usr/bin/python3` can import `sqlite3`. |
| The local service won't start | Check whether another instance of the app is running and whether `/usr/bin/python3` starts. If the app reports missing resources, rebuild from a complete copy of the repository. |
| An SSH alias is missing | Check `~/.ssh/config`, the paths in `Include` directives, and read permissions on your Mac. Use a short alias that starts with a letter, digit, or underscore. Dots and hyphens are also allowed after the first character. |
| Host key verification fails | Run `ssh gpu-lab` in macOS Terminal and confirm the address and fingerprint with the administrator. The app rejects unverified host keys. |
| SSH works in Terminal but authentication fails in the app | Click **系统终端登录** (Sign in via macOS Terminal), complete authentication, and click **连接并检测** (Connect and detect). If Terminal doesn't open, check **Privacy & Security → Automation** in macOS System Settings. |
| A listed project opens with a missing-directory error | Check the host, account, and directory. In a shell on the target host, change to the directory and run `pwd` to get its current path. |
| The heatmap seems incomplete | Reset all three filters and check the selected account’s history. A session can appear in the list even if the tool has no readable user message records. For SSH hosts, check the connection and Python as described in section 1. |
| The GPU page has no data | Check that the host is connected and included in monitoring. Verify access to `python3` and `nvidia-smi` on that host. If only ownership information is missing, check whether your account can view the relevant processes. |
| The terminal shows **部分历史输出已超出缓冲区** (Some earlier output has fallen out of the buffer) | Terminal history is limited. If you need a complete log, enable logging in the tool or redirect output to a file before starting the task. |

Standalone mode works on its own. Additional graphical session or credential controls may appear for users who have installed a custom adapter and explicitly enabled compatibility mode on their Mac.
