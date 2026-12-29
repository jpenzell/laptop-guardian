// Guardian: the shield in the menu bar.
//
// This app is only a face. It reads one small file the helper (guardian.py watch) writes after
// every sample, ~/Library/Logs/guardian/state.json, and a click becomes a small request file in
// ~/.config/guardian/requests/ that the helper picks up within a second. It needs no special
// permission and does nothing to the Mac itself, except restart the helper when it has died.
//
// Build: ./build.sh (Apple's Command Line Tools; no Xcode project, no packages).
// Check without a menu bar:
//   Guardian --render DIR         status glyphs and the app icon as PNG files
//   Guardian --menu [state.json]  the menu, as text, for a given state
//   Guardian --icon FILE SIZE     the app icon at SIZE pixels

import AppKit
import UserNotifications

// MARK: - Paths

let fm = FileManager.default
let home = fm.homeDirectoryForCurrentUser
let stateURL = home.appendingPathComponent("Library/Logs/guardian/state.json")
let logsURL = home.appendingPathComponent("Library/Logs/guardian", isDirectory: true)
let requestsURL = home.appendingPathComponent(".config/guardian/requests", isDirectory: true)
let helperLabel = "local.guardian"

// MARK: - State (what the helper last said)

struct Action {
    let id: String
    let label: String
    let args: [String: Any]
    let busy: Bool
    let warning: String
}

/// One row at the top of the menu, listed by the helper ("It felt slow just now", an offer, a
/// question). With children it is a small submenu and its own click does nothing.
struct Quick {
    let action: Action
    let symbol: String
    let children: [Action]
}

struct Issue {
    let id: String
    let severity: String
    let title: String
    let detail: String
    let action: Action?
}

struct AppUse {
    let key: String
    let gb: Double
    let n: Int
    let vm: Double      // of gb: its virtual machine, 0 when it has none
}

struct GState {
    var ts: Double = 0
    var headline = ""
    var level = 1
    var freePct: Double?
    var memTotalMB: Double?
    var swapUsedMB: Double?
    var swapTotalMB: Double?
    var diskFreeGB: Double?
    var attention = "none"
    var paused = false
    var quiet = ""
    var mode = "nudge"
    var busy = ""
    var top: [AppUse] = []
    var issues: [Issue] = []
    var lastText = ""
    var lastTS: Double = 0
    var lastAction = ""
    var lastOK = true
    var lastID = ""
    var refreshable: [String] = []
    var refreshBusy: [String: Int] = [:]
    var pageTS: Double = 0
    var pagePath = ""
    var pageTitle = ""
    var refreshWaiting: [String] = []
    var trim: [(app: String, n: Int, mb: Double)] = []
    var chromeRunning = false
    var notify = true
    var notifyLevel = "important"
    var refreshModes: [String: String] = [:]
    var refreshAuto = false         // every listed app refreshes by itself when idle and the owner is away
    var archiveOffer = true
    var trimAuto = false
    var lagLevel = "none"
    var swapInMBs: Double?
    var decompressMBs: Double?
    var advanced = false            // Basic shows what a non-technical owner needs; Advanced shows everything
    var updateBehind = 0            // how many published changes this Mac does not have yet
    var updateRemote = ""
    var updateText = ""
    var version = ""
    var installShort = ""           // the first characters of this Mac's random id, as the beta dashboard lists it
    var extra: [Action] = []        // entries the helper lists for "This Mac's Guardian"; busy = ticked, warning = asked first
    var quick: [Quick] = []         // rows the helper lists for the top of the menu

    var age: Double { Date().timeIntervalSince1970 - ts }
    var helperDown: Bool { age > 150 }
}

func num(_ v: Any?) -> Double? {
    if let n = v as? NSNumber { return n.doubleValue }
    if let s = v as? String { return Double(s) }
    return nil
}

func loadState(_ url: URL) -> GState? {
    guard let data = try? Data(contentsOf: url),
          let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return nil }
    var s = GState()
    s.ts = num(d["ts"]) ?? 0
    s.headline = d["headline"] as? String ?? ""
    s.level = Int(num(d["level"]) ?? 1)
    s.freePct = num(d["free_pct"])
    s.memTotalMB = num(d["mem_total_mb"])
    s.swapUsedMB = num(d["swap_used_mb"])
    s.swapTotalMB = num(d["swap_total_mb"])
    s.diskFreeGB = num(d["disk_free_gb"])
    s.attention = d["attention"] as? String ?? "none"
    s.paused = (d["paused"] as? Bool) ?? false
    s.quiet = d["quiet"] as? String ?? ""
    s.mode = d["mode"] as? String ?? "nudge"
    s.busy = d["busy"] as? String ?? ""
    for t in d["top"] as? [[String: Any]] ?? [] {
        s.top.append(AppUse(key: t["key"] as? String ?? "?", gb: num(t["gb"]) ?? 0, n: Int(num(t["n"]) ?? 1),
                            vm: num(t["vm_gb"]) ?? 0))
    }
    for i in d["issues"] as? [[String: Any]] ?? [] {
        var action: Action?
        if let a = i["action"] as? [String: Any], let id = a["id"] as? String {
            action = Action(id: id, label: a["label"] as? String ?? id, args: a["args"] as? [String: Any] ?? [:],
                            busy: (a["busy"] as? Bool) ?? false, warning: a["warning"] as? String ?? "")
        }
        s.issues.append(Issue(id: i["id"] as? String ?? "", severity: i["severity"] as? String ?? "info",
                              title: i["title"] as? String ?? "", detail: i["detail"] as? String ?? "",
                              action: action))
    }
    if let l = d["last_action"] as? [String: Any] {
        s.lastText = l["text"] as? String ?? ""
        s.lastAction = l["action"] as? String ?? ""
        s.lastTS = num(l["ts"]) ?? 0
        s.lastOK = (l["ok"] as? Bool) ?? true
        s.lastID = l["id"] as? String ?? ""
    }
    if let p = d["page"] as? [String: Any] {
        s.pageTS = num(p["ts"]) ?? 0
        s.pagePath = p["path"] as? String ?? ""
        s.pageTitle = p["title"] as? String ?? ""
    }
    if let lag = d["lag"] as? [String: Any] {
        s.lagLevel = lag["level"] as? String ?? "none"
        s.swapInMBs = num(lag["swapin_mb_s"])
        s.decompressMBs = num(lag["decompress_mb_s"])
    }
    s.refreshable = d["refreshable"] as? [String] ?? []
    for (app, minutes) in d["refresh_busy"] as? [String: Any] ?? [:] {
        s.refreshBusy[app] = Int(num(minutes) ?? 1)
    }
    for w in d["refresh_waiting"] as? [[String: Any]] ?? [] {
        if let app = w["app"] as? String { s.refreshWaiting.append(app) }
    }
    for t in d["trim"] as? [[String: Any]] ?? [] {
        s.trim.append((app: t["app"] as? String ?? "?", n: Int(num(t["n"]) ?? 0), mb: num(t["mb"]) ?? 0))
    }
    s.chromeRunning = (d["chrome_running"] as? Bool) ?? false
    s.advanced = (d["advanced"] as? Bool) ?? false
    s.updateBehind = Int(num(d["update_behind"]) ?? 0)
    s.updateRemote = d["update_remote"] as? String ?? ""
    s.updateText = d["update_text"] as? String ?? ""
    s.version = d["version"] as? String ?? ""
    s.installShort = d["install_short"] as? String ?? ""
    for a in d["menu_extra"] as? [[String: Any]] ?? [] {
        guard let id = a["id"] as? String else { continue }
        s.extra.append(Action(id: id, label: a["label"] as? String ?? id, args: a["args"] as? [String: Any] ?? [:],
                              busy: (a["checked"] as? Bool) ?? false, warning: a["confirm"] as? String ?? ""))
    }
    for q in d["quick"] as? [[String: Any]] ?? [] {
        guard let id = q["id"] as? String, let label = q["label"] as? String else { continue }
        var kids: [Action] = []
        for c in q["children"] as? [[String: Any]] ?? [] {
            guard let cid = c["id"] as? String, let clabel = c["label"] as? String else { continue }
            kids.append(Action(id: cid, label: clabel, args: c["args"] as? [String: Any] ?? [:], busy: false, warning: ""))
        }
        s.quick.append(Quick(action: Action(id: id, label: label, args: q["args"] as? [String: Any] ?? [:], busy: false,
                                            warning: q["confirm"] as? String ?? ""),
                             symbol: q["symbol"] as? String ?? "", children: kids))
    }
    if let st = d["settings"] as? [String: Any] {
        s.notify = (st["notify"] as? Bool) ?? true
        s.notifyLevel = st["notify_level"] as? String ?? "important"
        s.refreshModes = st["refresh"] as? [String: String] ?? [:]
        s.refreshAuto = (st["refresh_auto"] as? Bool) ?? false
        s.archiveOffer = (st["archive_offer"] as? Bool) ?? true
        s.trimAuto = (st["trim_auto"] as? Bool) ?? false
    }
    return s
}

// MARK: - Drawing

enum Glyph { case normal, critical, paused, down }

/// A shield in the given rectangle (y up).
func shieldPath(_ r: NSRect) -> NSBezierPath {
    let x = r.minX, y = r.minY, w = r.width, h = r.height
    func pt(_ fx: CGFloat, _ fy: CGFloat) -> NSPoint { NSPoint(x: x + w * fx, y: y + h * fy) }
    let p = NSBezierPath()
    p.move(to: pt(0.5, 1.0))
    p.curve(to: pt(1.0, 0.80), controlPoint1: pt(0.66, 0.90), controlPoint2: pt(0.84, 0.83))
    p.curve(to: pt(0.5, 0.0), controlPoint1: pt(1.0, 0.36), controlPoint2: pt(0.80, 0.12))
    p.curve(to: pt(0.0, 0.80), controlPoint1: pt(0.20, 0.12), controlPoint2: pt(0.0, 0.36))
    p.curve(to: pt(0.5, 1.0), controlPoint1: pt(0.16, 0.83), controlPoint2: pt(0.34, 0.90))
    p.close()
    return p
}

/// A heartbeat line across the given rectangle.
func pulsePath(_ r: NSRect) -> NSBezierPath {
    let x = r.minX, y = r.midY, w = r.width, h = r.height
    let p = NSBezierPath()
    p.move(to: NSPoint(x: x, y: y))
    p.line(to: NSPoint(x: x + w * 0.28, y: y))
    p.line(to: NSPoint(x: x + w * 0.42, y: y + h * 0.5))
    p.line(to: NSPoint(x: x + w * 0.60, y: y - h * 0.5))
    p.line(to: NSPoint(x: x + w * 0.72, y: y))
    p.line(to: NSPoint(x: x + w, y: y))
    p.lineJoinStyle = .round
    p.lineCapStyle = .round
    return p
}

/// The menu bar glyph, drawn in `color` inside `rect` (designed on an 18 pt square).
func drawGlyph(_ glyph: Glyph, in rect: NSRect, color: NSColor) {
    let u = rect.width / 18
    let r = NSRect(x: rect.minX + 2.6 * u, y: rect.minY + 1.3 * u, width: 12.8 * u, height: 15.4 * u)
    let shield = shieldPath(r)
    color.set()
    switch glyph {
    case .critical:
        shield.fill()
        if let ctx = NSGraphicsContext.current?.cgContext {     // an exclamation mark, cut out
            ctx.saveGState()
            ctx.setBlendMode(.clear)
            NSBezierPath(roundedRect: NSRect(x: rect.midX - 0.85 * u, y: rect.minY + 7.6 * u, width: 1.7 * u,
                                             height: 5.6 * u), xRadius: 0.85 * u, yRadius: 0.85 * u).fill()
            NSBezierPath(ovalIn: NSRect(x: rect.midX - 0.95 * u, y: rect.minY + 4.6 * u, width: 1.9 * u,
                                        height: 1.9 * u)).fill()
            ctx.restoreGState()
        }
    case .normal:
        shield.lineWidth = 1.35 * u
        shield.stroke()
        let pulse = pulsePath(NSRect(x: rect.minX + 5.0 * u, y: rect.minY + 7.2 * u, width: 8.0 * u, height: 4.6 * u))
        pulse.lineWidth = 1.15 * u
        pulse.stroke()
    case .paused:
        shield.lineWidth = 1.35 * u
        shield.stroke()
        for dx in [-1.9, 0.7] as [CGFloat] {
            NSBezierPath(roundedRect: NSRect(x: rect.midX + dx * u, y: rect.minY + 6.4 * u, width: 1.3 * u,
                                             height: 5.2 * u), xRadius: 0.4 * u, yRadius: 0.4 * u).fill()
        }
    case .down:
        shield.lineWidth = 1.2 * u
        shield.setLineDash([2.2 * u, 1.6 * u], count: 2, phase: 0)
        shield.stroke()
        let q = NSBezierPath()
        q.move(to: NSPoint(x: rect.midX - 2.2 * u, y: rect.minY + 6.6 * u))
        q.line(to: NSPoint(x: rect.midX + 2.2 * u, y: rect.minY + 11.0 * u))
        q.move(to: NSPoint(x: rect.midX + 2.2 * u, y: rect.minY + 6.6 * u))
        q.line(to: NSPoint(x: rect.midX - 2.2 * u, y: rect.minY + 11.0 * u))
        q.lineWidth = 1.2 * u
        q.lineCapStyle = .round
        q.stroke()
    }
}

func statusImage(_ glyph: Glyph) -> NSImage {
    let img = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { rect in
        drawGlyph(glyph, in: rect, color: .black)
        return true
    }
    img.isTemplate = true          // the menu bar tints it for light and dark
    return img
}

func rgb(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> NSColor {
    NSColor(srgbRed: r / 255, green: g / 255, blue: b / 255, alpha: a)
}

/// The app icon: a white shield with a heartbeat on a deep blue to teal tile.
func drawAppIcon(in rect: NSRect) {
    let px = rect.width
    let box = rect.insetBy(dx: px * 0.098, dy: px * 0.098)
    let tile = NSBezierPath(roundedRect: box, xRadius: box.width * 0.225, yRadius: box.width * 0.225)
    NSGraphicsContext.saveGraphicsState()
    let shadow = NSShadow()
    shadow.shadowColor = NSColor.black.withAlphaComponent(0.28)
    shadow.shadowBlurRadius = px * 0.030
    shadow.shadowOffset = NSSize(width: 0, height: -px * 0.012)
    shadow.set()
    rgb(18, 44, 84).setFill()
    tile.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(colors: [rgb(15, 118, 132), rgb(21, 72, 122), rgb(18, 36, 78)])?.draw(in: tile, angle: 90)
    // a soft highlight across the top half
    NSGraphicsContext.saveGraphicsState()
    tile.addClip()
    NSGradient(colors: [NSColor.white.withAlphaComponent(0.16), NSColor.white.withAlphaComponent(0.0)])?
        .draw(in: NSRect(x: box.minX, y: box.midY, width: box.width, height: box.height / 2), angle: -90)
    NSGraphicsContext.restoreGraphicsState()

    let sr = NSRect(x: box.midX - box.width * 0.285, y: box.minY + box.height * 0.150,
                    width: box.width * 0.570, height: box.height * 0.705)
    let shield = shieldPath(sr)
    NSGraphicsContext.saveGraphicsState()
    let drop = NSShadow()
    drop.shadowColor = NSColor.black.withAlphaComponent(0.30)
    drop.shadowBlurRadius = px * 0.022
    drop.shadowOffset = NSSize(width: 0, height: -px * 0.010)
    drop.set()
    NSColor.white.setFill()
    shield.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(colors: [rgb(226, 236, 244), NSColor.white])?.draw(in: shield, angle: 90)

    let pulse = pulsePath(NSRect(x: sr.minX + sr.width * 0.17, y: sr.minY + sr.height * 0.40,
                                 width: sr.width * 0.66, height: sr.height * 0.34))
    pulse.lineWidth = max(1, px * 0.036)
    rgb(14, 124, 134).setStroke()
    pulse.stroke()
}

func pngData(width: Int, height: Int, _ draw: (NSRect) -> Void) -> Data? {
    guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height,
                                     bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                     colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
          let ctx = NSGraphicsContext(bitmapImageRep: rep) else { return nil }
    rep.size = NSSize(width: width, height: height)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = ctx
    draw(NSRect(x: 0, y: 0, width: width, height: height))
    ctx.flushGraphics()
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])
}

// MARK: - Menu items

final class ClosureItem: NSMenuItem {
    private var handler: (() -> Void)?

    convenience init(_ title: String, checked: Bool = false, enabled: Bool = true, _ handler: (() -> Void)? = nil) {
        self.init(title: title, action: nil, keyEquivalent: "")
        self.handler = handler
        if handler != nil {
            target = self
            action = #selector(fire)
        }
        state = checked ? .on : .off
        isEnabled = enabled && handler != nil
    }

    @objc private func fire() { handler?() }
}

func symbol(_ name: String, _ color: NSColor) -> NSImage? {
    // These pictures arrived with macOS 11 and their colors with 12. Before that a row has
    // no picture, or a plain one; its words say the same thing.
    guard #available(macOS 11.0, *) else { return nil }
    guard let img = NSImage(systemSymbolName: name, accessibilityDescription: nil) else { return nil }
    var cfg = NSImage.SymbolConfiguration(pointSize: 13, weight: .semibold)
    if #available(macOS 12.0, *) { cfg = cfg.applying(NSImage.SymbolConfiguration(paletteColors: [color])) }
    return img.withSymbolConfiguration(cfg)
}

func gb(_ mb: Double?) -> String {
    guard let mb = mb else { return "?" }
    return String(format: "%.1f GB", mb / 1024)
}

func ago(_ ts: Double) -> String {
    let s = Int(Date().timeIntervalSince1970 - ts)
    if s < 90 { return "just now" }
    if s < 5400 { return "\(s / 60) min ago" }
    return "\(s / 3600) h ago"
}

/// A grayed-out line with a right-aligned value: "ChatGPT ........ 10.3 GB".
func infoItem(_ left: String, _ right: String = "") -> NSMenuItem {
    let item = NSMenuItem(title: left, action: nil, keyEquivalent: "")
    item.isEnabled = false
    let para = NSMutableParagraphStyle()
    para.tabStops = [NSTextTab(textAlignment: .right, location: 262)]
    let text = NSMutableAttributedString(
        string: right.isEmpty ? left : "\(left)\t\(right)",
        attributes: [.font: NSFont.menuFont(ofSize: 13), .foregroundColor: NSColor.secondaryLabelColor,
                     .paragraphStyle: para])
    if !right.isEmpty {
        text.addAttributes([.font: NSFont.monospacedDigitSystemFont(ofSize: 13, weight: .regular)],
                           range: NSRange(location: left.count + 1, length: right.count))
    }
    item.attributedTitle = text
    return item
}

/// The small second line of a menu row. macOS 14.4 draws one itself. Before that, and with
/// Apple tools too old to know the word, the same text goes on gray lines under the row.
func detailLines(_ row: NSMenuItem, _ text: String) -> [NSMenuItem] {
    #if compiler(>=5.10)
    if #available(macOS 14.4, *) {
        row.subtitle = text
        return []
    }
    #endif
    var lines: [String] = []
    var line = ""
    for word in text.split(separator: " ") {
        if !line.isEmpty && line.count + word.count + 1 > 56 {
            lines.append(line)
            line = ""
        }
        line += (line.isEmpty ? "" : " ") + word
    }
    if !line.isEmpty { lines.append(line) }
    return lines.map { infoItem("      " + $0) }
}

func sectionTitle(_ title: String) -> NSMenuItem {
    // sectionHeader came with the macOS 14 kit (Swift 5.9 tools): an older Mac's tools do not
    // have the word at all, so asking "is it available" is not enough.
    #if compiler(>=5.9)
    if #available(macOS 14.0, *) { return NSMenuItem.sectionHeader(title: title) }
    #endif
    let item = NSMenuItem(title: title.uppercased(), action: nil, keyEquivalent: "")
    item.isEnabled = false
    return item
}

func headerView(title: String, line: String, color: NSColor, glyph: Glyph) -> NSView {
    let view = NSView(frame: NSRect(x: 0, y: 0, width: 300, height: 52))
    let icon = NSImageView(frame: NSRect(x: 14, y: 10, width: 32, height: 32))
    icon.image = NSImage(size: NSSize(width: 32, height: 32), flipped: false) { rect in
        drawGlyph(glyph, in: rect, color: color)
        return true
    }
    view.addSubview(icon)
    let name = NSTextField(labelWithString: title)
    name.font = NSFont.systemFont(ofSize: 14, weight: .semibold)
    name.frame = NSRect(x: 54, y: 27, width: 236, height: 18)
    view.addSubview(name)
    let sub = NSTextField(labelWithString: line)
    sub.font = NSFont.systemFont(ofSize: 11.5)
    sub.textColor = .secondaryLabelColor
    sub.lineBreakMode = .byTruncatingTail
    sub.frame = NSRect(x: 54, y: 9, width: 236, height: 16)
    view.addSubview(sub)
    return view
}

// MARK: - The app

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private var item: NSStatusItem?
    private var state: GState?
    private var timer: Timer?
    private var shown = ""
    private var sentNote = ""
    private var sentAt: Double = 0
    private var missingTools = false    // Apple's Command Line Tools are not installed yet
    private var setupUnfinished = false // setup ran and did not finish (macOS refused the helper, say)
    private var pendingAction = ""      // clicked, and the helper has not answered yet
    private var pendingAt: Double = 0

    /// True from the click until the helper is done, so the row says so instead of inviting a second click.
    func isWorking(_ action: String, _ s: GState) -> Bool {
        if s.busy == "menu:\(action)" { return true }
        let now = Date().timeIntervalSince1970
        return pendingAction == action && now - pendingAt < 20 && s.lastTS < pendingAt
    }

    func workingRow(_ title: String) -> ClosureItem {
        let row = ClosureItem("\(title) \u{2014} working\u{2026}")
        row.isEnabled = false
        row.image = symbol("hourglass", .systemBlue)
        row.toolTip = "Guardian is on it. The menu says when it is done."
        return row
    }
    private var pageShownTS = Date().timeIntervalSince1970     // pages from before this launch are old news
    private var pageWindow: NSWindow?
    private var dialogWindow: NSWindow?
    private var dialogStatus: NSTextField?
    private var dialogWaitingFor = ""       // a button sent this action; the dialog shows how it ends
    private var dialogSentAt: Double = 0
    private var dialogWaitingID = ""        // ...as this request; the helper's answer carries it back
    private var lastSentID = ""
    private var dialogPopup: NSPopUpButton?
    private var dialogChoiceIDs: [String] = []
    private var dialogButtons: [[String: Any]] = []
    private var dialogButtonViews: [NSButton] = []
    private var notifyAllowed: Bool? = nil        // what macOS last said about showing notifications

    func applicationDidFinishLaunching(_ note: Notification) {
        let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        status.autosaveName = "local.guardian.menubar"
        let menu = NSMenu()
        menu.delegate = self
        menu.autoenablesItems = false
        status.menu = menu
        item = status
        askNotificationPermission()
        setUpFromBundleIfNeeded()
        reload()
        let t = Timer(timeInterval: 5, repeats: true) { [weak self] _ in self?.reload() }
        t.tolerance = 1.5
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    /// `kill -USR1 <pid>`: write what is really in the menu bar to the log folder, so an
    /// install can be checked without anyone looking at the screen.
    func snapshot() {
        guard let button = item?.button else { return }
        var lines = ["time: \(Date())", "visible: \(item?.isVisible ?? false)"]
        if let w = button.window {
            lines.append("on screen: \(w.occlusionState.contains(.visible))")
            lines.append("frame: \(Int(w.frame.minX)),\(Int(w.frame.minY)) \(Int(w.frame.width))x\(Int(w.frame.height))")
            if let sc = w.screen { lines.append("screen: \(Int(sc.frame.width))x\(Int(sc.frame.height))") }
        }
        lines.append("tooltip: \(button.toolTip ?? "")")
        lines.append("dot: \(button.attributedTitle.string.isEmpty ? "none" : "shown")")
        if let w = pageWindow {
            lines.append("page: \(w.title) | visible: \(w.isVisible) | on screen: "
                         + "\(w.occlusionState.contains(.visible)) | \(Int(w.frame.width))x\(Int(w.frame.height))")
        } else {
            lines.append("page: none shown since this app started")
        }
        if let w = dialogWindow {
            let buttons = dialogButtonViews.map { $0.title + ($0.isEnabled ? "" : " (off)") }
            lines.append("dialog: visible: \(w.isVisible) | on screen: \(w.occlusionState.contains(.visible)) | "
                         + "\(Int(w.frame.width))x\(Int(w.frame.height)) | buttons: \(buttons.joined(separator: ", ")) | "
                         + "picker: \(dialogPopup?.numberOfItems ?? 0) items | status: \(dialogStatus?.stringValue ?? "")")
        } else {
            lines.append("dialog: none shown since this app started")
        }
        // The app's own drawing of its windows, so an install can be looked at without a view of the screen.
        savePicture(of: dialogWindow, to: "menubar-dialog.png")
        savePicture(of: pageWindow, to: "menubar-page.png")
        try? lines.joined(separator: "\n").write(to: logsURL.appendingPathComponent("menubar-check.txt"),
                                                  atomically: true, encoding: .utf8)
    }

    func savePicture(of window: NSWindow?, to name: String) {
        guard let w = window, w.isVisible, let v = w.contentView,
              let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return }
        v.cacheDisplay(in: v.bounds, to: rep)
        if let data = rep.representation(using: .png, properties: [:]) {
            try? data.write(to: logsURL.appendingPathComponent(name))
        }
    }

    // MARK: icon

    func look(_ s: GState?) -> (glyph: Glyph, dot: NSColor?, tip: String) {
        guard let s = s else { return (.down, nil, "Guardian: waiting for its helper") }
        if s.helperDown { return (.down, .systemOrange, "Guardian's helper is not running") }
        if s.paused { return (.paused, nil, "Guardian: \(s.headline)") }
        if s.attention == "crit" { return (.critical, .systemRed, "Guardian: \(s.headline)") }
        if s.attention == "warn" {
            return (.normal, .systemOrange, "Guardian: \(s.issues.first?.title ?? s.headline)")
        }
        return (.normal, nil, "Guardian: \(s.headline)")
    }

    /// A page the helper has just written (the list of threads, the fresh-thread steps, the
    /// check-up...). The helper runs in the background and cannot put a window in front, so
    /// this app shows it. Only files in Guardian's own log folder are read.
    /// A page that is a small dialog rather than a text: a heading, numbered steps, an optional
    /// picker, a box of text, and buttons. A button can close, copy text, send a request to the
    /// helper (with the picked item), or open a codex:// link. Nothing reaches the clipboard,
    /// the helper or another app until a button is clicked.
    func showDialog(_ spec: [String: Any], title: String) {
        let width: CGFloat = 580
        func label(_ s: String, size: CGFloat, bold: Bool = false, dim: Bool = false) -> NSTextField {
            let l = NSTextField(wrappingLabelWithString: s)
            l.font = bold ? NSFont.boldSystemFont(ofSize: size) : NSFont.systemFont(ofSize: size)
            if dim { l.textColor = .secondaryLabelColor }
            l.isSelectable = false
            l.preferredMaxLayoutWidth = width
            l.translatesAutoresizingMaskIntoConstraints = false
            l.widthAnchor.constraint(equalToConstant: width).isActive = true
            return l
        }
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 22, left: 24, bottom: 20, right: 24)
        stack.addArrangedSubview(label(spec["heading"] as? String ?? title, size: 17, bold: true))
        if let intro = spec["intro"] as? String, !intro.isEmpty {
            stack.addArrangedSubview(label(intro, size: 13, dim: true))
        }
        for (i, step) in (spec["steps"] as? [String] ?? []).enumerated() {
            stack.addArrangedSubview(label("\(i + 1).  \(step)", size: 13))
        }
        dialogPopup = nil
        dialogChoiceIDs = []
        if let choices = spec["choices"] as? [String: Any], let items = choices["items"] as? [[String: Any]], !items.isEmpty {
            stack.setCustomSpacing(16, after: stack.arrangedSubviews.last ?? stack)
            if let name = choices["label"] as? String, !name.isEmpty {
                stack.addArrangedSubview(label(name, size: 12, bold: true))
            }
            let popup = NSPopUpButton(frame: .zero, pullsDown: false)
            for item in items {
                popup.addItem(withTitle: item["label"] as? String ?? "?")
                dialogChoiceIDs.append(item["id"] as? String ?? "")
            }
            popup.translatesAutoresizingMaskIntoConstraints = false
            popup.widthAnchor.constraint(equalToConstant: width).isActive = true
            dialogPopup = popup
            stack.addArrangedSubview(popup)
        }
        if let boxText = spec["box_text"] as? String, !boxText.isEmpty {
            if let boxTitle = spec["box_title"] as? String, !boxTitle.isEmpty {
                stack.setCustomSpacing(16, after: stack.arrangedSubviews.last ?? stack)
                stack.addArrangedSubview(label(boxTitle, size: 12, bold: true))
            }
            let scroll = NSTextView.scrollableTextView()
            scroll.borderType = .bezelBorder
            scroll.translatesAutoresizingMaskIntoConstraints = false
            scroll.widthAnchor.constraint(equalToConstant: width).isActive = true
            scroll.heightAnchor.constraint(equalToConstant: CGFloat(num(spec["box_height"]) ?? 150)).isActive = true
            if let view = scroll.documentView as? NSTextView {
                view.isEditable = false
                view.isSelectable = true
                view.font = NSFont.systemFont(ofSize: 12)
                view.textContainerInset = NSSize(width: 8, height: 8)
                view.string = boxText
            }
            stack.addArrangedSubview(scroll)
        }
        if let footer = spec["footer"] as? String, !footer.isEmpty {
            stack.addArrangedSubview(label(footer, size: 11.5, dim: true))
        }
        let status = label("", size: 12)
        status.textColor = .systemGreen
        status.isHidden = true
        dialogStatus = status
        stack.addArrangedSubview(status)
        dialogWaitingFor = ""
        if let st = spec["status"] as? [String: Any], let text = st["text"] as? String, !text.isEmpty {
            status.textColor = ((st["ok"] as? Bool) ?? true) ? .systemGreen : .systemRed
            status.stringValue = text
            status.isHidden = false
        }

        dialogButtons = spec["buttons"] as? [[String: Any]] ?? [["label": "Close", "do": "close"]]
        dialogButtonViews = []
        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let row = NSStackView(views: [spacer])
        for (i, b) in dialogButtons.enumerated() {
            let button = NSButton(title: b["label"] as? String ?? "OK", target: self,
                                  action: #selector(dialogButtonClicked(_:)))
            button.tag = i
            if (b["primary"] as? Bool) ?? false { button.keyEquivalent = "\r" }
            if (b["do"] as? String) == "close" { button.keyEquivalent = "\u{1b}" }
            dialogButtonViews.append(button)
            row.addArrangedSubview(button)
        }
        row.orientation = .horizontal
        row.distribution = .fill            // the spacer takes the room, the buttons sit on the right
        row.spacing = 10
        row.translatesAutoresizingMaskIntoConstraints = false
        row.widthAnchor.constraint(equalToConstant: width).isActive = true
        stack.setCustomSpacing(16, after: status)
        stack.addArrangedSubview(row)

        let old = dialogWindow
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: width + 48, height: 300),
                         styleMask: [.titled, .closable], backing: .buffered, defer: false)
        w.isReleasedWhenClosed = false
        w.title = "Guardian"
        w.contentView = stack
        w.setContentSize(stack.fittingSize)
        if let o = old, o.isVisible {           // a dialog that replaces another stays where it was
            w.setFrameTopLeftPoint(NSPoint(x: o.frame.minX, y: o.frame.maxY))
        } else {
            w.center()
        }
        dialogWindow = w
        NSApp.activate(ignoringOtherApps: true)
        w.makeKeyAndOrderFront(nil)
        w.orderFrontRegardless()
        old?.close()
    }

    func dialogSay(_ text: String, ok: Bool = true) {
        guard let status = dialogStatus, let w = dialogWindow, let content = w.contentView else { return }
        status.textColor = ok ? .systemGreen : .systemRed
        status.stringValue = text
        status.isHidden = text.isEmpty
        let top = NSPoint(x: w.frame.minX, y: w.frame.maxY)
        w.setContentSize(content.fittingSize)
        w.setFrameTopLeftPoint(top)
    }

    @objc func dialogButtonClicked(_ sender: NSButton) {
        guard sender.tag >= 0, sender.tag < dialogButtons.count else { return }
        let b = dialogButtons[sender.tag]
        switch b["do"] as? String ?? "close" {
        case "copy":
            let board = NSPasteboard.general
            board.clearContents()
            if board.setString(b["text"] as? String ?? "", forType: .string) {
                sender.title = "Copied \u{2713}"
                dialogSay(b["done"] as? String ?? "Copied.")
            } else {
                dialogSay("Could not copy. Select the text in the box and press Command-C.", ok: false)
            }
        case "open":
            // only links into the ChatGPT app's Codex, which is what this dialog is for
            if let s = b["url"] as? String, let url = URL(string: s), url.scheme == "codex",
               NSWorkspace.shared.open(url) {
                dialogSay(b["done"] as? String ?? "Opened.")
            } else {
                dialogSay("That link could not be opened. Use the Copy button and paste instead.", ok: false)
            }
        case "send":
            guard let action = b["action"] as? String else { return }
            var args: [String: Any] = b["args"] as? [String: Any] ?? [:]     // e.g. which AI writes the note
            // A button that acts on everything shown ("all") never carries the selection along.
            if args["all"] == nil, let popup = dialogPopup, popup.indexOfSelectedItem >= 0,
               popup.indexOfSelectedItem < dialogChoiceIDs.count {
                args["thread"] = dialogChoiceIDs[popup.indexOfSelectedItem]
            }
            let working = b["working"] as? String ?? ""
            guard let name = send(action, args, note: working.isEmpty ? "Working..." : working) else {
                dialogSay("That could not be handed to Guardian's helper (its folder could not be written). "
                          + "Nothing was done.", ok: false)
                return
            }
            if !working.isEmpty {
                dialogSay(working)
                for (i, view) in dialogButtonViews.enumerated()
                where (dialogButtons[i]["do"] as? String) != "close" { view.isEnabled = false }
                dialogPopup?.isEnabled = false
                dialogWaitingFor = action
                dialogSentAt = Date().timeIntervalSince1970
                dialogWaitingID = lastSentID
                let id = lastSentID
                DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in self?.dialogCheckOn(id, name) }
            }
        default:
            dialogWindow?.close()
        }
    }

    func showPage(path: String, title: String) {
        guard path.hasPrefix(logsURL.path + "/"), !path.contains("/../"),
              let text = try? String(contentsOfFile: path, encoding: .utf8) else { return }
        if path.hasSuffix(".json") {
            if let data = text.data(using: .utf8),
               let spec = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] {
                showDialog(spec, title: title)
            }
            return
        }
        let w: NSWindow
        if let existing = pageWindow {
            w = existing
        } else {
            w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 940, height: 620),
                         styleMask: [.titled, .closable, .resizable, .miniaturizable],
                         backing: .buffered, defer: false)
            w.isReleasedWhenClosed = false
            w.center()
            pageWindow = w
        }
        w.title = "Guardian: \(title.isEmpty ? "page" : title)"
        let scroll = NSTextView.scrollableTextView()
        if let view = scroll.documentView as? NSTextView {
            view.isEditable = false
            view.isSelectable = true
            view.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
            view.textContainerInset = NSSize(width: 16, height: 16)
            view.string = text
        }
        w.contentView = scroll
        NSApp.activate(ignoringOtherApps: true)
        w.makeKeyAndOrderFront(nil)
        w.orderFrontRegardless()
    }

    /// A dialog that sent a job and is still saying "Copying..." hears how it ended: the answer
    /// goes under the buttons and they work again. (Before, the window waited forever and the
    /// answer only reached the menu, so a move looked like it never happened.)
    func dialogHearsBack(_ s: GState) {
        guard !dialogWaitingFor.isEmpty, let w = dialogWindow, w.isVisible else { return }
        // The answer to this very click (a helper too old to echo the id: same action, sent since)
        let mine = s.lastID.isEmpty ? (s.lastAction == dialogWaitingFor && s.lastTS >= dialogSentAt - 2)
                                    : s.lastID == dialogWaitingID
        guard mine, s.busy != "menu:\(dialogWaitingFor)", !s.lastText.isEmpty else { return }
        dialogDone(s.lastText, ok: s.lastOK)
    }

    func dialogDone(_ text: String, ok: Bool) {
        dialogWaitingFor = ""
        dialogWaitingID = ""
        dialogSay(text, ok: ok)
        for view in dialogButtonViews { view.isEnabled = true }
        dialogPopup?.isEnabled = true
    }

    /// Still no answer: is the helper there at all? A request file nobody has picked up, or a
    /// helper that has stopped writing its state, will never answer; say so and let the owner
    /// try again, instead of a window that says "Copying..." for good.
    func dialogCheckOn(_ id: String, _ name: String) {
        guard !dialogWaitingID.isEmpty, dialogWaitingID == id, dialogWindow?.isVisible == true else { return }
        let now = Date().timeIntervalSince1970
        let unread = fm.fileExists(atPath: requestsURL.appendingPathComponent(name).path)
        let stale = (state?.ts ?? 0) < now - 300       // written every cycle (at most 2 min apart)
        if unread || stale {
            try? fm.removeItem(at: requestsURL.appendingPathComponent(name))     // a late helper must not act on it
            dialogDone("Guardian's helper is not answering, so nothing was done. Check that Guardian is on "
                       + "(the shield's menu says), then try again.", ok: false)
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in self?.dialogCheckOn(id, name) }
    }

    func reload() {
        postNotifications()
        state = loadState(stateURL)
        if let s = state { dialogHearsBack(s) }
        if let s = state, !s.pagePath.isEmpty, s.pageTS > pageShownTS,
           Date().timeIntervalSince1970 - s.pageTS < 120 {
            pageShownTS = s.pageTS
            showPage(path: s.pagePath, title: s.pageTitle)
        }
        let l = look(state)
        let signature = "\(l.glyph)|\(l.dot?.description ?? "")|\(l.tip)"
        guard signature != shown, let button = item?.button else { return }
        shown = signature
        button.image = statusImage(l.glyph)
        button.imagePosition = .imageLeading
        if let dot = l.dot {
            button.attributedTitle = NSAttributedString(
                string: "\u{25CF}", attributes: [.foregroundColor: dot, .font: NSFont.systemFont(ofSize: 7.5),
                                                .baselineOffset: 4.5])
        } else {
            button.attributedTitle = NSAttributedString(string: "")
        }
        button.toolTip = l.tip
    }

    // MARK: first run of a downloaded app
    // A Guardian that was downloaded carries its helper inside (Resources/helper). The first
    // time it is opened, and again after a newer app has replaced it, it asks the helper to copy
    // itself to ~/Library/Application Support/Guardian and install from there. An app built
    // from a git clone has no helper inside and skips all of this.

    /// After an update that will not start: put the version kept by the update back in place of this
    /// one (this copy goes to the Trash) and open it; its own setup then reinstalls its helper.
    func goBack(to previous: URL) {
        guard confirm("Go back to the previous version?",
                      "Guardian puts back the version it had before the last update, moves this one to the Trash, "
                          + "and restarts. Your settings stay.", button: "Go back") else { return }
        let here = Bundle.main.bundlePath
        let q = { (s: String) in "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }
        let stamp = Int(Date().timeIntervalSince1970)
        // Copy the kept version next to this one first; only once that copy is complete does this
        // one go to the Trash. A copy that fails (a full disk) leaves this one where it was.
        let staged = (here as NSString).deletingLastPathComponent + "/.Guardian-goingback.app"
        let script = "sleep 1; rm -rf \(q(staged)); /usr/bin/ditto \(q(previous.path)) \(q(staged)) "
            + "&& mkdir -p ~/.Trash && mv \(q(here)) ~/.Trash/Guardian-\(stamp).app && mv \(q(staged)) \(q(here)); "
            + "rm -rf \(q(staged)); open \(q(here))"
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", script]
        do { try p.run() } catch {
            sentNote = "Could not go back: \(error.localizedDescription)"
            sentAt = Date().timeIntervalSince1970
            return
        }
        NSApp.terminate(nil)
    }

    /// Is the Python that /usr/bin/python3 hands over to installed? It lives in the developer folder
    /// macOS has selected: Command Line Tools, or Xcode under whatever name it was given ("Xcode-beta",
    /// "Xcode_16.4"). Checking only the two usual paths sent Macs with a renamed Xcode to the
    /// "install Apple's tools" window although everything was there.
    func developerPythonExists() -> Bool {
        var dirs = ["/Library/Developer/CommandLineTools", "/Applications/Xcode.app/Contents/Developer"]
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select")
        p.arguments = ["-p"]
        let out = Pipe()
        p.standardOutput = out
        p.standardError = Pipe()
        if (try? p.run()) != nil {
            p.waitUntilExit()
            let path = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8)?
                .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            if p.terminationStatus == 0 && !path.isEmpty { dirs.insert(path, at: 0) }
        }
        return dirs.contains { fm.fileExists(atPath: $0 + "/usr/bin/python3") }
    }

    func setUpFromBundleIfNeeded() {
        guard let res = Bundle.main.resourceURL else { return }
        let helperDir = res.appendingPathComponent("helper", isDirectory: true)
        let script = helperDir.appendingPathComponent("guardian.py")
        guard fm.fileExists(atPath: script.path) else { return }
        // Opened straight from the disk image (or from Downloads, which macOS runs from a hidden
        // copy): a login item pointing there is gone after the next restart. Applications first.
        let here = Bundle.main.bundlePath
        if here.hasPrefix("/Volumes/") || here.contains("/AppTranslocation/") {
            NSApp.activate(ignoringOtherApps: true)
            let alert = NSAlert()
            alert.messageText = "Move Guardian to Applications first"
            alert.informativeText = "Guardian is running from the disk image (or from Downloads). Drag Guardian into "
                + "the Applications folder, then open it from there. It will not set itself up from here, because "
                + "it would stop working once the disk image is ejected."
            alert.addButton(withTitle: "Open Applications")
            alert.addButton(withTitle: "Quit")
            if alert.runModal() == .alertFirstButtonReturn {
                NSWorkspace.shared.open(URL(fileURLWithPath: "/Applications"))
            }
            NSApp.terminate(nil)
            return
        }
        // Apple's Command Line Tools hold the Python the helper runs on. Without them, say so and
        // let macOS offer the free download, instead of a helper that silently never starts.
        if !developerPythonExists() {
            missingTools = true
            NSApp.activate(ignoringOtherApps: true)
            let alert = NSAlert()
            alert.messageText = "One free download from Apple first"
            alert.informativeText = "Guardian runs on Apple's Command Line Tools, which this Mac does not have yet. "
                + "Click Install in the window macOS shows next (it takes a few minutes and may ask for this Mac's "
                + "password). Then choose \u{201C}Finish setting up\u{201D} in the shield's menu, or open Guardian again."
            alert.addButton(withTitle: "Continue")
            alert.runModal()
            let x = Process()
            x.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select")
            x.arguments = ["--install"]
            try? x.run()
            return
        }
        missingTools = false
        let bundled = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
        let marker = home.appendingPathComponent("Library/Application Support/Guardian/code/VERSION")
        let installed = ((try? String(contentsOf: marker, encoding: .utf8)) ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        let agent = home.appendingPathComponent("Library/LaunchAgents/\(helperLabel).plist")
        let agentText = (try? String(contentsOf: agent, encoding: .utf8)) ?? ""
        // a helper installed from a git clone belongs to whoever cloned it: leave it alone
        if !agentText.isEmpty && !agentText.contains("Application Support/Guardian/code") { return }
        // Same version, and the login item already opens this copy of the app: nothing to do.
        let menuAgent = home.appendingPathComponent("Library/LaunchAgents/\(helperLabel).menu.plist")
        let menuText = (try? String(contentsOf: menuAgent, encoding: .utf8)) ?? ""
        if installed == bundled && !agentText.isEmpty && menuText.contains(here) { return }
        var autopilot = "keep"
        if installed.isEmpty {
            NSApp.activate(ignoringOtherApps: true)
            let alert = NSAlert()
            alert.messageText = "Welcome to Guardian"
            alert.informativeText = "Guardian watches this Mac's memory and disk and keeps it usable under heavy AI and "
                + "browser work. It lives in the menu bar as a small shield.\n\nShould it fix safe things on its own "
                + "(close abandoned helpers, clear rebuildable caches and old logs, empty things that have been in "
                + "the Trash for over a month), or only tell you? It always asks before refreshing an AI app or "
                + "moving anything of yours. You can change this in the shield's Settings at any time."
            // "Only tell me" is the Return-key answer: the safe choice for someone who did not read.
            alert.addButton(withTitle: "Only tell me")
            alert.addButton(withTitle: "Fix safe things on its own")
            autopilot = alert.runModal() == .alertFirstButtonReturn ? "off" : "on"
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        p.arguments = [script.path, "setup", "--from-app", helperDir.path, "--app", Bundle.main.bundlePath,
                       "--autopilot", autopilot]
        p.terminationHandler = { [weak self] proc in
            DispatchQueue.main.async {
                guard let me = self else { return }
                if proc.terminationStatus == 0 {
                    me.setupUnfinished = false
                    me.sentNote = "Guardian is set up. Its helper is starting."
                } else {
                    me.setupUnfinished = true
                    me.sentNote = "Setup did not finish. Choose \u{201C}Finish setting up Guardian\u{201D} in this menu to try again."
                }
                me.sentAt = Date().timeIntervalSince1970
                for delay in [3.0, 10.0, 30.0] {
                    DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in self?.reload() }
                }
            }
        }
        do {
            try p.run()
            sentNote = "Setting Guardian up..."
            sentAt = Date().timeIntervalSince1970
        } catch {
            sentNote = "Could not start setup: \(error.localizedDescription)"
            sentAt = Date().timeIntervalSince1970
        }
    }

    // MARK: notifications
    // The helper hands each notification over as a small file in ~/Library/Logs/guardian/notify/.
    // Shown from here it carries Guardian's own name and icon instead of "Script Editor". A file
    // this app does not take within twenty seconds (permission refused, app not running, an
    // older build) is shown by the helper the old way, so nothing is lost either way.

    func askNotificationPermission() {
        guard Bundle.main.bundleIdentifier != nil else { return }
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { [weak self] granted, _ in
            DispatchQueue.main.async { self?.notifyAllowed = granted }
        }
    }

    func postNotifications() {
        guard Bundle.main.bundleIdentifier != nil, notifyAllowed == true else { return }
        let dir = logsURL.appendingPathComponent("notify", isDirectory: true)
        guard let names = try? fm.contentsOfDirectory(atPath: dir.path) else { return }
        let center = UNUserNotificationCenter.current()
        for name in names.sorted() where name.hasSuffix(".json") && !name.hasPrefix(".") {
            let url = dir.appendingPathComponent(name)
            guard let data = try? Data(contentsOf: url),
                  let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
                try? fm.removeItem(at: url)
                continue
            }
            // taken first, so the helper's fallback cannot show the same thing twice
            do { try fm.removeItem(at: url) } catch { continue }
            let age = Date().timeIntervalSince1970 - (num(d["ts"]) ?? 0)
            if age > 3600 { continue }
            let content = UNMutableNotificationContent()
            content.title = d["title"] as? String ?? "Guardian"
            content.body = d["body"] as? String ?? ""
            center.add(UNNotificationRequest(identifier: name, content: content, trigger: nil)) { _ in }
        }
    }

    // MARK: requests

    /// Hand one click to the helper. Returns the request file's name, or nil when it could not
    /// be written (then nothing will happen, and the caller must say so).
    @discardableResult
    func send(_ action: String, _ args: [String: Any] = [:], note: String) -> String? {
        var body = args
        let id = UUID().uuidString
        body["action"] = action
        body["ts"] = Date().timeIntervalSince1970
        body["id"] = id
        guard let data = try? JSONSerialization.data(withJSONObject: body) else { return nil }
        try? fm.createDirectory(at: requestsURL, withIntermediateDirectories: true)
        let name = "\(Int(Date().timeIntervalSince1970 * 1000))-\(action).json"
        let tmp = requestsURL.appendingPathComponent("." + name + ".tmp")
        let final = requestsURL.appendingPathComponent(name)
        do {
            try data.write(to: tmp, options: .atomic)
            try fm.moveItem(at: tmp, to: final)       // the helper never sees half a file
            sentNote = note
            sentAt = Date().timeIntervalSince1970
            pendingAction = action
            pendingAt = sentAt
            lastSentID = id
        } catch {
            try? fm.removeItem(at: tmp)
            sentNote = "Could not send that to the helper."
            sentAt = Date().timeIntervalSince1970
            return nil
        }
        for delay in [1.5, 4.0, 9.0] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in self?.reload() }
        }
        return name
    }

    func confirm(_ title: String, _ text: String, button: String) -> Bool {
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        alert.addButton(withTitle: button)
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }

    func refreshApp(_ app: String) {
        var text = "Guardian quits \(app) cleanly, clears its caches and reopens it. It takes about two minutes. "
            + "Chats and threads are kept; open windows may need reopening."
        guard let minutes = state?.refreshBusy[app] else {
            if confirm("Refresh \(app)?", text, button: "Refresh") {
                send("refresh", ["app": app, "force": true], note: "Refreshing \(app)...")
            }
            return
        }
        // Its agent is working: offer to wait for a quiet moment instead of stopping the task.
        text += "\n\n\(app)'s agent was working \(minutes) min ago. Refreshing now stops that task. "
            + "Guardian can wait instead and refresh it at the next quiet moment, without asking again."
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = "Refresh \(app)?"
        alert.informativeText = text
        alert.addButton(withTitle: "At the next quiet moment")
        alert.addButton(withTitle: "Refresh now anyway")
        alert.addButton(withTitle: "Cancel")
        switch alert.runModal() {
        case .alertFirstButtonReturn:
            send("refresh", ["app": app, "when_quiet": true], note: "\(app) will be refreshed at its next quiet moment.")
        case .alertSecondButtonReturn:
            send("refresh", ["app": app, "force": true], note: "Refreshing \(app)...")
        default:
            break
        }
    }

    func trimApp(_ app: String) {
        let t = state?.trim.first { $0.app == app }
        let what = t.map { "\($0.n) helper programs holding about \(gb($0.mb))" } ?? "its idle helper programs"
        let text = "Guardian closes \(what). They are programs \(app) started for its threads that have done nothing "
            + "for at least half an hour. \(app) stays open and what you are doing is not interrupted.\n\n"
            + "If you later go back to an older thread and one of its tools does not respond, refresh \(app)."
        if confirm("Trim idle \(app) helpers?", text, button: "Trim") {
            send("trim", ["app": app], note: "Trimming idle \(app) helpers...")
        }
    }

    func perform(_ a: Action) {
        switch a.id {
        case "refresh":
            if let app = a.args["app"] as? String { refreshApp(app) }
        case "trim":
            if let app = a.args["app"] as? String { trimApp(app) }
        case "threads": send("threads", note: "Opening the list of threads...")
        case "second_copy": send("second_copy", a.args, note: "Looking at where your archives live...")
        case "reclaim": send("reclaim", note: "Clearing caches...")
        case "archive": send("archive", note: "Measuring your work folders...")
        case "close_duplicate_tabs": send("close_duplicate_tabs", note: "Asking Chrome for its tabs...")
        case "doctor": send("doctor", note: "Running the check-up...")
        default: send(a.id, a.args, note: "Working...")
        }
    }

    func startHelper() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = ["kickstart", "-k", "gui/\(getuid())/\(helperLabel)"]
        try? p.run()
        sentNote = "Starting the helper..."
        sentAt = Date().timeIntervalSince1970
        for delay in [3.0, 8.0, 20.0] {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in self?.reload() }
        }
    }

    // MARK: menu

    func menuNeedsUpdate(_ menu: NSMenu) {
        reload()
        build(menu, state)
    }

    func build(_ menu: NSMenu, _ state: GState?) {
        menu.removeAllItems()
        let l = look(state)
        let tint: NSColor = l.dot ?? .labelColor

        guard let s = state, !s.helperDown else {
            let head = NSMenuItem()
            head.view = headerView(title: "Guardian's helper is not running",
                                   line: state == nil ? "It has not written its status yet."
                                       : "Last heard from \(ago(state!.ts)).", color: .systemOrange, glyph: .down)
            menu.addItem(head)
            menu.addItem(.separator())
            if missingTools {
                menu.addItem(ClosureItem("Finish setting up (needs Apple's Command Line Tools)\u{2026}") { [weak self] in
                    self?.setUpFromBundleIfNeeded()
                })
            } else if setupUnfinished {
                menu.addItem(ClosureItem("Finish setting up Guardian\u{2026}") { [weak self] in
                    self?.setUpFromBundleIfNeeded()
                })
            } else {
                menu.addItem(ClosureItem("Start it") { [weak self] in self?.startHelper() })
            }
            if !sentNote.isEmpty, Date().timeIntervalSince1970 - sentAt < 60 { menu.addItem(infoItem(sentNote)) }
            menu.addItem(ClosureItem("Open the log folder") { NSWorkspace.shared.open(logsURL) })
            // Where the last update kept the version it replaced: normally Application Support; if
            // that move failed (a full disk), it stayed next to this app under a hidden name.
            let appDir = (Bundle.main.bundlePath as NSString).deletingLastPathComponent
            let kept = [home.appendingPathComponent("Library/Application Support/Guardian/previous/Guardian.app"),
                        URL(fileURLWithPath: appDir).appendingPathComponent(".Guardian-old.app")]
            if let previous = kept.first(where: {
                fm.fileExists(atPath: $0.appendingPathComponent("Contents/Info.plist").path)
                    && !Bundle.main.bundlePath.hasPrefix($0.path) }) {
                menu.addItem(ClosureItem("Go back to the previous version\u{2026}") { [weak self] in
                    self?.goBack(to: previous)
                })
            }
            menu.addItem(.separator())
            menu.addItem(ClosureItem("Quit the menu bar icon") { NSApp.terminate(nil) })
            return
        }

        // ---- header
        var bits: [String] = []
        if s.lagLevel != "none", let rate = s.swapInMBs, rate >= 30 {
            bits.append("\(Int(rate)) MB/s to and from disk")
        } else if s.lagLevel != "none", let rate = s.decompressMBs {
            bits.append("\(Int(rate)) MB/s being squeezed")
        } else if let f = s.freePct {
            bits.append("\(Int(f))% memory free")
        }
        if let u = s.swapUsedMB { bits.append("\(gb(u)) swap") }
        if let d = s.diskFreeGB { bits.append(String(format: "%.0f GB disk free", d)) }
        let head = NSMenuItem()
        head.view = headerView(title: s.headline.isEmpty ? "Guardian" : s.headline,
                               line: bits.joined(separator: "  \u{00B7}  "), color: tint, glyph: l.glyph)
        menu.addItem(head)
        if !s.quiet.isEmpty { menu.addItem(infoItem("Staying quiet while \(s.quiet) is running")) }

        // ---- what just happened
        let now = Date().timeIntervalSince1970
        let updating = s.busy == "menu:update"
        if updating {
            menu.addItem(infoItem("Updating Guardian (a minute or two)..."))
        } else if !s.busy.isEmpty {
            menu.addItem(infoItem("Working: \(s.busy.replacingOccurrences(of: "menu:", with: ""))..."))
        }
        if !s.lastText.isEmpty, now - s.lastTS < 900, s.lastTS >= sentAt - 2 {
            let line = ClosureItem("\(s.lastOK ? "\u{2713}" : "\u{26A0}\u{FE0E}") \(s.lastText)")
            line.isEnabled = false
            line.toolTip = "\(s.lastText) (\(ago(s.lastTS)))"
            menu.addItem(line)
        } else if !sentNote.isEmpty, now - sentAt < 45 {
            menu.addItem(infoItem(sentNote))
        }

        // ---- one click for "that was slow", and whatever the helper is asking right now
        if !s.helperDown {
            for q in s.quick {
                let row: ClosureItem
                if q.children.isEmpty {
                    if isWorking(q.action.id, s) { menu.addItem(workingRow(q.action.label)); continue }
                    row = ClosureItem(q.action.label) { [weak self] in
                        guard let me = self else { return }
                        if q.action.warning.isEmpty || me.confirm(q.action.label, q.action.warning, button: "OK") {
                            me.send(q.action.id, q.action.args, note: "Noted. Looking at the last minute...")
                        }
                    }
                } else {
                    row = ClosureItem(q.action.label)
                    row.isEnabled = true
                    let sub = NSMenu()
                    sub.autoenablesItems = false
                    for c in q.children {
                        sub.addItem(ClosureItem(c.label) { [weak self] in
                            guard let me = self else { return }
                            me.send(c.id, c.args, note: "Noted.")
                        })
                    }
                    row.submenu = sub
                }
                if !q.symbol.isEmpty { row.image = symbol(q.symbol, .secondaryLabelColor) }
                menu.addItem(row)
            }
        }

        // ---- a newer version is published (the helper only looks; nothing is pulled until this click)
        if s.updateBehind > 0 && !updating {
            let n = s.updateBehind
            let row = ClosureItem("Update Guardian (\(n) new change\(n == 1 ? "" : "s"))\u{2026}") { [weak self] in
                guard let me = self else { return }
                let text = s.updateText.isEmpty
                    ? "Guardian fetches the newest version, runs its tests on this Mac, rebuilds this menu bar "
                        + "app and restarts its helper. It takes a minute or two and nothing you are doing "
                        + "is interrupted."
                    : s.updateText
                if me.confirm("Update Guardian?", text, button: "Update") {
                    me.send("update", note: "Updating Guardian (a minute or two)...")
                }
            }
            row.image = symbol("arrow.down.circle.fill", .systemBlue)
            menu.addItem(row)
        }

        // ---- needs attention
        if !s.issues.isEmpty {
            menu.addItem(.separator())
            menu.addItem(sectionTitle("Needs a look"))
            for issue in s.issues {
                let title = issue.action == nil ? issue.title : "\(issue.title)"
                let row: ClosureItem
                if let a = issue.action, isWorking(a.id, s) {
                    row = workingRow(title)
                } else if let a = issue.action {
                    row = ClosureItem(title) { [weak self] in self?.perform(a) }
                } else {
                    row = ClosureItem(title)
                    row.isEnabled = false
                }
                if row.image == nil { switch issue.severity {
                case "crit": row.image = symbol("exclamationmark.octagon.fill", .systemRed)
                case "warn": row.image = symbol("exclamationmark.triangle.fill", .systemOrange)
                default: row.image = symbol("lightbulb.fill", .systemTeal)
                } }
                let hint = issue.action.map { "\($0.label). " } ?? ""
                let under = detailLines(row, hint + issue.detail)
                row.toolTip = hint + issue.detail
                menu.addItem(row)
                under.forEach { menu.addItem($0) }
            }
        }

        // ---- memory
        menu.addItem(.separator())
        menu.addItem(sectionTitle("Using the most memory"))
        for t in s.top.prefix(s.advanced ? 5 : 3) {
            let names = ["agent:claude": "Claude Code", "agent:codex": "Codex (command line)"]
            var shown = names[t.key] ?? t.key.replacingOccurrences(of: "agent:", with: "")
            if shown.hasSuffix(" helpers (MCP servers)") {      // work an AI app started: scripts, tools, servers
                shown = "Jobs started by " + shown.replacingOccurrences(of: " helpers (MCP servers)", with: "")
            }
            menu.addItem(infoItem(shown,
                                  String(format: "%.1f GB", t.gb)))
            if t.vm > 0, s.advanced {       // an app's virtual machine is easy to miss: it runs as a system service
                menu.addItem(infoItem("    of which its virtual machine", String(format: "%.1f GB", t.vm)))
            }
        }

        // ---- fix it now
        menu.addItem(.separator())
        menu.addItem(sectionTitle("Fix it now"))
        for t in s.trim where t.mb >= 100 {
            let app = t.app
            menu.addItem(ClosureItem("Trim idle \(app) helpers (\(gb(t.mb)))\u{2026}") { [weak self] in
                self?.trimApp(app)
            })
        }
        for app in s.refreshable {
            menu.addItem(ClosureItem("Refresh \(app)\u{2026}") { [weak self] in self?.refreshApp(app) })
        }
        if s.chromeRunning {
            menu.addItem(ClosureItem("Close duplicate Chrome tabs") { [weak self] in
                self?.send("close_duplicate_tabs", note: "Asking Chrome for its tabs...")
            })
        }
        menu.addItem(ClosureItem("Clear rebuildable caches") { [weak self] in
            self?.send("reclaim", note: "Clearing caches...")
        })
        menu.addItem(ClosureItem("Free up disk space\u{2026}") { [weak self] in
            self?.send("free_space", note: "Measuring the biggest things on the disk (about a minute)...")
        })
        if s.advanced {
            menu.addItem(ClosureItem("Move old work folders to a drive\u{2026}") { [weak self] in
                self?.send("archive", note: "Measuring your work folders...")
            })
        }

        // ---- pause
        menu.addItem(.separator())
        if s.paused {
            menu.addItem(ClosureItem("Resume Guardian") { [weak self] in self?.send("resume", note: "Resuming...") })
        } else {
            let pause = NSMenuItem(title: "Pause Guardian", action: nil, keyEquivalent: "")
            let sub = NSMenu()
            sub.autoenablesItems = false
            for (label, minutes) in [("For 30 minutes", 30), ("For 1 hour", 60), ("For 3 hours", 180),
                                     ("Until tomorrow", 1440)] {
                sub.addItem(ClosureItem(label) { [weak self] in
                    self?.send("pause", ["minutes": minutes], note: "Pausing...")
                })
            }
            pause.submenu = sub
            menu.addItem(pause)
        }

        // ---- settings
        let settings = NSMenuItem(title: "Settings", action: nil, keyEquivalent: "")
        let sm = NSMenu()
        sm.autoenablesItems = false
        func choice(_ title: String, _ on: Bool, _ key: String, _ value: Any, extra: [String: Any] = [:]) {
            sm.addItem(ClosureItem(title, checked: on) { [weak self] in
                var args: [String: Any] = ["key": key, "value": value]
                for (k, v) in extra { args[k] = v }
                self?.send("set", args, note: "Saving...")
            })
        }
        sm.addItem(sectionTitle("Guardian should"))
        choice("Fix safe things on its own (autopilot)", s.mode == "act", "mode", "act")
        choice("Only tell me", s.mode == "nudge", "mode", "nudge")
        choice("Just keep a diary", s.mode == "observe", "mode", "observe")
        sm.addItem(.separator())
        sm.addItem(sectionTitle("When Claude or ChatGPT has grown and sits idle"))
        choice("Refresh it by itself while I am away", s.refreshAuto, "refresh_auto", true)
        choice("Ask me first", !s.refreshAuto, "refresh_auto", false)
        sm.addItem(.separator())
        sm.addItem(sectionTitle("Notify me"))
        choice("Only when it is serious", s.notify && s.notifyLevel != "all", "notifications", "important")
        choice("Whenever memory is tight", s.notify && s.notifyLevel == "all", "notifications", "all")
        choice("Never", !s.notify, "notifications", "none")
        if s.advanced {
        for (app, mode) in s.refreshModes.sorted(by: { $0.key < $1.key }) {
            sm.addItem(.separator())
            sm.addItem(sectionTitle("When \(app) grows"))
            choice("Ask me first", mode == "ask", "refresh", "ask", extra: ["app": app])
            choice("Refresh it when it is idle and I am away", mode == "auto", "refresh", "auto", extra: ["app": app])
            choice("Leave it alone", mode == "never", "refresh", "never", extra: ["app": app])
        }
        sm.addItem(.separator())
        sm.addItem(sectionTitle("When memory fills up fast"))
        choice("Trim idle helpers on its own", s.trimAuto, "trim_auto", true)
        choice("Only show the dot", !s.trimAuto, "trim_auto", false)
        sm.addItem(.separator())
        choice("Offer to move old work folders to a drive", s.archiveOffer, "archive_offer", !s.archiveOffer)
        }
        sm.addItem(.separator())
        choice("Show advanced settings and tools", s.advanced, "menu_advanced", !s.advanced)
        settings.submenu = sm
        menu.addItem(settings)

        // ---- look
        menu.addItem(.separator())
        menu.addItem(ClosureItem("Today's report") { [weak self] in self?.send("report", note: "Opening the report...") })
        menu.addItem(ClosureItem("Run a check-up") { [weak self] in self?.send("doctor", note: "Running the check-up...") })
        if s.advanced {
        menu.addItem(ClosureItem("Agent threads and their size") { [weak self] in
            self?.send("threads", note: "Opening the list of threads...")
        })
        menu.addItem(ClosureItem("Start a fresh thread from a long one\u{2026}") { [weak self] in
            self?.send("handoff", note: "Opening the steps for a fresh thread...")
        })
        menu.addItem(ClosureItem("Ask the AI what is slowing this Mac\u{2026}") { [weak self] in
            guard let me = self else { return }
            if me.confirm("Ask the AI for a diagnosis?",
                          "Guardian hands today's diary to Claude Code or Codex on this Mac and opens the answer. "
                              + "It takes a few minutes.", button: "Ask") {
                me.send("diagnose", note: "Asking the AI (a few minutes)...")
            }
        })
        menu.addItem(ClosureItem("Open the log folder") { NSWorkspace.shared.open(logsURL) })
        }
        if !s.extra.isEmpty {       // what used to need Terminal; the helper decides what is listed
            let more = NSMenuItem(title: "This Mac's Guardian", action: nil, keyEquivalent: "")
            let mm = NSMenu()
            mm.autoenablesItems = false
            for a in s.extra {
                if a.id != "set" && isWorking(a.id, s) { mm.addItem(workingRow(a.label)); continue }
                mm.addItem(ClosureItem(a.label, checked: a.busy) { [weak self] in
                    guard let me = self else { return }
                    if a.warning.isEmpty || me.confirm(a.label, a.warning, button: "OK") {
                        me.send(a.id, a.args, note: "Working...")
                    }
                })
            }
            more.submenu = mm
            menu.addItem(more)
        }
        menu.addItem(.separator())
        let about = infoItem(s.version.isEmpty ? "Guardian" : "Guardian \(s.version)",
                             (s.advanced ? "advanced" : "basic") + (s.installShort.isEmpty ? "" : " \u{00B7} Mac \(s.installShort)"))
        menu.addItem(about)
        menu.addItem(ClosureItem("Quit the menu bar icon") { NSApp.terminate(nil) })
    }
}

// MARK: - Command line checks (no menu bar needed)

func dump(_ menu: NSMenu, _ indent: String = "") {
    for item in menu.items {
        if item.isSeparatorItem { print("\(indent)--------"); continue }
        var line = item.title.isEmpty ? (item.attributedTitle?.string ?? "") : item.title
        if let v = item.view {
            line = "[" + v.subviews.compactMap { ($0 as? NSTextField)?.stringValue }.joined(separator: " | ") + "]"
        }
        line = line.replacingOccurrences(of: "\t", with: "  ....  ")
        var marks = item.state == .on ? "(x) " : ""
        if !item.isEnabled && item.view == nil { marks += "(info) " }
        print("\(indent)\(marks)\(line)")
        #if compiler(>=5.10)
        if #available(macOS 14.4, *), let sub = item.subtitle, !sub.isEmpty { print("\(indent)      \(sub)") }
        #endif
        if let sub = item.submenu { dump(sub, indent + "    ") }
    }
}

let argv = CommandLine.arguments
if argv.count >= 4, argv[1] == "--icon", let px = Int(argv[3]) {
    guard let data = pngData(width: px, height: px, drawAppIcon) else { exit(1) }
    try data.write(to: URL(fileURLWithPath: argv[2]))
    exit(0)
}
if argv.count >= 3, argv[1] == "--render" {
    let out = URL(fileURLWithPath: argv[2], isDirectory: true)
    try fm.createDirectory(at: out, withIntermediateDirectories: true)
    try pngData(width: 512, height: 512, drawAppIcon)?.write(to: out.appendingPathComponent("app-icon.png"))
    // every menu bar state, on a light and on a dark bar, six times life size
    let cases: [(String, Glyph, NSColor?)] = [("all-good", .normal, nil), ("needs-a-look", .normal, .systemOrange),
                                              ("critical", .critical, .systemRed), ("paused", .paused, nil),
                                              ("helper-down", .down, .systemOrange)]
    let cell = 150, scale: CGFloat = 6
    let sheet = pngData(width: cell * cases.count, height: cell * 2) { _ in
        for (row, dark) in [false, true].enumerated() {
            for (col, c) in cases.enumerated() {
                let box = NSRect(x: col * cell, y: (1 - row) * cell, width: cell, height: cell)
                (dark ? rgb(38, 40, 46) : rgb(236, 236, 238)).setFill()
                box.fill()
                let g = NSRect(x: box.minX + 12, y: box.midY - 9 * scale, width: 18 * scale, height: 18 * scale)
                drawGlyph(c.1, in: g, color: dark ? .white : rgb(30, 30, 32))
                if let dot = c.2 {
                    dot.setFill()
                    NSBezierPath(ovalIn: NSRect(x: g.maxX + 2, y: g.midY + 6, width: 4.6 * scale / 1.6,
                                                height: 4.6 * scale / 1.6)).fill()
                }
            }
        }
    }
    try sheet?.write(to: out.appendingPathComponent("menu-bar-states.png"))
    print("wrote \(out.path)/app-icon.png and menu-bar-states.png")
    exit(0)
}
if argv.count >= 2, argv[1] == "--menu" {
    let url = argv.count >= 3 ? URL(fileURLWithPath: argv[2]) : stateURL
    let d = AppDelegate()
    let s = loadState(url)
    let l = d.look(s)
    print("icon: \(l.glyph)\(l.dot == nil ? "" : " + dot")   tooltip: \(l.tip)")
    let m = NSMenu()
    d.build(m, s)
    dump(m)
    exit(0)
}

// One shield only. Opened a second time (from the Applications folder while the login copy is
// running), the new one leaves at once; launchd does not restart a clean exit.
if let bundleID = Bundle.main.bundleIdentifier {
    // by process, not by count: before the app object exists this process is not in the list yet
    // (found on a build machine: the second copy counted one, took it for itself, and stayed)
    func others() -> Int {
        let me = ProcessInfo.processInfo.processIdentifier
        return NSRunningApplication.runningApplications(withBundleIdentifier: bundleID)
            .filter { $0.processIdentifier != me }.count
    }
    if others() > 0 {
        Thread.sleep(forTimeInterval: 3)        // an update replaces the old one: give it time to leave
        if others() > 0 { exit(0) }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
signal(SIGUSR1, SIG_IGN)
let checkSignal = DispatchSource.makeSignalSource(signal: SIGUSR1, queue: .main)
checkSignal.setEventHandler { delegate.snapshot() }
checkSignal.resume()
app.setActivationPolicy(.accessory)
app.run()
