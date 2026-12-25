import SwiftUI

/// The connected commas, and the ones that answer: one is connected with the six numbers on its screen.
struct ConnectView: View {
  let model: Model
  @Environment(\.dismiss) private var dismiss
  @State private var found: [Hello] = []
  @State private var chosen: Hello?
  @State private var looking = true
  @State private var code = ""
  @State private var said: String?
  @State private var leaving: Comma?
  @FocusState private var typing: Bool

  var body: some View {
    NavigationStack {
      Form {
        if let chosen {
          Section {
            TextField("Six numbers", text: $code)
              .keyboardType(.numberPad)
              .font(.system(size: 34, weight: .bold).monospacedDigit())
              .multilineTextAlignment(.center)
              .focused($typing)
              .accessibilityIdentifier("code")
              .onChange(of: code) {
                code = String(code.filter(\.isNumber).prefix(6))
                if code.count == 6 { Task { await connect(chosen) } }
              }
          } header: { Text("Code on the \(chosen.comma)") } footer: {
            if let said { Text(said).foregroundStyle(.red) } else { Text("On the comma: Settings, Screen, Connect a phone.") }
          }
        } else {
          if !model.commas.isEmpty {
            Section("Connected") {
              ForEach(model.commas) { comma in
                HStack {
                  Text(comma.device).font(.title3.weight(.semibold))
                  Spacer()
                  Button("Disconnect", role: .destructive) { leaving = comma }.buttonStyle(.borderless)
                }
              }
            }
          }
          Section {
            ForEach(found) { comma in
              Button { chosen = comma; typing = true } label: {
                VStack(alignment: .leading) {
                  Text(comma.comma).font(.title3.weight(.semibold))
                  if model.commas.contains(where: { $0.name == comma.name }) { Text("Connect again with a new code").font(.subheadline).foregroundStyle(.secondary) }
                }
              }
            }
            if looking { HStack(spacing: 12) { ProgressView(); Text(found.isEmpty ? "Looking for your commas" : "Looking for more") }.foregroundStyle(.secondary) }
            if !looking { Button("Look again") { Task { await look() } } }
          } footer: {
            Text("On the comma, turn on Navigation and \"Send places from a phone\" in Settings, Screen. It has to be on this phone's hotspot or on the same Wi-Fi. If the phone asks, allow the local network.")
          }
        }
      }
      .navigationTitle(model.commas.isEmpty || chosen != nil ? "Connect a comma" : "Commas")
      .navigationBarTitleDisplayMode(.inline)
      .toolbar { ToolbarItem(placement: .cancellationAction) { Button(model.commas.isEmpty ? "Cancel" : "Done") { dismiss() } } }
      .confirmationDialog("Disconnect the \(leaving?.device ?? "comma")?", isPresented: Binding { leaving != nil } set: { if !$0 { leaving = nil } },
                          titleVisibility: .visible, presenting: leaving) { comma in
        Button("Disconnect", role: .destructive) { model.disconnect(comma) }
      } message: { _ in Text("It needs a new code to connect again. Your places stay on this phone.") }
    }
    .task { await look() }
  }

  private func look() async {
    looking = true
    // The first try only makes the phone ask about the local network, so go on until something answers
    for _ in 0..<4 where !Task.isCancelled {
      let answers = await CommaLink.find(everywhere: true)
      if !answers.isEmpty { found = answers }
      if !found.isEmpty { break }
      try? await Task.sleep(for: .seconds(1))
    }
    looking = false
  }

  private func connect(_ hello: Hello) async {
    said = nil
    do {
      let (comma, home, work) = try await CommaLink.pair(hello, code: code)
      model.connected(comma, home: home, work: work)
      dismiss()
    } catch {
      said = error.localizedDescription
      code = ""
      typing = true
    }
  }
}
