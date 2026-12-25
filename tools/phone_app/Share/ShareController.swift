import SwiftUI
import UIKit
import UniformTypeIdentifiers

/// The share button in Apple Maps, Google Maps and Safari.
@objc(ShareController)
final class ShareController: UIViewController {
  override func viewDidLoad() {
    super.viewDidLoad()
    let items = (extensionContext?.inputItems as? [NSExtensionItem]) ?? []
    let view = ShareView(items: items) { [weak self] in self?.extensionContext?.completeRequest(returningItems: nil) }
    let host = UIHostingController(rootView: view)
    addChild(host)
    host.view.frame = self.view.bounds
    host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
    self.view.addSubview(host.view)
    host.didMove(toParent: self)
  }
}

/// All text and links that were shared, one a line.
func sharedText(_ items: [NSExtensionItem]) async -> String {
  var found: [String] = []
  for provider in items.flatMap({ $0.attachments ?? [] }) {
    if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) {
      if let url = try? await provider.loadItem(forTypeIdentifier: UTType.url.identifier) as? URL, !url.isFileURL { found.append(url.absoluteString) }
    } else if provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier) {
      if let text = try? await provider.loadItem(forTypeIdentifier: UTType.plainText.identifier) as? String { found.append(text) }
    }
  }
  if found.isEmpty { found = items.compactMap { $0.attributedContentText?.string } }
  return found.joined(separator: "\n")
}

struct ShareView: View {
  let items: [NSExtensionItem]
  let done: () -> Void
  private let store = Store()
  @State private var text = ""
  @State private var place: Place?
  @State private var ready = false
  @State private var sending: Comma?
  @State private var sent: String?
  @State private var problem: String?

  var body: some View {
    NavigationStack {
      VStack(alignment: .leading, spacing: 18) {
        if store.commas.isEmpty {
          Text("Connect a comma in the app first").font(.title2.weight(.bold))
          Text("Open \"To comma\" once and type the code from the comma's screen.").foregroundStyle(.secondary)
        } else if let sent {
          Label(sent, systemImage: "checkmark.circle.fill").font(.title2.weight(.bold)).foregroundStyle(Color.sign)
        } else {
          VStack(alignment: .leading, spacing: 4) {
            Text(place?.name ?? (ready ? "Shared place" : "Reading the place")).font(.title2.weight(.bold))
            if let detail = place?.detail, !detail.isEmpty { Text(detail).foregroundStyle(.secondary) }
          }
          if let problem { Text(problem).foregroundStyle(.red) }
          ForEach(ordered) { comma in
            Button { Task { await send(to: comma) } } label: {
              HStack { if sending == comma { ProgressView().tint(.white) }; Text("Send to \(comma.device)") }.frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).controlSize(.large)
            .disabled(!ready || sending != nil)
          }
        }
        Spacer()
      }
      .padding(20)
      .frame(maxWidth: .infinity, alignment: .leading)
      .toolbar { ToolbarItem(placement: .cancellationAction) { Button(sent == nil ? "Cancel" : "Done", action: done) } }
    }
    .tint(.sign)
    .task {
      text = await sharedText(items)
      place = await Finder.shared(text, near: store.near)
      ready = true
      if store.commas.count == 1, let only = store.commas.first { await send(to: only) }
    }
  }

  /// The one used last comes first.
  private var ordered: [Comma] { store.commas.sorted { a, b in a.id == store.chosen && b.id != store.chosen } }

  private func send(to comma: Comma) async {
    guard !text.isEmpty else { problem = "Nothing was shared."; return }
    (sending, problem) = (comma, nil)
    defer { sending = nil }
    do {
      let status: Status
      if let place {
        status = try await CommaLink.go(comma, place)
        store.remember(place)
      } else {
        status = try await CommaLink.share(comma, text)
      }
      store.chosen = comma.id
      sent = "\(status.going?.name ?? place?.name ?? "The place") is on the \(comma.device)"
      try? await Task.sleep(for: .seconds(1.6))
      done()
    } catch { problem = error.localizedDescription }
  }
}
