**[English](design.en.md)** | [简体中文](design.md)

# Unify Coding architecture and data flow

This document follows a request from the Mac window to a local or remote process in standalone mode. It also explains what data crosses the SSH connection and what the app retains. For installation and instructions, see the [user guide](usage.en.md).

Three objects have separate lifetimes. A **project** pairs a device with a directory. An **AI session** is a conversation that a command-line tool (CLI) maintains under an account on that device. A **terminal** is a process and a pseudoterminal (PTY) that Unify Coding manages while the app is running. One project can have many sessions. After a terminal exits, the corresponding CLI can still reopen a session from its history.

## 1. Processes and components

```mermaid
flowchart TD
    A["macOS window · AppKit"] -->|Starts| B["Local Python service"]
    A --> W["WKWebView · UI and xterm.js"]
    W <-->|Loopback HTTP /rpc| B
    B --> C["Standalone Connector"]
    C --> D["Devices, projects and local session indexes"]
    C --> E["Environment checks and SSH login"]
    C --> F["Interactive terminal · PTY"]
    F --> L["Local shell or CLI"]
    E --> S["macOS OpenSSH"]
    F --> S
    S --> R["Remote shell or CLI"]
    S --> P["Read-only Python scripts for sessions, daily counts and GPU snapshots"]
```

| Source | Responsibility |
| --- | --- |
| [mac/App.swift](../mac/App.swift) | Manages the window, menus, WebKit navigation, service startup and quit confirmation. |
| [scripts/render.py](../scripts/render.py) and [ui/](../ui/) | Assemble the page and provide the device, project, session, GPU and terminal views. |
| [app/service.py](../app/service.py) | Serves the page and static assets, validates RPC requests and dispatches operations. |
| [app/standalone.py](../app/standalone.py) | Manages device inventory, preferences, cached tool paths, terminals and remote queries. |
| [app/discover.py](../app/discover.py) | Discovers SSH aliases and VS Code directories on the Mac. Reads CLI indexes on the device that holds the sessions. |
| [app/activity.py](../app/activity.py) | Counts user messages by calendar day, tool and working directory. Validates aggregate results from SSH hosts. |
| [app/native.py](../app/native.py) | Invokes OpenSSH, locates executables and prepares arguments for local and remote processes. |
| [app/pty_session.py](../app/pty_session.py) | Sets up a controlling terminal and handles byte streams, resizing and child process shutdown. |
| [app/gpu.py](../app/gpu.py) | Queries NVIDIA GPUs on Linux and groups compute processes by account. |

The [build script](../build.sh) assembles the HTML, JavaScript, CSS and icon, then packages the Python modules and xterm.js assets. It compiles the Swift executable for arm64 and x86_64 and combines the two builds into a universal binary. The script applies an ad hoc signature and checks the signature, architectures and bundled resources. At runtime the app uses the Mac's `/usr/bin/python3`. The bundle contains no Python interpreter.

## 2. From the window to the local service

1. Swift starts `/usr/bin/python3 -I -B service.py` in the bundle's resources directory. It sets the home directory, account, search path and a small set of other environment variables. It can inherit the login shell and SSH agent socket. Variables exported in a terminal that launches the app may be absent from the service environment.
2. The Python service binds to a randomly assigned port on `127.0.0.1`. It passes the entry URL and a random key for this launch to Swift through a pipe on standard output. Swift validates the URL and loads it in a `WKWebView` with a nonpersistent data store.
3. The page reads the key from the URL fragment and immediately removes the fragment. For each operation it sends JSON in a same-origin `POST /rpc` request with the key in the `X-Unify` header. The service checks the key, `Host`, `Origin` and content type. It accepts request bodies up to 1 MiB.
4. Swift restricts main-frame navigation to the service's entry point. The page sends appearance changes and the active terminal count through WebKit messages. Swift verifies that the messages came from the trusted main frame.

The service takes an exclusive lock on `~/Library/Application Support/Unify Coding/desktop.lock` so that only one instance runs per account. On termination or a change of parent process, it closes the listener and cleans up its terminals and connections.

**Treat the launch key as sensitive.** The RPC interface can start processes and send terminal input. Keep startup output, request headers and debug traces containing the key private. Loopback binding and request checks limit access, but another program running with the same user's privileges may still access sensitive data.

## 3. How devices, directories and sessions fit together

### Discovering devices and projects

`inventory` reads `~/.ssh/config` on the Mac. It lists literal `Host` names in file order, skips wildcard and negated patterns, and removes duplicates without regard to case. Relative `Include` paths resolve from `~/.ssh`. The parser supports `~/` and filename patterns, tracks visited files and limits recursion depth and file count. It skips includes inside `Match` blocks and never runs `Match exec` during discovery. When connecting, OpenSSH evaluates the configuration under its own rules. Use only SSH configuration you trust.

The same operation reads recent folders and workspaces from VS Code and VS Code Insiders on the Mac. It checks `User/globalStorage/state.vscdb`, `User/globalStorage/storage.json` and `User/workspaceStorage/*/workspace.json`. The local device has the alias `@local`. For remote directories, the SSH authority in a `vscode-remote` URI or the record's `remoteAuthority` must match a discovered alias. Reading this history does not open a connection to each host to verify the paths.

The UI combines these folders with working directories from CLI sessions. It deduplicates projects by device and path, so identical paths on different devices remain separate projects. Refreshing the inventory clears cached tool paths while keeping existing terminals and shared SSH connections open. If an alias now points to a different machine, close any terminals and connections using its previous destination before reconnecting.

### Inspecting tools and sessions

`inspect` runs a noninteractive `/bin/sh` on the target to identify the operating system and locate Python, `codex`, `claude` and `agy`. The check accepts absolute paths to executable files. It neither sends a model request nor tests the CLI account's permissions.

For local sessions, the service calls `discover.sessions()` directly. If the remote device has Python, the service pipes the bundled `discover.py` source over SSH to the detected interpreter using `python3 -I -B -`. It reads the last line of output as JSON. This requires no resident service or preinstalled script on the target. If Python is missing, inspection can still return CLI paths with an empty session list.

| Tool | Session discovery |
| --- | --- |
| Codex | Reads the `threads` table in `~/.codex/state_*.sqlite` and excludes archived rows when the archive flag exists. If no usable schema is available, it checks the first record of dated `rollout-*.jsonl` files under `~/.codex/sessions/` for `session_meta`. |
| Claude Code | Reads `~/.claude/sessions/*.json` and `~/.claude/projects/*/sessions-index.json`. For unindexed JSONL files named after a UUID, it checks up to eight initial lines for a matching top-level session ID and working directory. |
| AGY | Reads the `conversation_summaries` table in `~/.gemini/antigravity-cli/conversation_summaries.db`. It selects the first entry in `workspace_uris` that resolves to a local directory on the target device. |

Fallback reads consume at most 256 KiB per JSONL file. Indexes and file headers can contain prompts or messages, so parsing happens on the device that stores the files. Discovery returns only the tool name, normalized UUID, absolute working directory and Unix update time in seconds. It keeps the latest record for each tool and UUID, sorts by most recent update and returns up to 180 sessions per device by default. The UI can build a title from the directory name and the first characters of the ID.

The Mac checks remote results again before displaying them. It drops malformed session records individually. It rejects a malformed GPU snapshot as a whole, since dropping a single owner record could make a busy device appear idle.

SQLite reads use `mode=ro&immutable=1` to avoid creating journals or locks. Changes still in the write-ahead log may take time to appear. Corrupt files, changes to index formats, read limits and permissions can also leave gaps. Use this list to reopen sessions. Keep separate backups if you need a complete history.

### Counting daily activity

The dashboard requests `activity` separately for each device. The Mac supplies the local midnight boundaries for the last 365 days, including today, so an event falls on the same day even if the server uses another time zone. The dashboard applies device, tool and date filters before adding up messages and counting distinct active dates.

The reader scans Codex and Claude Code JSONL transcripts for user events and reads AGY step metadata from SQLite. These records may include messages sent from other clients under the same account. The reader skips recognizable tool results, assistant replies and generated context. It never counts terminal keystrokes.

The reader budgets about five seconds per device and up to 128 MiB of JSONL data, with a 12 MiB limit per transcript. Large files contribute their newest records. Record limits and pending SQLite writes can also leave gaps. A session can appear in the recent list even when its messages are missing from the chart.

In standalone mode a remote scan requires a successful inspection, Python 3 and an active SSH connection managed by the app. Refreshing the chart cannot initiate a new login. The service runs the reader on that host and validates the returned dates, tools, directories, counts and partial-data flag. The activity request leaves message bodies on the host. In compatibility mode, remote counts come only from the limited graphical session cache already on the Mac. Both modes use the local CLI reader for this Mac.

## 4. SSH authentication and process launch

Standalone mode uses `/usr/bin/ssh` with the Mac's existing account and host trust configuration. It requires strict host key checks and disables agent, X11 and port forwarding. The local SSH agent can still authenticate the connection. For a new host, verify its fingerprint in Terminal before connecting from the app. The app never accepts an unknown key automatically.

`login` first checks for a shared SSH connection that this instance owns. It then tries noninteractive authentication. If authentication fails, the app can open Terminal through AppleScript so that OpenSSH handles interactive prompts directly. The control socket lives in a private temporary directory. The shared connection can stay open for about five idle minutes. On exit, the service asks OpenSSH to close the connections it manages.

| Operation | What runs on the target |
| --- | --- |
| `shell` | The account's login shell. |
| `launch` | The detected CLI executable. To resume a conversation, the app appends `resume UUID` for Codex, `--resume UUID` for Claude Code or `--conversation UUID` for AGY. |
| `gpu` | The read-only `gpu.py` script on a remote Linux device included in GPU monitoring. |

The service validates the alias, tool, working directory and optional session UUID. Directories must start with `/` or `~/`. For a local process, the service checks that the directory is accessible. For a remote terminal, it uses `ssh -tt` and passes the directory, optional GPU index and executable as arguments to a fixed shell script. The script changes directories before starting the command. Only a new remote session can specify a GPU index. Resume requests cannot override it.

These checks apply to the launch request. Once running, a shell or CLI has the target account's permissions to access files, execute programs and use the network. Selecting a working directory does not confine the process to that directory.

## 5. Terminal input, output and shutdown

`Terminal` calls `openpty()` to create a PTY pair. The child starts a separate session, acquires the controlling terminal and runs a local command or SSH client. The app keeps up to 16 terminal objects, including finished tabs that remain open. Each has a random ID that routes reads, input, resize requests and close requests.

- **Output.** A background thread keeps the most recent 1 MiB per terminal in memory. The page polls with an absolute byte offset, receives up to 64 KiB at a time as Base64 in JSON and passes the decoded bytes to xterm.js. If the requested offset has fallen out of the buffer, the UI marks the gap and resumes at the oldest available byte.
- **Input.** Each terminal queues keystrokes, pasted text and resize events in order. After a connection error, the UI discards unconfirmed input from the previous queue. Reconnecting resumes reads from the existing terminal. It cannot recreate an exited process.
- **Shutdown.** Closing a terminal removes its ID, closes the PTY and cleans up the child process. Quitting the app also closes the remaining terminals and shared SSH connections. Detached processes and jobs submitted to a scheduler may continue running. Check their status on the target device.

## 6. Interpreting GPU snapshots

The remote script runs `nvidia-smi` twice. The first query collects each GPU's index, UUID, model, memory figures and utilization. The second collects GPU identifiers, process IDs and memory usage for compute processes. The script resolves account names from the UID of each `/proc/<pid>` directory, matches processes to GPUs by UUID and aggregates process counts and memory per GPU and account. It skips process command lines and environment variables.

The snapshot includes the remote account, sample time, notices, device metrics and account totals. Raw process IDs and GPU UUIDs stay on the target. The UI converts MiB to GiB. The user view groups identical account names across hosts, even when the accounts belong to different people. Device totals and per-account totals can differ because the driver uses memory and some processes cannot be attributed.

Processes can exit between queries. Permissions, missing values, duplicate records or unmapped GPU partitions can also leave ownership uncertain. The UI shows the available metrics and marks missing data as unknown. The idle filter requires complete metrics, known ownership, no compute processes, zero utilization and zero used memory. Newly discovered SSH devices are included in monitoring by default. Opening or refreshing the GPU page queries only connected devices with monitoring enabled in standalone mode.

Starting a session from a GPU card sets `CUDA_VISIBLE_DEVICES` for the new process. It does not verify allocation rights, reserve a GPU or request a quota from a scheduler. Available memory can change between the sample and the start of a job.

## 7. Data and privacy boundaries

| Data | Where it goes and how long it stays |
| --- | --- |
| Preferences | The Mac stores the appearance mode, palette, dashboard layout, default device ID and devices excluded from monitoring in `~/Library/Application Support/Unify Coding/preferences.json`. Updates replace the file using a temporary file in the same directory. |
| SSH configuration and credentials | The app reads existing aliases and leaves the SSH configuration unchanged. OpenSSH handles host trust and authentication. Standalone mode has no password storage interface. |
| Projects and sessions | The current workspace displays aliases, directories, tool paths and session metadata. Each CLI continues to maintain its own indexes on the device where it runs. |
| Activity | Daily counts can reveal work patterns, project names and paths. Review the dashboard and any open day details before sharing screenshots. |
| GPU snapshots | Device metrics and account names can reveal activity by other users on a shared host. Review device and account names before sharing a screenshot. |
| Terminal content | Input and output pass through the local service. SSH carries remote traffic. Displayed output enters terminal buffers. Shell history, CLI logs and model requests follow the settings of the respective tools. |

Session discovery returns selected metadata. An interactive terminal displays the program's actual output. Once a CLI starts, it may send prompts, code or other content to its configured service. Before sharing diagnostic material, remove launch keys, tokens, account names, host addresses, project paths and sensitive terminal output.

These boundaries describe standalone mode. If you explicitly enable compatibility mode for a separately installed adapter, review how that adapter handles the data used by its additional features.
