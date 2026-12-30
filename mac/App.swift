import AppKit
import WebKit

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, NSWindowDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private let service = Process()
    private let output = Pipe()
    private var pending = Data()
    private var port: Int?
    private var workspacePorts = Set<Int>()
    private var running = 0
    private var ready = false
    private var stopping = false
    private var closeConfirmed = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        installMenus()

        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        configuration.userContentController.add(self, name: "ucAppearance")
        configuration.userContentController.add(self, name: "ucRunning")
        configuration.userContentController.add(self, name: "ucWorkspace")
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = false
        webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.uiDelegate = self

        let desired = NSSize(width: 1360, height: 870)
        let minimum = NSSize(width: 980, height: 650)
        window = NSWindow(contentRect: NSRect(origin: .zero, size: desired),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Unify Coding"
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.contentView = webView
        window.contentMinSize = minimum
        if let bounds = window.screen?.visibleFrame ?? NSScreen.main?.visibleFrame {
            let chrome = window.frame.height - window.contentLayoutRect.height
            let width = max(minimum.width, min(desired.width, bounds.width - 24))
            let height = max(minimum.height, min(desired.height, bounds.height - chrome - 24))
            window.setContentSize(NSSize(width: width, height: height))
        }
        window.center()
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(webView)
        startService()
        if #available(macOS 14, *) { NSApp.activate() }
        else { NSApp.activate(ignoringOtherApps: true) }
    }

    // Forward the user's login shell and SSH agent socket, without forwarding
    // arbitrary credentials or interpreter settings from the launching process.
    private func serviceEnvironment() -> [String: String] {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let processEnv = ProcessInfo.processInfo.environment
        let system = ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
        let tools = ["/opt/homebrew/bin", "/usr/local/bin", "\(home)/.local/bin",
                     "\(home)/.cargo/bin", "\(home)/.bun/bin", "\(home)/.npm-global/bin",
                     "\(home)/Library/pnpm", "/Applications/Codex.app/Contents/Resources"]
        let inherited = (processEnv["PATH"] ?? "").split(separator: ":").map(String.init)
        var locations: [String] = []
        for path in tools + inherited + system where path.hasPrefix("/") && !locations.contains(path) {
            locations.append(path)
        }
        var environment = [
            "HOME": home, "USER": NSUserName(), "LOGNAME": NSUserName(),
            "PATH": locations.joined(separator: ":"), "LANG": "en_US.UTF-8",
            "TMPDIR": FileManager.default.temporaryDirectory.path, "SHELL": "/bin/zsh"
        ]
        for key in ["SHELL", "SSH_AUTH_SOCK"] {
            if let value = processEnv[key], value.hasPrefix("/") {
                environment[key] = value
            }
        }
        return environment
    }

    private func startService() {
        guard let resources = Bundle.main.resourceURL,
              ["service.py", "index.html", "terminal.css", "terminal.js"].allSatisfy({
                  FileManager.default.isReadableFile(atPath: resources.appendingPathComponent($0).path)
              }) else {
            fail("应用资源不完整，请重新构建应用。")
            return
        }
        service.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        service.arguments = ["-I", "-B", "service.py"]
        service.environment = serviceEnvironment()
        service.currentDirectoryURL = resources
        service.standardInput = FileHandle.nullDevice
        service.standardOutput = output
        service.standardError = FileHandle.nullDevice
        service.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                guard let self = self, !self.stopping else { return }
                self.fail(self.ready ? "本机服务意外停止，请重新打开应用。" :
                    "本机服务启动失败。请确认 /usr/bin/python3 可用，并检查应用资源是否完整。")
            }
        }
        do {
            try service.run()
        } catch {
            fail("无法启动 /usr/bin/python3。请确认已安装 macOS 命令行工具。")
            return
        }
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let chunk = handle.availableData
            if chunk.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async { self?.receive(chunk) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in
            guard let self = self, !self.ready, !self.stopping else { return }
            self.fail("本机服务未能及时响应，请检查 Python 环境后重试。")
        }
    }

    private func receive(_ chunk: Data) {
        guard port == nil, !stopping else { return }
        pending.append(chunk.prefix(2048))
        guard let end = pending.firstIndex(of: 10) else {
            if pending.count >= 2048 { fail("本机服务返回了无效的启动信息。") }
            return
        }
        let line = String(decoding: pending.prefix(upTo: end), as: UTF8.self)
            .trimmingCharacters(in: .newlines)
        pending.removeAll(keepingCapacity: false)
        guard line.range(of: #"^http://127\.0\.0\.1:[0-9]{4,5}/#key=[a-zA-Z0-9_-]{16,1024}={0,2}$"#,
                         options: .regularExpression) != nil,
              let url = URL(string: line), let port = url.port, (1024...65535).contains(port) else {
            fail("本机服务返回的地址或临时授权码无效。")
            return
        }
        self.port = port
        // The optional workspace is served by a separate loopback process.
        // Install our visual identity without changing its signed bundle.
        guard let resource = Bundle.main.url(forResource: "workspace-brand", withExtension: "js"),
              let source = try? String(contentsOf: resource, encoding: .utf8) else {
            fail("缺少会话界面资源，请重新构建应用。")
            return
        }
        let branding = WKUserScript(
            source: source.replacingOccurrences(of: "__UC_HUB__", with: "\"http://127.0.0.1:\(port)\""),
            injectionTime: .atDocumentEnd, forMainFrameOnly: false, in: .defaultClient)
        webView.configuration.userContentController.addUserScript(branding)
        webView.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 15))
    }

    private func stopService() {
        guard !stopping else { return }
        stopping = true
        output.fileHandleForReading.readabilityHandler = nil
        if service.isRunning { service.terminate() }
    }

    private func fail(_ message: String) {
        guard !stopping else { return }
        stopService()
        let alert = NSAlert()
        alert.alertStyle = .critical
        alert.messageText = "Unify Coding 无法继续运行"
        alert.informativeText = message
        alert.addButton(withTitle: "退出")
        alert.runModal()
        NSApp.terminate(nil)
    }

    private func confirmClose() -> Bool {
        if stopping || closeConfirmed || running == 0 { return true }
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = "关闭 \(running) 个活跃终端并退出？"
        alert.informativeText = "退出会结束此窗口的交互终端，其前台命令可能中断。"
        alert.addButton(withTitle: "取消")
        alert.addButton(withTitle: "关闭并退出")
        alert.buttons[0].keyEquivalent = "\u{1b}"
        closeConfirmed = alert.runModal() == .alertSecondButtonReturn
        return closeConfirmed
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool { confirmClose() }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        confirmClose() ? .terminateNow : .terminateCancel
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) { stopService() }

    private func trusted(_ frame: WKFrameInfo) -> Bool {
        let origin = frame.securityOrigin
        return !stopping && frame.isMainFrame && origin.protocol == "http" &&
            origin.host == "127.0.0.1" && origin.port == port
    }

    // A workspace may ask for files or display a confirmation. It cannot send
    // privileged messages, register another workspace, or open a text prompt.
    private func canShowDialog(_ frame: WKFrameInfo) -> Bool {
        if frame.isMainFrame { return trusted(frame) }
        let origin = frame.securityOrigin
        return !stopping && origin.protocol == "http" && origin.host == "127.0.0.1" &&
            workspacePorts.contains(origin.port)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard trusted(message.frameInfo) else { return }
        if message.name == "ucWorkspace", let number = message.body as? NSNumber,
           let workspace = Int(exactly: number.doubleValue),
           (1024...65535).contains(workspace), workspace != port {
            workspacePorts.insert(workspace)
        } else if message.name == "ucRunning", let count = message.body as? NSNumber {
            running = max(0, count.intValue)
        } else if message.name == "ucAppearance", let style = message.body as? String {
            switch style {
            case "light": window.appearance = NSAppearance(named: .aqua)
            case "dark": window.appearance = NSAppearance(named: .darkAqua)
            default: window.appearance = nil
            }
        }
    }

    private func allowed(_ url: URL, main: Bool) -> Bool {
        guard let port = port, !stopping else { return false }
        if !main && (url.scheme == "blob" || ["about:blank", "about:srcdoc"].contains(url.absoluteString)) {
            return true
        }
        guard url.scheme == "http", url.host == "127.0.0.1", url.user == nil, url.password == nil,
              let destination = url.port, (1024...65535).contains(destination) else { return false }
        return main ? destination == port && url.path == "/" : destination != port
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let frame = action.targetFrame, let url = action.request.url,
              allowed(url, main: frame.isMainFrame) else {
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        guard let url = response.response.url, allowed(url, main: response.isForMainFrame),
              !response.isForMainFrame || (response.response as? HTTPURLResponse)?.statusCode == 200 else {
            decisionHandler(.cancel)
            if response.isForMainFrame && !ready { fail("本机服务未能提供工作区页面。") }
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        // Registrations belong to the current top-level document only.
        workspacePorts.removeAll()
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { ready = true }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if !ready { fail("无法连接本机服务，请重新打开应用。") }
    }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        if !ready { fail("工作区页面加载失败，请重新打开应用。") }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard canShowDialog(frame), window.attachedSheet == nil else { completionHandler(nil); return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = !parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { result in completionHandler(result == .OK ? panel.urls : nil) }
    }

    private func dialog(_ message: String, cancel: Bool) -> NSAlert {
        let alert = NSAlert()
        alert.messageText = "Unify Coding"
        alert.informativeText = message
        alert.addButton(withTitle: "确定")
        if cancel { alert.addButton(withTitle: "取消").keyEquivalent = "\u{1b}" }
        return alert
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        if canShowDialog(frame) { dialog(message, cancel: false).runModal() }
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        completionHandler(canShowDialog(frame) && dialog(message, cancel: true).runModal() == .alertFirstButtonReturn)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        guard trusted(frame) else { completionHandler(nil); return }
        let alert = dialog(prompt, cancel: true)
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 320, height: 24))
        field.stringValue = defaultText ?? ""
        alert.accessoryView = field
        alert.window.initialFirstResponder = field
        completionHandler(alert.runModal() == .alertFirstButtonReturn ? field.stringValue : nil)
    }

    @objc private func navigate(_ sender: NSMenuItem) {
        guard ready, NSApp.modalWindow == nil, window.attachedSheet == nil, let command = sender.representedObject as? String else { return }
        // Only menu definitions below supply command strings.
        webView.evaluateJavaScript("""
            (() => {
                const mask = document.getElementById('mask');
                if (!window.UC || !mask || !mask.hidden) return;
                \(command);
            })()
            """, completionHandler: nil)
    }

    private func installMenus() {
        let bar = NSMenu()
        func menu(_ title: String) -> NSMenu {
            let submenu = NSMenu(title: title)
            let item = NSMenuItem()
            item.submenu = submenu
            bar.addItem(item)
            return submenu
        }
        func command(_ menu: NSMenu, _ title: String, _ key: String, _ javascript: String,
                     _ flags: NSEvent.ModifierFlags = [.command]) {
            let item = menu.addItem(withTitle: title, action: #selector(navigate(_:)), keyEquivalent: key)
            item.target = self
            item.representedObject = javascript
            item.keyEquivalentModifierMask = flags
        }

        let application = menu("Unify Coding")
        application.addItem(withTitle: "关于 Unify Coding",
                            action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        application.addItem(.separator())
        command(application, "设置…", ",", "UC.go('settings')")
        application.addItem(.separator())
        application.addItem(withTitle: "隐藏 Unify Coding", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let hide = application.addItem(withTitle: "隐藏其他", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
        hide.keyEquivalentModifierMask = [.command, .option]
        application.addItem(withTitle: "全部显示", action: #selector(NSApplication.unhideAllApplications(_:)), keyEquivalent: "")
        application.addItem(.separator())
        application.addItem(withTitle: "退出 Unify Coding", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")

        let file = menu("文件")
        command(file, "新建会话", "n", "UC.newChat()")
        command(file, "打开终端", "t", "UC.go('terminal')")
        file.addItem(.separator())
        file.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")

        let edit = menu("编辑")
        edit.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        edit.addItem(.separator())
        command(edit, "搜索…", "k", "UC.actions.search()")

        let view = menu("显示")
        command(view, "切换侧边栏", "b", "document.querySelector('[data-uc=collapse]')?.click()")
        command(view, "显卡监控", "g", "UC.go('gpu')", [.command, .shift])
        view.addItem(.separator())
        for index in 0..<9 {
            command(view, "切换到标签页 \(index + 1)", String(index + 1),
                    "if (UC.S.tabs[\(index)]) UC.tab(UC.S.tabs[\(index)])")
        }
        view.addItem(.separator())
        let fullScreen = view.addItem(withTitle: "进入全屏幕", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        fullScreen.keyEquivalentModifierMask = [.command, .control]

        let windows = menu("窗口")
        windows.addItem(withTitle: "最小化", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windows.addItem(withTitle: "缩放", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        NSApp.windowsMenu = windows
        NSApp.mainMenu = bar
    }
}

@main
@MainActor
struct UnifyCodingApp {
    static func main() {
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.setActivationPolicy(.regular)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
