import AppKit
import WebKit

final class WorkspaceWebView: WKWebView {
    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        super.willOpenMenu(menu, with: event)
        // Keep editing and selection commands, even in an embedded workspace.
        for item in menu.items where item.tag == WebMenuItemTagOpenFrameInNewWindow {
            menu.removeItem(item)
        }
        if menu.items.allSatisfy({ $0.isSeparatorItem || $0.isHidden }) { menu.removeAllItems() }
    }
}

// Draw navigation glyphs independently of AppKit's toolbar button cell. This
// keeps them visible without opting into the system's shared glass background.
final class NavigationButton: NSButton {
    var navigationIcon = "sidebar"
    var filled = false { didSet { needsDisplay = true } }
    var darkTheme = false { didSet { needsDisplay = true } }
    override var intrinsicContentSize: NSSize { NSSize(width: 32, height: 32) }
    override func draw(_ dirtyRect: NSRect) {
        // Match the product's theme, which may differ from macOS appearance.
        let rgb = darkTheme ? (isEnabled ? 0xABABA7 : 0x5A5A57) : (isEnabled ? 0x55554F : 0xB2B1AC)
        let color = NSColor(srgbRed: CGFloat((rgb >> 16) & 255) / 255,
                            green: CGFloat((rgb >> 8) & 255) / 255,
                            blue: CGFloat(rgb & 255) / 255, alpha: 1)
        color.setStroke()
        let path = NSBezierPath()
        path.lineWidth = 1.6
        path.lineCapStyle = .round
        path.lineJoinStyle = .round
        let x = bounds.midX, y = bounds.midY
        if navigationIcon == "sidebar" {
            path.appendRoundedRect(NSRect(x: x - 8, y: y - 6.5, width: 16, height: 13), xRadius: 2, yRadius: 2)
            path.move(to: NSPoint(x: x - 2.5, y: y - 6.5))
            path.line(to: NSPoint(x: x - 2.5, y: y + 6.5))
        } else if navigationIcon == "browser" {
            path.appendOval(in: NSRect(x: x - 7.5, y: y - 7.5, width: 15, height: 15))
            if filled {
                color.setFill()
                NSBezierPath(ovalIn: NSRect(x: x - 3, y: y - 3, width: 6, height: 6)).fill()
            } else {
                path.appendOval(in: NSRect(x: x - 3, y: y - 3, width: 6, height: 6))
            }
        } else {
            let direction: CGFloat = navigationIcon == "back" ? -1 : 1
            path.move(to: NSPoint(x: x - direction * 2.5, y: y - 5.5))
            path.line(to: NSPoint(x: x + direction * 3, y: y))
            path.line(to: NSPoint(x: x - direction * 2.5, y: y + 5.5))
        }
        path.stroke()
    }
    override var isEnabled: Bool { didSet { needsDisplay = true } }
}

// The web view fills the full-height title bar, so its empty strip would swallow
// clicks. This transparent strip sits over that band and hands them to macOS:
// drag moves the window, double-click follows the system's title-bar setting.
// Toolbar items and traffic lights live above the content view and still win.
final class WindowDragStrip: NSView {
    override var mouseDownCanMoveWindow: Bool { true }
    override func mouseDown(with event: NSEvent) {
        guard let window else { return }
        if event.clickCount == 2 {
            switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") ?? "Maximize" {
            case "Minimize": window.performMiniaturize(nil)
            case "None": break
            default: window.performZoom(nil)
            }
            return
        }
        window.performDrag(with: event)
    }
}

// DOM wheel events lose AppKit's finger and momentum phases. Forward only
// boundaries to the current workspace, leaving the original event untouched.
final class WorkspaceWindow: NSWindow {
    weak var workspace: WKWebView?
    private var phased = false

    override func sendEvent(_ event: NSEvent) {
        if event.type == .scrollWheel {
            if event.phase.contains(.began) {
                phased = true
                signalScroll("begin")
            } else if event.phase.contains(.ended) || event.phase.contains(.cancelled) {
                signalScroll("end")
            } else if phased && event.phase.isEmpty && event.momentumPhase.isEmpty &&
                        (event.scrollingDeltaX != 0 || event.scrollingDeltaY != 0) {
                phased = false
                signalScroll("discrete")
            }
        }
        super.sendEvent(event)
    }

    private func signalScroll(_ phase: String) {
        workspace?.evaluateJavaScript("""
            (document.querySelector('iframe.app-frame:not([inert])')?.contentWindow || window)
              .dispatchEvent(new CustomEvent('kuplo:scroll-phase', {detail:'\(phase)'}))
            """)
    }
}

// The existing interface runs unchanged. This host owns the local service,
// native window, external links, and application lifetime.
@main
final class Kuplo: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, NSToolbarDelegate, WKScriptMessageHandler {
    private var window: WorkspaceWindow!
    private var web: WKWebView!
    private let dragStrip = WindowDragStrip()
    private var status: NSStatusItem!
    private var service: Process?
    private var log: FileHandle?
    private var timer: Timer?
    private var origin: URL?
    private var navigationItems: [String: NSToolbarItem] = [:]
    private var sidebarMenuItem: NSMenuItem?
    private var quitting = false
    private var presentingBrowser = false
    private var presentAfterFullScreen = false
    private var browserWindowExists = false
    private var browserWindowMinimized = false
    private var browserPresented = false
    private var hostFrameBeforeBrowser: NSRect?
    private var hostMinSizeBeforeBrowser: NSSize?
    private var browserStateTimer: Timer?
    private var browserStateRefreshing = false
    private let token = UUID().uuidString + UUID().uuidString
    private let isDev = (Bundle.main.bundleIdentifier ?? "").hasSuffix(".dev")
    private let appName = (Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String) ?? "Kuplo"
    private let home: URL = {
        let suffix = (Bundle.main.bundleIdentifier ?? "").hasSuffix(".dev") ? "/.KuploDev" : "/.Kuplo"
        return URL(fileURLWithPath: ProcessInfo.processInfo.environment["KUPLO_HOME"] ?? NSHomeDirectory() + suffix, isDirectory: true)
    }()

    static func main() {
        let app = NSApplication.shared
        let delegate = Kuplo()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
        withExtendedLifetime(delegate) {}
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let existing = NSRunningApplication.runningApplications(withBundleIdentifier: Bundle.main.bundleIdentifier ?? "com.kuplo.desktop").first { $0.processIdentifier != ProcessInfo.processInfo.processIdentifier }
        if let existing { existing.activate(options: []); NSApp.terminate(nil); return }
        // Dev keeps its bundle identifier across local builds. Bypass the Dock's
        // cached artwork when the installed icon changes without a version bump.
        if isDev, let url = Bundle.main.url(forResource: "AppIcon", withExtension: "icns"),
           let icon = NSImage(contentsOf: url) {
            NSApp.applicationIconImage = icon
        }
        makeMenus()
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.add(self, name: "kuploNavigation")
        configuration.userContentController.add(self, name: "kuploBrowser")
        configuration.userContentController.addUserScript(WKUserScript(
            source: "if (window.top === window) document.documentElement.classList.add('kuplo-desktop');",
            injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WorkspaceWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        // Iframe loads are not app navigation; the toolbar uses committed views.
        web.allowsBackForwardNavigationGestures = false
        window = WorkspaceWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 860), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.workspace = web
        window.title = appName
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.titlebarSeparatorStyle = .none
        window.tabbingMode = .disallowed
        window.minSize = NSSize(width: 900, height: 640)
        // A plain container keeps the web view full-size with the drag strip on top.
        let content = NSView(frame: window.contentLayoutRect)
        web.frame = content.bounds
        web.autoresizingMask = [.width, .height]
        content.addSubview(web)
        dragStrip.autoresizingMask = [.width, .minYMargin]
        content.addSubview(dragStrip)
        window.contentView = content
        window.toolbarStyle = .unifiedCompact
        let toolbar = NSToolbar(identifier: "Kuplo.navigation")
        toolbar.delegate = self
        toolbar.displayMode = .iconOnly
        toolbar.allowsUserCustomization = false
        toolbar.isVisible = true
        window.toolbar = toolbar
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.setFrameAutosaveName("Kuplo.main")
        if !frameIsUsable(window.frame), let screen = NSScreen.main ?? NSScreen.screens.first {
            window.setFrame(centered(window.frame.size, on: screen), display: false)
        }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        showLoading()
        startService()
    }

    func toolbarDefaultItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] {
        [NSToolbarItem.Identifier("sidebar"), NSToolbarItem.Identifier("back"), NSToolbarItem.Identifier("forward"), .flexibleSpace, NSToolbarItem.Identifier("browser")]
    }
    func toolbarAllowedItemIdentifiers(_ toolbar: NSToolbar) -> [NSToolbarItem.Identifier] { toolbarDefaultItemIdentifiers(toolbar) }
    func toolbar(_ toolbar: NSToolbar, itemForItemIdentifier identifier: NSToolbarItem.Identifier, willBeInsertedIntoToolbar flag: Bool) -> NSToolbarItem? {
        let names = ["sidebar":"收起侧栏", "back":"后退", "forward":"前进", "browser":"打开工作浏览器"]
        guard let label = names[identifier.rawValue] else { return nil }
        let item = NSToolbarItem(itemIdentifier: identifier)
        // Custom borderless buttons keep macOS from grouping these icons in a
        // shared glass capsule. The native toolbar still owns their placement.
        let button = NavigationButton(frame: NSRect(x: 0, y: 0, width: 32, height: 32))
        button.navigationIcon = identifier.rawValue
        button.target = self
        button.action = #selector(navigateFromToolbar(_:))
        button.identifier = NSUserInterfaceItemIdentifier(identifier.rawValue)
        button.setAccessibilityLabel(label)
        button.toolTip = label
        button.isBordered = false
        button.bezelStyle = .regularSquare
        button.contentTintColor = .secondaryLabelColor
        button.imagePosition = .imageOnly
        button.frame.size = NSSize(width: 32, height: 32)
        item.view = button
        item.isBordered = false
        item.label = label; item.toolTip = label; item.autovalidates = false
        item.isEnabled = identifier.rawValue == "browser"
        item.target = self; item.action = #selector(navigateFromToolbar(_:))
        navigationItems[identifier.rawValue] = item
        return item
    }
    @objc private func toggleSidebar() {
        web.evaluateJavaScript("window.creatoropsToggleSidebar?.()")
    }
    @objc private func navigateFromToolbar(_ sender: Any) {
        let action = (sender as? NSButton)?.identifier?.rawValue ?? (sender as? NSToolbarItem)?.itemIdentifier.rawValue
        let code: String
        switch action {
        case "browser": toggleBrowserWindow(); return
        case "sidebar": code = "window.creatoropsToggleSidebar?.()"
        case "back": code = "window.creatoropsShell?.back()"
        case "forward": code = "window.creatoropsShell?.forward()"
        default: return
        }
        web.evaluateJavaScript(code)
    }
    private func frameIsUsable(_ frame: NSRect) -> Bool {
        let area = frame.width * frame.height
        guard area > 1, !NSScreen.screens.isEmpty else { return false }
        let visible = NSScreen.screens.reduce(0.0) { sum, screen in
            let inter = screen.visibleFrame.intersection(frame)
            if inter.isNull || inter.isEmpty { return sum }
            return sum + inter.width * inter.height
        }
        return visible / area >= 0.5
    }

    private func centered(_ size: NSSize, on screen: NSScreen) -> NSRect {
        let visible = screen.visibleFrame
        let width = min(size.width, visible.width)
        let height = min(size.height, visible.height)
        return NSRect(x: visible.midX - width / 2, y: visible.midY - height / 2, width: width, height: height)
    }

    private func startBrowserWindowTracking() {
        browserStateTimer?.invalidate()
        browserStateTimer = Timer.scheduledTimer(withTimeInterval: 4, repeats: true) { [weak self] _ in
            self?.refreshBrowserWindow()
        }
        browserStateTimer?.tolerance = 0.8
        refreshBrowserWindow()
    }

    private func refreshBrowserWindow() {
        guard !presentingBrowser, !browserStateRefreshing, let origin else { return }
        browserStateRefreshing = true
        var request = URLRequest(url: origin.appendingPathComponent("api/browser/window"))
        request.timeoutInterval = 6
        request.setValue("Basic " + Data((":" + token).utf8).base64EncodedString(), forHTTPHeaderField: "Authorization")
        URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            DispatchQueue.main.async { self?.browserStateRefreshing = false }
            guard error == nil, (response as? HTTPURLResponse)?.statusCode == 200,
                  let data, let result = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                  result["ok"] as? Bool == true, let exists = result["exists"] as? Bool else { return }
            let minimized = result["minimized"] as? Bool ?? false
            DispatchQueue.main.async { self?.applyBrowserWindow(exists: exists, minimized: minimized) }
        }.resume()
    }

    private func applyBrowserWindow(exists: Bool, minimized: Bool) {
        browserWindowExists = exists
        browserWindowMinimized = minimized
        guard let item = navigationItems["browser"] else { return }
        (item.view as? NavigationButton)?.filled = exists && !minimized
        let label = exists && !minimized ? "最小化工作浏览器" : "打开工作浏览器"
        item.label = label
        item.toolTip = label
        (item.view as? NSButton)?.setAccessibilityLabel(label)
    }

    private func toggleBrowserWindow() {
        if browserWindowExists && !browserWindowMinimized {
            minimizeBrowser()
        } else {
            presentBrowser()
        }
    }

    private func minimizeBrowser() {
        guard !presentingBrowser, let origin else { return }
        presentingBrowser = true
        navigationItems["browser"]?.isEnabled = false
        var request = URLRequest(url: origin.appendingPathComponent("api/browser/minimize"))
        request.httpMethod = "POST"
        request.timeoutInterval = 12
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("Basic " + Data((":" + token).utf8).base64EncodedString(), forHTTPHeaderField: "Authorization")
        request.httpBody = Data("{}".utf8)
        URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            DispatchQueue.main.async {
                guard let self else { return }
                self.presentingBrowser = false
                self.navigationItems["browser"]?.isEnabled = true
                let result = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
                if error == nil, (response as? HTTPURLResponse)?.statusCode == 200, result?["ok"] as? Bool == true {
                    self.applyBrowserWindow(exists: true, minimized: true)
                    self.restoreHostWindow()
                } else {
                    self.refreshBrowserWindow()
                    self.notifyBrowser(result?["message"] as? String ?? result?["error"] as? String ?? "暂时无法最小化工作浏览器，请稍后重试。")
                }
            }
        }.resume()
    }

    private func notifyBrowser(_ message: String) {
        if let encoded = try? JSONSerialization.data(withJSONObject: [message]), let text = String(data: encoded, encoding: .utf8) {
            web.evaluateJavaScript("window.creatoropsNotify?.(\(text)[0])")
        }
    }

    private func restoreHostWindow() {
        guard browserPresented, let frame = hostFrameBeforeBrowser else { return }
        browserPresented = false
        hostFrameBeforeBrowser = nil
        if let size = hostMinSizeBeforeBrowser { window.minSize = size }
        hostMinSizeBeforeBrowser = nil
        window.setFrame(frame, display: true, animate: true)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func browserLayout() -> (bounds: [String: Int], host: NSRect)? {
        let current = window.screen
        let screen = (current != nil && frameIsUsable(window.frame) ? current : nil) ?? NSScreen.main ?? NSScreen.screens.first
        guard let screen else { return nil }
        let area = screen.visibleFrame.insetBy(dx: 12, dy: 12)
        let width = floor((area.width - 12) * 0.52)
        let host = NSRect(x: area.minX, y: area.minY, width: width, height: area.height)
        let browser = NSRect(x: host.maxX + 12, y: area.minY, width: area.width - width - 12, height: area.height)
        // AppKit uses bottom-left points; Chromium window bounds use top-left DIP.
        let primaryTop = NSScreen.screens.first?.frame.maxY ?? screen.frame.maxY
        let bounds = ["left": Int(browser.minX), "top": Int(primaryTop - browser.maxY),
                      "width": Int(browser.width), "height": Int(browser.height)]
        return (bounds, host)
    }

    private func presentBrowser() {
        guard !presentingBrowser, let origin else { return }
        if window.styleMask.contains(.fullScreen) {
            presentAfterFullScreen = true
            window.toggleFullScreen(nil)
            return
        }
        guard let layout = browserLayout() else { return }
        let host = layout.host
        var request = URLRequest(url: origin.appendingPathComponent("api/browser/open"))
        request.httpMethod = "POST"
        request.timeoutInterval = 45
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("Basic " + Data((":" + token).utf8).base64EncodedString(), forHTTPHeaderField: "Authorization")
        request.httpBody = try? JSONSerialization.data(withJSONObject: ["bounds": layout.bounds])
        presentingBrowser = true
        navigationItems["browser"]?.isEnabled = false
        URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            DispatchQueue.main.async {
                guard let self else { return }
                self.presentingBrowser = false
                self.navigationItems["browser"]?.isEnabled = true
                let result = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
                if error == nil, (response as? HTTPURLResponse)?.statusCode == 200, result?["ok"] as? Bool == true {
                    if !self.browserPresented {
                        self.hostFrameBeforeBrowser = self.window.frame
                        self.hostMinSizeBeforeBrowser = self.window.minSize
                    }
                    self.window.minSize = NSSize(width: min(900, host.width), height: min(640, host.height))
                    self.window.setFrame(host, display: true)
                    self.window.makeKeyAndOrderFront(nil)
                    NSApp.activate(ignoringOtherApps: true)
                    self.browserPresented = true
                    self.applyBrowserWindow(exists: true, minimized: false)
                } else {
                    let message = result?["message"] as? String ?? result?["error"] as? String ?? "暂时无法显示工作浏览器，请稍后重试。"
                    self.notifyBrowser(message)
                    self.refreshBrowserWindow()
                }
            }
        }.resume()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.host == "127.0.0.1",
              message.frameInfo.securityOrigin.port == origin?.port else { return }
        if message.name == "kuploBrowser" {
            if (message.body as? [String: Any])?["action"] as? String == "present" { presentBrowser() }
            return
        }
        guard let state = message.body as? [String: Any] else { return }
        let blocked = state["blocked"] as? Bool ?? false
        let dark = state["theme"] as? String == "dark"
        let appearance = NSAppearance.Name(rawValue: dark ? NSAppearance.Name.darkAqua.rawValue : NSAppearance.Name.aqua.rawValue)
        if window.appearance?.name != appearance { window.appearance = NSAppearance(named: appearance) }
        for item in navigationItems.values { (item.view as? NavigationButton)?.darkTheme = dark }
        navigationItems["back"]?.isEnabled = !blocked && state["canBack"] as? Bool == true
        navigationItems["forward"]?.isEnabled = !blocked && state["canForward"] as? Bool == true
        let label = state["collapsed"] as? Bool == true ? "展开侧栏" : "收起侧栏"
        navigationItems["sidebar"]?.isEnabled = !blocked
        navigationItems["browser"]?.isEnabled = !presentingBrowser
        navigationItems["sidebar"]?.label = label
        navigationItems["sidebar"]?.toolTip = label
        (navigationItems["sidebar"]?.view as? NSButton)?.setAccessibilityLabel(label)
        sidebarMenuItem?.title = label
        sidebarMenuItem?.isEnabled = !blocked
    }
    private func syncToolbarInset() {
        guard let window, let web else { return }
        // Align the first traffic light with the rail's icon column while
        // keeping the system's spacing and native button behavior.
        if !window.styleMask.contains(.fullScreen), let close = window.standardWindowButton(.closeButton) {
            let current = close.convert(.zero, to: window.contentView).x
            let offset = 18 - current
            for kind: NSWindow.ButtonType in [.closeButton, .miniaturizeButton, .zoomButton] {
                if let button = window.standardWindowButton(kind) {
                    button.setFrameOrigin(NSPoint(x: button.frame.minX + offset, y: button.frame.minY))
                }
            }
        }
        let inset = max(0, window.frame.height - window.contentLayoutRect.maxY)
        if let content = window.contentView {
            dragStrip.frame = NSRect(x: 0, y: content.bounds.height - inset, width: content.bounds.width, height: inset)
        }
        web.evaluateJavaScript("document.documentElement.style.setProperty('--desktop-toolbar-height', '\(inset)px')")
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { syncToolbarInset() }
    func windowDidResize(_ notification: Notification) { DispatchQueue.main.async { [weak self] in self?.syncToolbarInset() } }
    func windowDidEnterFullScreen(_ notification: Notification) { syncToolbarInset() }
    func windowDidExitFullScreen(_ notification: Notification) {
        syncToolbarInset()
        if presentAfterFullScreen { presentAfterFullScreen = false; presentBrowser() }
    }

    private func makeMenus() {
        let menu = NSMenu()
        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "关于 Kuplo", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "显示 Kuplo", action: #selector(showWindow), keyEquivalent: "0")
        appMenu.addItem(withTitle: "打开数据文件夹", action: #selector(showData), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "隐藏 Kuplo", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(withTitle: "退出 Kuplo", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu; menu.addItem(appItem)
        let editItem = NSMenuItem(title: "编辑", action: nil, keyEquivalent: "")
        let editMenu = NSMenu(title: "编辑")
        for (title, selector, key) in [("撤销", "undo:", "z"), ("剪切", "cut:", "x"), ("复制", "copy:", "c"), ("粘贴", "paste:", "v"), ("全选", "selectAll:", "a")] {
            editMenu.addItem(withTitle: title, action: Selector(selector), keyEquivalent: key)
        }
        editItem.submenu = editMenu; menu.addItem(editItem)
        let viewItem = NSMenuItem(title: "显示", action: nil, keyEquivalent: "")
        let viewMenu = NSMenu(title: "显示")
        sidebarMenuItem = viewMenu.addItem(withTitle: "收起侧栏", action: #selector(toggleSidebar), keyEquivalent: "\\")
        sidebarMenuItem?.isEnabled = false
        viewMenu.autoenablesItems = false
        viewMenu.addItem(.separator())
        viewMenu.addItem(withTitle: "重新载入界面", action: #selector(reload), keyEquivalent: "r")
        viewMenu.addItem(withTitle: "进入全屏幕", action: #selector(fullScreen), keyEquivalent: "f").keyEquivalentModifierMask = [.command, .control]
        viewItem.submenu = viewMenu; menu.addItem(viewItem)
        NSApp.mainMenu = menu
        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        status.button?.image = NSImage(systemSymbolName: "bubble.left.and.bubble.right", accessibilityDescription: appName)
        let tray = NSMenu()
        tray.addItem(withTitle: "显示 \(appName)", action: #selector(showWindow), keyEquivalent: "")
        tray.addItem(withTitle: "退出 \(appName)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "")
        status.menu = tray
    }

    @objc private func showWindow() { window?.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true) }
    @objc private func showData() { NSWorkspace.shared.open(home) }
    @objc private func reload() { if let origin { web.load(URLRequest(url: origin)) } }
    @objc private func fullScreen() { window.toggleFullScreen(nil) }
    func windowShouldClose(_ sender: NSWindow) -> Bool { sender.orderOut(nil); return false }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { showWindow(); return true }

    private func showLoading() {
        web.loadHTMLString("<html lang='zh-CN'><meta charset='utf-8'><body style='background:#fafaf9;color:#73736c;font:15px -apple-system;display:grid;place-items:center;height:90vh'><p>正在打开 Kuplo…</p></body></html>", baseURL: nil)
    }

    private func startService() {
        guard let resources = Bundle.main.resourceURL else { fail("应用资源不完整，请重新安装 Kuplo。"); return }
        do {
            try FileManager.default.createDirectory(at: home.appendingPathComponent("logs"), withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            let logURL = home.appendingPathComponent("logs/desktop.log")
            if !FileManager.default.fileExists(atPath: logURL.path) { FileManager.default.createFile(atPath: logURL.path, contents: nil, attributes: [.posixPermissions: 0o600]) }
            log = try FileHandle(forWritingTo: logURL); try log?.seekToEnd()
            let process = Process()
            process.executableURL = resources.appendingPathComponent("python/bin/python3")
            process.arguments = [resources.appendingPathComponent("Agentcore/console/launch.py").path, "--port", "0"]
            process.currentDirectoryURL = home
            var env = ProcessInfo.processInfo.environment
            // Installed execution must not inherit another checkout's data paths.
            for key in env.keys where key.hasPrefix("CREATOROPS_") || key.hasPrefix("CONSOLE_") || key.hasPrefix("DSH_") { env.removeValue(forKey: key) }
            env.removeValue(forKey: "DEEPSEEK_API_KEY")
            env["KUPLO_HOME"] = home.path
            env["KUPLO_NODE"] = resources.appendingPathComponent("bin/node").path
            env["KUPLO_DESKTOP"] = "1"
            env["KUPLO_DEV"] = isDev ? "1" : "0"
            env["KUPLO_READY_FILE"] = home.appendingPathComponent("service.json").path
            env["CONSOLE_PASSWORD"] = token
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONNOUSERSITE"] = "1"
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PATH"] = resources.appendingPathComponent("bin").path + ":" + resources.appendingPathComponent("python/bin").path + ":/usr/bin:/bin:/usr/sbin:/sbin"
            process.environment = env
            process.standardOutput = log; process.standardError = log
            process.terminationHandler = { [weak self] process in
                DispatchQueue.main.async {
                    guard let self else { return }
                    self.timer?.invalidate()
                    if self.quitting { NSApp.reply(toApplicationShouldTerminate: true) }
                    else { self.fail("本地服务已停止。你的数据仍保存在 .Kuplo 中。请重新打开应用，或查看日志。") }
                }
            }
            service = process
            try process.run()
            let deadline = Date().addingTimeInterval(90)
            timer = Timer.scheduledTimer(withTimeInterval: 0.15, repeats: true) { [weak self] timer in
                guard let self else { timer.invalidate(); return }
                let ready = self.home.appendingPathComponent("service.json")
                if let data = try? Data(contentsOf: ready), let info = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let pid = info["pid"] as? Int, pid == Int(process.processIdentifier),
                   let value = info["url"] as? String, let url = URL(string: value), url.host == "127.0.0.1" {
                    timer.invalidate(); self.origin = url; self.web.load(URLRequest(url: url))
                    self.startBrowserWindowTracking()
                } else if Date() > deadline {
                    timer.invalidate(); self.fail("启动时间较长，请检查日志后重新打开 Kuplo。")
                }
            }
        } catch { fail("无法启动 Kuplo：\(error.localizedDescription)") }
    }

    private func fail(_ message: String) {
        let alert = NSAlert(); alert.messageText = "Kuplo 暂时无法打开"; alert.informativeText = message
        alert.addButton(withTitle: "查看日志"); alert.addButton(withTitle: "退出")
        if alert.runModal() == .alertFirstButtonReturn { NSWorkspace.shared.open(home.appendingPathComponent("logs")) }
        NSApp.terminate(nil)
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let service, service.isRunning else { return .terminateNow }
        quitting = true; timer?.invalidate(); browserStateTimer?.invalidate(); service.terminate()
        DispatchQueue.main.asyncAfter(deadline: .now() + 15) { [weak self] in
            if let service = self?.service, service.isRunning { kill(service.processIdentifier, SIGKILL) }
        }
        return .terminateLater
    }

    func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge, completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        if challenge.protectionSpace.host == "127.0.0.1", challenge.protectionSpace.port == origin?.port,
           challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodHTTPBasic, challenge.previousFailureCount < 2 {
            completionHandler(.useCredential, URLCredential(user: "", password: token, persistence: .forSession))
        } else { completionHandler(.performDefaultHandling, nil) }
    }

    private func isWorkspaceURL(_ url: URL) -> Bool {
        url.scheme == "http" && url.host == "127.0.0.1" && url.port == origin?.port
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else { decisionHandler(.cancel); return }
        if navigationAction.shouldPerformDownload, navigationAction.sourceFrame.securityOrigin.host == "127.0.0.1", navigationAction.sourceFrame.securityOrigin.port == origin?.port {
            decisionHandler(.download); return
        }
        if url.scheme == "about" || isWorkspaceURL(url) {
            decisionHandler(.allow)
        } else {
            decisionHandler(.cancel)
            if ["https", "http", "mailto"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
        }
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url, !isWorkspaceURL(url), ["https", "http"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
        return nil
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { reload() }
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel(); panel.nameFieldStringValue = suggestedFilename
        panel.beginSheetModal(for: window) { result in completionHandler(result == .OK ? panel.url : nil) }
    }
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel(); panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories; panel.canChooseFiles = true
        panel.beginSheetModal(for: window) { result in completionHandler(result == .OK ? panel.urls : nil) }
    }
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert(); alert.messageText = message; alert.runModal(); completionHandler()
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert(); alert.messageText = message; alert.addButton(withTitle: "确定"); alert.addButton(withTitle: "取消")
        completionHandler(alert.runModal() == .alertFirstButtonReturn)
    }
}
