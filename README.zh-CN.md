[English](README.md) | **[简体中文](README.zh-CN.md)**

<div align="center">
  <img src="docs/icon.png" width="104" height="104" alt="Unify Coding">
  <h1>Unify Coding</h1>
  <p><strong>在同一个 Mac 窗口里，找到项目、接回 AI 会话、选择可用的 GPU。</strong></p>
  <p>macOS 13+ · Apple Silicon &amp; Intel · v1.1.1 · MIT</p>
  <p><a href="docs/usage.md">安装与使用</a>　·　<a href="docs/design.md">架构与数据流</a>　·　<a href="LICENSE">许可证</a></p>
</div>

![工作台上方显示每日消息热力图，下方是最近会话、常用项目、GPU 资源与当前设备](docs/workspace.png)

准备在服务器上继续昨天的工作时，先按 **⌘K** 搜索项目。选择原来的主机和目录，打开 Codex、Claude Code、AGY 或 Shell。需要显卡时，用 **⇧⌘G** 查看各台主机的可用显存和用户占用，从选中的卡启动一个终端。

本机和远程工具沿用各自的账号与环境。只想在这台 Mac 上工作，也可以直接打开本地终端。

**1.1 新增**　「工作台」上的活跃度热力图支持按设备、工具和时间范围筛选。点一天，查看当天涉及的项目。图中只统计可读取的用户消息，历史缺失会导致漏计，消息量不能衡量工时。点右上角「外观与布局」，可切换蓝色配色和工作台布局。

**1.1.1 修复**　兼容模式下，内嵌会话侧栏现已显示 Unify Coding 的图标和名称。切换会话后，页面标题也会保留 Unify Coding 名称。可选的 AgentDeck 兼容组件仍需单独安装。

## 快速开始

从仓库右侧 **Releases → Unify Coding 1.1.1** 获取 `Unify-Coding-1.1.1-macOS.zip`，或按下方步骤自行构建。预编译包包含 Apple Silicon 和 Intel 两种架构，已在 Apple Silicon 验证。若 macOS 无法验证下载的程序，建议使用源码构建。

**从旧版升级**　先保存工作，确认终端里的任务可以安全中断，再退出应用。解压下载的文件，替换「应用程序」中的 `Unify Coding.app`，重新打开即可沿用已有偏好设置。

1. 准备 macOS 13 或更高版本、Xcode 命令行工具和系统路径 `/usr/bin/python3`（3.9+）。首次安装命令行工具可运行 `xcode-select --install`。
2. 在 GitHub 页面点 **Code → Download ZIP**，解压后在包含 `build.sh` 的目录打开终端。也可用 **Code → HTTPS** 复制地址后执行 `git clone`。
3. 执行下面两行，完成构建并打开应用。脚本使用本机工具，前端依赖已随源码提供。

```sh
./build.sh
open "build/Unify Coding.app"
```

需要常驻使用时，退出应用后，把 `build/Unify Coding.app` 拖入「应用程序」。构建脚本使用本地临时签名，项目未提供 Apple 公证的安装包。

**第一次试用**　点「打开终端」，选择「这台 Mac」和 Shell，将目录填为 `~/`，运行 `pwd`。使用 AI 工具前，请在目标设备上安装并登录需要的 CLI。详见 [Codex](https://developers.openai.com/codex/cli/)、[Claude Code](https://code.claude.com/docs/en/quickstart) 和 [Antigravity CLI](https://antigravity.google/docs/cli/overview) 的官方说明。

## 首次使用 AI 工具前

> [!IMPORTANT]
> **要在哪台机器上运行 AI 工具，就先在那台机器的实际账号下完成认证。** SSH 登录只负责进入服务器。在 Mac 上登录过的工具不会自动在服务器上登录。换服务器或换账号后，先检查要用的 CLI。只需配置你使用的工具，已有可用的团队认证配置可继续沿用。

连上服务器后，打开「交互终端 → Shell」，运行 `hostname` 和 `whoami` 确认主机与账号。先检查登录状态，确实需要登录时再按照工具提示完成授权。

| 工具 | 先检查状态 | 需要时登录 |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/cli/reference/) | `codex login status` | `codex login` |
| [Antigravity CLI (AGY)](https://antigravity.google/docs/cli/reference/) | `agy login --status` | `agy login` |
| [Claude Code](https://code.claude.com/docs/en/cli-reference) | `claude auth status` | `claude auth login` |

没有桌面浏览器的服务器可参考[远程登录步骤](docs/usage.md)。认证成功后，具体模型能否使用还取决于账号权限与服务器网络。

## 接入第一台服务器

在 Mac 的 `~/.ssh/config` 中添加以下示例，替换地址和用户名。已经有可用的 SSH 别名时，可以沿用原配置。

```sshconfig
Host gpu-lab
    HostName gpu.example.org
    User researcher
    Port 22
```

1. 在 Mac 系统终端运行 `ssh gpu-lab`，首次连接请与管理员核对主机指纹。成功登录后用 `hostname` 和 `whoami` 确认环境，再输入 `exit` 返回 Mac。
2. 点应用右上角的刷新按钮，展开侧栏「我的设备」，选择 **gpu-lab → 连接并检测**。若需要密码，先点「系统终端登录」，在系统终端内完成认证，再回到应用检测。
3. 在「项目目录」选择从 VS Code 读取的文件夹，或点「新建会话」，填写远端已存在的目录，选择工具并打开终端。
4. 要续接历史，在「AI 会话」中按设备筛选，点「重新检测」，选择一条记录并确认「终端续接」。请避免多个客户端同时写入同一会话。

| 想做的事 | 从这里开始 |
| --- | --- |
| 选择工作目录 | 「项目目录」合并 VS Code 最近目录与可读的 CLI 记录。远程目录按 SSH 别名匹配。 |
| 使用自己的模型和账号 | 在目标设备的 CLI 中登录、选择模型和权限。应用按工具及会话 ID 启动对应进程。 |
| 在多个任务间切换 | 「终端」保留多个交互进程。收起顶部标签后可重新打开。退出应用前请妥善处理前台任务。 |
| 修改默认主机和配色 | 在「设置」选择启动设备，在「外观与布局」选择浅色、深色或跟随系统，并切换配色。 |

[分步教程、CLI 调用参数与排障](docs/usage.md) · [实现原理和隐私边界](docs/design.md)

## 多机 GPU 视图

![深色 GPU 视图，按主机列出各卡显存、使用率和占用账号](docs/gpu.png)

远端 Linux 主机需要 Python 3 与 `nvidia-smi`。连接后，可按显卡或用户查看快照，筛选可用显存和空闲状态。读不到的进程归属会标记为未知。截图中的设备、项目、账号与数据均为虚构示例。

从某张卡点击新建会话，会为该终端设置 `CUDA_VISIBLE_DEVICES`。这一步不会锁卡或提交作业。共享设备请遵守所在集群的分配规则。

## 运行方式与隐私

- **桌面端**使用 Swift、AppKit 和 WKWebView。Python 标准库服务监听本机回环地址，按启动生成授权码。终端使用 xterm.js 和 PTY。
- **独立模式**直接调用系统 OpenSSH。SSH 配置、VS Code 工作区和 AI 登录信息留在原设备。应用按需读取目录和会话元数据。活跃度统计在历史记录所在设备上完成，返回按日期、工具和目录汇总的消息数。CLI 可能把输入和项目内容发送给它配置的服务。
- **可选兼容模式**仅供已在本机配置并信任特定适配器的用户使用。图形会话和钥匙串管理依赖外部组件，普通安装默认使用独立模式。仓库未附带该组件、账号、密码、个人配置或会话数据库。
- **开发验证**可在项目根目录运行 `/usr/bin/python3 -B -m unittest discover -s tests`。测试使用隔离目录和模拟数据，不需要 SSH 服务器、GPU 或模型额度。

## 设计参考与许可

项目的远程会话工作流受到 [Kagura-0001/AgentDeck](https://github.com/Kagura-0001/AgentDeck) 启发。Unify Coding 的桌面界面和独立运行模块由本项目实现。兼容代码只对接用户另行安装的应用，仓库不分发 AgentDeck 的源代码或程序。

原创代码按 [MIT](LICENSE) 授权，署名为 **Unify Coding contributors**。Lucide、Feather 和 xterm.js 的许可见 [第三方声明](THIRD-PARTY-NOTICES.txt)。各工具的名称与商标归其各自所有者。
