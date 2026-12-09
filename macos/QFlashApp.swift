import AppKit
import Foundation
import SwiftUI

// MARK: - Models

enum CheckpointOption: String, CaseIterable, Identifiable {
    case mixed48 = "mixed-4-8bit"
    case fourBit = "4-bit"

    var id: String { rawValue }

    var label: String {
        switch self {
        case .mixed48: return "Qwen3.8-Flash (Mixed 4/8-bit)"
        case .fourBit: return "Qwen3.8-Flash (4-bit)"
        }
    }

    var shortName: String {
        switch self {
        case .mixed48: return "yomie4343 · 74.4 GB"
        case .fourBit: return "ddalcu · 72.5 GB"
        }
    }

    var path: String {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        switch self {
        case .mixed48:
            return "\(home)/.mlx-serve/models/yomie4343/Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit"
        case .fourBit:
            return "\(home)/.mlx-serve/models/ddalcu/Qwen3.8-Flash-Next-MLX-Serve-4bit"
        }
    }
}

struct MessageMetrics: Equatable {
    var prefillTokS: Double = 0
    var decodeTokS: Double = 0
    var ttftMs: Double = 0
    var promptTokens: Int = 0
    var completionTokens: Int = 0
    var mtpK: Int = 3
    var mtpAcceptancePct: Double = 0
    var avgTokRound: Double = 1
    var engramHits: UInt64 = 0
    var engramMisses: UInt64 = 0
}

struct ChatMessage: Identifiable, Equatable {
    let id = UUID()
    let role: String // "user" or "assistant"
    var content: String
    var metrics: MessageMetrics? = nil
    var isStreaming: Bool = false
}

enum EngineStatus: Equatable {
    case stopped
    case starting(String)
    case warming(String)
    case ready
    case error(String)

    var label: String {
        switch self {
        case .stopped: return "Engine Stopped"
        case .starting(let s): return s
        case .warming(let s): return s
        case .ready: return "Ready · M1 Ultra"
        case .error(let e): return "Error: \(e)"
        }
    }

    var isReady: Bool {
        if case .ready = self { return true }
        return false
    }
}

// MARK: - Engine Controller

@MainActor
final class QFlashViewModel: ObservableObject {
    @Published var messages: [ChatMessage] = []
    @Published var inputText: String = ""
    @Published var isGenerating: Bool = false
    @Published var status: EngineStatus = .stopped
    @Published var selectedCheckpoint: CheckpointOption = .mixed48
    @Published var mtpK: Int = 3
    @Published var maxTokens: Int = 512
    @Published var enableThinking: Bool = false
    @Published var mappedGB: Double = 0
    @Published var loadMs: Double = 0
    @Published var warmMs: Double = 0
    @Published var totalEngramHits: UInt64 = 0
    @Published var totalEngramMisses: UInt64 = 0
    @Published var lastMetrics: MessageMetrics? = nil
    @Published var liveDecodeTokS: Double = 0
    @Published var serverPort: Int = 8080

    private var serverProcess: Process?
    private var managedByUs = false
    private var pollTimer: Timer?
    private var activeTask: Task<Void, Never>?

    static var projectRoot: String {
        if let env = ProcessInfo.processInfo.environment["QFLASH_ROOT"], !env.isEmpty {
            return env
        }
        return Bundle.main.bundleURL.deletingLastPathComponent().path
    }

    let engineBinary = "\(QFlashViewModel.projectRoot)/qflash"
    let kernelDir = "\(QFlashViewModel.projectRoot)/src"
    let showcasePath = "\(QFlashViewModel.projectRoot)/showcase.html"
    let mlxBaselineTokS: Double = 43.7

    var baseURL: String { "http://127.0.0.1:\(serverPort)" }

    init() {
        startHealthPolling()
        Task {
            await connectOrStartServer()
        }
    }

    func shutdownIfManaged() {
        pollTimer?.invalidate()
        activeTask?.cancel()
        if managedByUs, let proc = serverProcess, proc.isRunning {
            proc.terminate()
        }
    }

    func connectOrStartServer() async {
        if await checkHealthOnce() {
            return
        }
        launchManagedServer()
    }

    func restartServer() {
        stopGeneration()
        if managedByUs, let proc = serverProcess, proc.isRunning {
            proc.terminate()
            proc.waitUntilExit()
        }
        serverProcess = nil
        managedByUs = false
        status = .starting("Restarting qflash with \(selectedCheckpoint.rawValue)...")
        launchManagedServer()
    }

    private func launchManagedServer() {
        guard FileManager.default.isExecutableFile(atPath: engineBinary) else {
            status = .error("qflash binary not found at \(engineBinary)")
            return
        }
        status = .starting("Launching qflash bare-metal engine...")
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: engineBinary)
        proc.arguments = [
            "--serve",
            "--port", "\(serverPort)",
            "--model", selectedCheckpoint.path,
            "--kernel-dir", kernelDir,
            "--showcase", showcasePath,
            "--mtp", "\(mtpK)"
        ]
        proc.standardOutput = FileHandle.nullDevice
        proc.standardError = FileHandle.nullDevice
        proc.terminationHandler = { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                if self.managedByUs {
                    self.status = .stopped
                }
            }
        }
        do {
            try proc.run()
            self.serverProcess = proc
            self.managedByUs = true
        } catch {
            self.status = .error(error.localizedDescription)
        }
    }

    private func startHealthPolling() {
        pollTimer?.invalidate()
        pollTimer = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in
            Task { @MainActor [weak self] in
                _ = await self?.checkHealthOnce()
            }
        }
    }

    @discardableResult
    func checkHealthOnce() async -> Bool {
        guard let url = URL(string: "\(baseURL)/health") else { return false }
        var req = URLRequest(url: url)
        req.timeoutInterval = 1.5
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return false }
            guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] else { return false }
            let st = json["status"] as? String ?? "loading"
            let stage = json["stage"] as? String ?? "Loading..."
            mappedGB = json["mapped_gb"] as? Double ?? 0
            loadMs = json["load_ms"] as? Double ?? 0
            warmMs = json["warm_ms"] as? Double ?? 0
            if let eh = json["engram_hits"] as? NSNumber { totalEngramHits = eh.uint64Value }
            if let em = json["engram_misses"] as? NSNumber { totalEngramMisses = em.uint64Value }

            switch st {
            case "ready": status = .ready
            case "warming": status = .warming(stage)
            case "loading": status = .starting(stage)
            default: status = .error(stage)
            }
            return true
        } catch {
            if !managedByUs {
                status = .stopped
            }
            return false
        }
    }

    func newChat() {
        stopGeneration()
        messages.removeAll()
        liveDecodeTokS = 0
    }

    func stopGeneration() {
        activeTask?.cancel()
        activeTask = nil
        isGenerating = false
        if let lastIdx = messages.indices.last, messages[lastIdx].isStreaming {
            messages[lastIdx].isStreaming = false
        }
    }

    func sendPrompt(_ customPrompt: String? = nil) {
        let text = (customPrompt ?? inputText).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, status.isReady, !isGenerating else { return }
        if customPrompt == nil { inputText = "" }

        messages.append(ChatMessage(role: "user", content: text))
        let historyPayload: [[String: String]] = messages.map { ["role": $0.role, "content": $0.content] }

        messages.append(ChatMessage(role: "assistant", content: "", isStreaming: true))
        let assistantIdx = messages.count - 1
        isGenerating = true
        liveDecodeTokS = 0

        let reqMtpK = self.mtpK
        let reqMaxTokens = self.maxTokens
        let reqThinking = self.enableThinking
        let endpoint = "\(baseURL)/v1/chat/completions"

        activeTask = Task {
            defer {
                isGenerating = false
                if assistantIdx < messages.count {
                    messages[assistantIdx].isStreaming = false
                }
            }
            guard let url = URL(string: endpoint) else { return }
            var req = URLRequest(url: url)
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.timeoutInterval = 300

            let payload: [String: Any] = [
                "model": selectedCheckpoint.rawValue,
                "messages": historyPayload,
                "max_tokens": reqMaxTokens,
                "stream": true,
                "mtp_k": reqMtpK,
                "enable_thinking": reqThinking
            ]
            req.httpBody = try? JSONSerialization.data(withJSONObject: payload)

            let startTime = Date()
            var firstTokenTime: Date? = nil
            var streamedChunks = 0

            do {
                let (bytes, response) = try await URLSession.shared.bytes(for: req)
                guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                    if assistantIdx < messages.count {
                        messages[assistantIdx].content = "Server returned an error. Ensure qflash is Ready."
                    }
                    return
                }

                for try await line in bytes.lines {
                    if Task.isCancelled { break }
                    guard line.hasPrefix("data: ") else { continue }
                    let payloadStr = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
                    if payloadStr == "[DONE]" { break }
                    guard let data = payloadStr.data(using: .utf8),
                          let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }

                    if let choices = obj["choices"] as? [[String: Any]],
                       let delta = choices.first?["delta"] as? [String: Any],
                       let piece = delta["content"] as? String {
                        if firstTokenTime == nil { firstTokenTime = Date() }
                        streamedChunks += 1
                        if assistantIdx < messages.count {
                            messages[assistantIdx].content += piece
                        }
                        if let ft = firstTokenTime {
                            let dt = Date().timeIntervalSince(ft)
                            if dt > 0.15 {
                                liveDecodeTokS = Double(streamedChunks) / dt
                            }
                        }
                    }

                    if let qm = obj["qflash_metrics"] as? [String: Any] {
                        var m = MessageMetrics()
                        m.prefillTokS = qm["prefill_tok_s"] as? Double ?? 0
                        m.decodeTokS = qm["decode_tok_s"] as? Double ?? 0
                        m.ttftMs = qm["ttft_ms"] as? Double ?? (Date().timeIntervalSince(startTime) * 1000.0)
                        m.promptTokens = qm["prefill_tokens"] as? Int ?? 0
                        m.completionTokens = qm["completion_tokens"] as? Int ?? 0
                        m.mtpK = qm["mtp_k"] as? Int ?? reqMtpK
                        m.mtpAcceptancePct = qm["mtp_acceptance_pct"] as? Double ?? 0
                        m.avgTokRound = qm["avg_tok_round"] as? Double ?? 1
                        if let eh = qm["engram_hits"] as? NSNumber { m.engramHits = eh.uint64Value }
                        if let em = qm["engram_misses"] as? NSNumber { m.engramMisses = em.uint64Value }
                        if assistantIdx < messages.count {
                            messages[assistantIdx].metrics = m
                        }
                        lastMetrics = m
                        liveDecodeTokS = m.decodeTokS
                    }
                }
            } catch {
                if !Task.isCancelled && assistantIdx < messages.count && messages[assistantIdx].content.isEmpty {
                    messages[assistantIdx].content = "Request interrupted: \(error.localizedDescription)"
                }
            }
            _ = await checkHealthOnce()
        }
    }

    func openShowcase() {
        let url = URL(fileURLWithPath: showcasePath)
        NSWorkspace.shared.open(url)
    }
}

// MARK: - Views

struct StatusDot: View {
    let status: EngineStatus
    @State private var pulse = false

    var color: Color {
        switch status {
        case .ready: return Color(red: 0.12, green: 0.62, blue: 0.42)
        case .starting, .warming: return Color(red: 0.88, green: 0.52, blue: 0.14)
        case .stopped: return .secondary
        case .error: return .red
        }
    }

    var body: some View {
        Circle()
            .fill(color)
            .frame(width: 8, height: 8)
            .opacity(pulse ? 0.45 : 1.0)
            .onAppear {
                if case .starting = status { startPulse() }
                if case .warming = status { startPulse() }
            }
            .onChange(of: status) { _, newVal in
                switch newVal {
                case .starting, .warming: startPulse()
                default: pulse = false
                }
            }
    }

    private func startPulse() {
        withAnimation(.easeInOut(duration: 0.9).repeatForever(autoreverses: true)) {
            pulse = true
        }
    }
}

struct MetricTile: View {
    let title: String
    let value: String
    let sub: String
    var accent: Color = .primary

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .font(.caption2)
                .foregroundStyle(.secondary)
            Text(value)
                .font(.system(.title3, design: .rounded, weight: .semibold))
                .monospacedDigit()
                .foregroundStyle(accent)
            if !sub.isEmpty {
                Text(sub)
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 8))
    }
}

struct FormattedMessageBody: View {
    let text: String

    struct Segment: Identifiable {
        let id = UUID()
        let isCode: Bool
        let lang: String
        let body: String
    }

    private var segments: [Segment] {
        var result: [Segment] = []
        let parts = text.components(separatedBy: "```")
        for (idx, part) in parts.enumerated() {
            if idx % 2 == 0 {
                let trimmed = part.trimmingCharacters(in: .newlines)
                if !trimmed.isEmpty {
                    result.append(Segment(isCode: false, lang: "", body: trimmed))
                }
            } else {
                var lines = part.components(separatedBy: "\n")
                let lang = lines.first?.trimmingCharacters(in: .whitespaces) ?? ""
                if !lines.isEmpty { lines.removeFirst() }
                let code = lines.joined(separator: "\n").trimmingCharacters(in: .newlines)
                if !code.isEmpty {
                    result.append(Segment(isCode: true, lang: lang, body: code))
                }
            }
        }
        if result.isEmpty && !text.isEmpty {
            result.append(Segment(isCode: false, lang: "", body: text))
        }
        return result
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(segments) { seg in
                if seg.isCode {
                    VStack(alignment: .leading, spacing: 0) {
                        HStack {
                            Text(seg.lang.isEmpty ? "code" : seg.lang)
                                .font(.caption2.monospaced())
                                .foregroundStyle(.secondary)
                            Spacer()
                            Button {
                                NSPasteboard.general.clearContents()
                                NSPasteboard.general.setString(seg.body, forType: .string)
                            } label: {
                                Label("Copy", systemImage: "doc.on.doc")
                                    .font(.caption2)
                            }
                            .buttonStyle(.borderless)
                        }
                        .padding(.horizontal, 10)
                        .padding(.vertical, 6)
                        .background(Color.primary.opacity(0.05))

                        ScrollView(.horizontal, showsIndicators: false) {
                            Text(seg.body)
                                .font(.system(size: 12.5, design: .monospaced))
                                .textSelection(.enabled)
                                .padding(10)
                        }
                    }
                    .background(Color(nsColor: .textBackgroundColor))
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                    .overlay(
                        RoundedRectangle(cornerRadius: 8)
                            .stroke(Color.primary.opacity(0.1), lineWidth: 1)
                    )
                } else {
                    Text(LocalizedStringKey(seg.body))
                        .font(.system(size: 14))
                        .lineSpacing(4)
                        .textSelection(.enabled)
                }
            }
        }
    }
}

struct MessageRow: View {
    let msg: ChatMessage
    let mlxBaseline: Double

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            if msg.role == "user" {
                Spacer(minLength: 80)
                Text(msg.content)
                    .font(.system(size: 14))
                    .lineSpacing(3)
                    .textSelection(.enabled)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(Color.accentColor.opacity(0.14), in: RoundedRectangle(cornerRadius: 12))
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 6) {
                        Text("QFlash")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        if msg.isStreaming {
                            ProgressView()
                                .controlSize(.mini)
                        }
                    }

                    if msg.content.isEmpty && msg.isStreaming {
                        Text("Prefilling on M1 Ultra...")
                            .font(.callout)
                            .foregroundStyle(.secondary)
                    } else {
                        FormattedMessageBody(text: msg.content)
                    }

                    if let m = msg.metrics {
                        let gainPct = ((m.decodeTokS - mlxBaseline) / mlxBaseline) * 100.0
                        HStack(spacing: 12) {
                            Label(String(format: "%.1f tok/s", m.decodeTokS), systemImage: "bolt.fill")
                                .foregroundStyle(Color(red: 0.10, green: 0.56, blue: 0.38))
                            Text(String(format: "Prefill %.0f tok/s", m.prefillTokS))
                            if m.mtpK > 0 {
                                Text(String(format: "MTP-K%d %.0f%% (%.2fx)", m.mtpK, m.mtpAcceptancePct, m.avgTokRound))
                            } else {
                                Text("MTP Off")
                            }
                            Text(String(format: "TTFT %.0f ms", m.ttftMs))
                            if gainPct > 0 {
                                Text(String(format: "+%.0f%% vs mlx-serve", gainPct))
                                    .fontWeight(.medium)
                                    .foregroundStyle(Color(red: 0.10, green: 0.56, blue: 0.38))
                            }
                        }
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(.secondary)
                        .padding(.top, 2)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                Spacer(minLength: 40)
            }
        }
    }
}

struct ContentView: View {
    @ObservedObject var vm: QFlashViewModel
    @FocusState private var composerFocused: Bool

    let samplePrompts: [(String, String)] = [
        ("C++ Fibonacci", "Write a clean C++ function to compute the nth Fibonacci number iteratively, then explain its time and space complexity."),
        ("UltraFusion", "Explain Apple Silicon UltraFusion in 3 concise bullet points."),
        ("Gated DeltaNet", "Briefly explain how Gated DeltaNet combines recurrent linear attention with delta-rule state updates."),
        ("Metal Optimization", "Give 3 concrete tips for saturating 800 GB/s unified memory bandwidth in Metal compute shaders on Apple M1 Ultra.")
    ]

    var body: some View {
        NavigationSplitView {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    // Engine Status Header
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 8) {
                            StatusDot(status: vm.status)
                            Text(vm.status.label)
                                .font(.callout.weight(.semibold))
                                .lineLimit(2)
                        }
                        if vm.mappedGB > 0 {
                            Text(String(format: "%.2f GB zero-copy mmap · 0 MB Engram RAM", vm.mappedGB))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 10))

                    // Model Picker
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Checkpoint")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        Picker("Checkpoint", selection: $vm.selectedCheckpoint) {
                            ForEach(CheckpointOption.allCases) { opt in
                                Text(opt.rawValue).tag(opt)
                            }
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                        Text(vm.selectedCheckpoint.shortName)
                            .font(.caption)
                            .foregroundStyle(.secondary)

                        Button {
                            vm.restartServer()
                        } label: {
                            Label("Load / Restart Engine", systemImage: "arrow.clockwise")
                                .frame(maxWidth: .infinity)
                        }
                        .controlSize(.small)
                    }

                    Divider()

                    // Decoding Controls
                    VStack(alignment: .leading, spacing: 10) {
                        Text("MTP Speculation Depth")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        Picker("MTP K", selection: $vm.mtpK) {
                            Text("Off").tag(0)
                            Text("K=1").tag(1)
                            Text("K=2").tag(2)
                            Text("K=3").tag(3)
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()

                        HStack {
                            Text("Max Tokens")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text("\(vm.maxTokens)")
                                .font(.caption.monospacedDigit())
                        }
                        Slider(value: Binding(
                            get: { Double(vm.maxTokens) },
                            set: { vm.maxTokens = Int($0) }
                        ), in: 128...2048, step: 64)

                        Toggle("Thinking Mode (<think>)", isOn: $vm.enableThinking)
                            .font(.caption)
                    }

                    Divider()

                    // Live Telemetry
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Live Telemetry")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)

                        let decodeVal = vm.isGenerating && vm.liveDecodeTokS > 0
                            ? vm.liveDecodeTokS
                            : (vm.lastMetrics?.decodeTokS ?? 0)
                        let gainPct = decodeVal > 0 ? ((decodeVal - vm.mlxBaselineTokS) / vm.mlxBaselineTokS) * 100.0 : 0

                        LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                            MetricTile(
                                title: "Decode",
                                value: decodeVal > 0 ? String(format: "%.1f", decodeVal) : "—",
                                sub: gainPct > 0 ? String(format: "+%.0f%% vs mlx", gainPct) : "tok/s",
                                accent: Color(red: 0.10, green: 0.56, blue: 0.38)
                            )
                            MetricTile(
                                title: "Prefill",
                                value: (vm.lastMetrics?.prefillTokS ?? 0) > 0
                                    ? String(format: "%.0f", vm.lastMetrics!.prefillTokS) : "—",
                                sub: "tok/s"
                            )
                            MetricTile(
                                title: "MTP Accept",
                                value: (vm.lastMetrics?.mtpAcceptancePct ?? 0) > 0
                                    ? String(format: "%.0f%%", vm.lastMetrics!.mtpAcceptancePct) : "—",
                                sub: (vm.lastMetrics?.avgTokRound ?? 0) > 1
                                    ? String(format: "%.2f tok/rd", vm.lastMetrics!.avgTokRound) : "lossless"
                            )
                            MetricTile(
                                title: "Engram SSD",
                                value: (vm.totalEngramHits + vm.totalEngramMisses) > 0
                                    ? String(format: "%.0f%%", Double(vm.totalEngramHits) * 100.0 / Double(vm.totalEngramHits + vm.totalEngramMisses))
                                    : "—",
                                sub: "hot-cache hit"
                            )
                        }
                    }

                    Divider()

                    // Quick Test Prompts
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Quick Tests")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        ForEach(samplePrompts, id: \.0) { title, prompt in
                            Button {
                                vm.sendPrompt(prompt)
                            } label: {
                                HStack {
                                    Text(title)
                                        .font(.caption)
                                    Spacer()
                                    Image(systemName: "arrow.up.right")
                                        .font(.caption2)
                                        .foregroundStyle(.tertiary)
                                }
                                .padding(.horizontal, 8)
                                .padding(.vertical, 5)
                            }
                            .buttonStyle(.plain)
                            .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 6))
                            .disabled(!vm.status.isReady || vm.isGenerating)
                        }
                    }

                    Button {
                        vm.openShowcase()
                    } label: {
                        Label("Open Benchmark Showcase", systemImage: "chart.bar.xaxis")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                    .controlSize(.regular)
                    .padding(.top, 4)
                }
                .padding(14)
            }
            .navigationSplitViewColumnWidth(min: 250, ideal: 270, max: 310)
        } detail: {
            VStack(spacing: 0) {
                // Messages Area
                ScrollViewReader { proxy in
                    ScrollView {
                        if vm.messages.isEmpty {
                            VStack(spacing: 14) {
                                Spacer(minLength: 90)
                                Text("QFlash Engine")
                                    .font(.system(size: 28, weight: .bold, design: .rounded))
                                Text("Bare-metal Metal 4 engine for Qwen3.8-Flash-Next on Apple M1 Ultra.\nLossless native MTP speculative decoding · Zero-RAM 32 GB Engram SSD streaming.")
                                    .font(.callout)
                                    .foregroundStyle(.secondary)
                                    .multilineTextAlignment(.center)
                                    .frame(maxWidth: 480)

                                HStack(spacing: 10) {
                                    ForEach(samplePrompts.prefix(3), id: \.0) { title, prompt in
                                        Button(title) {
                                            vm.sendPrompt(prompt)
                                        }
                                        .buttonStyle(.bordered)
                                        .disabled(!vm.status.isReady || vm.isGenerating)
                                    }
                                }
                                .padding(.top, 6)
                                Spacer()
                            }
                            .frame(maxWidth: .infinity)
                            .padding(24)
                        } else {
                            LazyVStack(alignment: .leading, spacing: 20) {
                                ForEach(vm.messages) { msg in
                                    MessageRow(msg: msg, mlxBaseline: vm.mlxBaselineTokS)
                                        .id(msg.id)
                                }
                            }
                            .padding(.horizontal, 24)
                            .padding(.vertical, 20)
                        }
                    }
                    .onChange(of: vm.messages.last?.content) { _, _ in
                        if let last = vm.messages.last {
                            proxy.scrollTo(last.id, anchor: .bottom)
                        }
                    }
                }

                Divider()

                // Composer
                HStack(alignment: .bottom, spacing: 10) {
                    TextField(
                        vm.status.isReady ? "Ask Qwen3.8-Flash-Next on M1 Ultra..." : "Waiting for engine warm-up...",
                        text: $vm.inputText,
                        axis: .vertical
                    )
                    .textFieldStyle(.plain)
                    .font(.system(size: 14))
                    .lineLimit(1...6)
                    .focused($composerFocused)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 9)
                    .background(Color(nsColor: .controlBackgroundColor), in: RoundedRectangle(cornerRadius: 10))
                    .onSubmit {
                        if !NSEvent.modifierFlags.contains(.shift) {
                            vm.sendPrompt()
                        }
                    }
                    .disabled(!vm.status.isReady || vm.isGenerating)

                    if vm.isGenerating {
                        Button {
                            vm.stopGeneration()
                        } label: {
                            Image(systemName: "stop.fill")
                                .frame(width: 28, height: 28)
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(.red)
                        .help("Stop generation")
                    } else {
                        Button {
                            vm.sendPrompt()
                        } label: {
                            Image(systemName: "arrow.up")
                                .fontWeight(.semibold)
                                .frame(width: 28, height: 28)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(!vm.status.isReady || vm.inputText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                        .help("Send message (Return)")
                    }
                }
                .padding(.horizontal, 18)
                .padding(.vertical, 12)
                .background(Color(nsColor: .windowBackgroundColor))
            }
            .toolbar {
                ToolbarItemGroup(placement: .automatic) {
                    Button {
                        vm.newChat()
                    } label: {
                        Label("New Chat", systemImage: "square.and.pencil")
                    }
                    .keyboardShortcut("n", modifiers: .command)

                    Button {
                        vm.openShowcase()
                    } label: {
                        Label("Showcase", systemImage: "chart.xyaxis.line")
                    }
                    .help("Open animated benchmark showcase HTML")
                }
            }
        }
        .frame(minWidth: 880, minHeight: 620)
        .onAppear { composerFocused = true }
    }
}

// MARK: - App Entry Point

final class AppDelegate: NSObject, NSApplicationDelegate {
    var vm: QFlashViewModel?
    func applicationWillTerminate(_ notification: Notification) {
        MainActor.assumeIsolated {
            vm?.shutdownIfManaged()
        }
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }
}

@main
struct QFlashMacApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    @StateObject private var vm = QFlashViewModel()

    var body: some Scene {
        WindowGroup("QFlash · Qwen3.8-Flash-Next") {
            ContentView(vm: vm)
                .onAppear {
                    appDelegate.vm = vm
                }
        }
        .windowStyle(.titleBar)
        .defaultSize(width: 1100, height: 740)
    }
}
