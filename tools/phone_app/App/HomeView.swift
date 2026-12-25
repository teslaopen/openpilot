import SwiftUI

struct HomeView: View {
  @Bindable var model: Model
  @State private var search = Search()
  @State private var saving: Model.Slot?     // Home or Work waits for the next place that is tapped
  @State private var connecting = false
  @State private var leaving: Comma?
  @FocusState private var typing: Bool

  private var searching: Bool { typing || !search.text.isEmpty }

  var body: some View {
    List {
      Group {
        if !searching {
          SignView(model: model).padding(.top, 4)
          if model.going != nil {
            Button("End directions", role: .destructive) { Task { await model.stop() } }
              .font(.body.weight(.semibold))
              .frame(maxWidth: .infinity, alignment: .trailing)
              .padding(.trailing, 6)
              .buttonStyle(.borderless)
          }
        }
        if model.chosen == nil {
          Button { connecting = true } label: { Text("Connect a comma").frame(maxWidth: .infinity) }
            .buttonStyle(.borderedProminent).controlSize(.large).padding(.top, 8)
        } else {
          field.padding(.top, searching ? 8 : 6)
        }
      }
      .listRowSeparator(.hidden)
      .listRowInsets(EdgeInsets(top: 4, leading: 16, bottom: 4, trailing: 16))
      .listRowBackground(Color.clear)

      if model.chosen != nil {
        if searching { results } else { places }
      }
    }
    .listStyle(.plain)
    .scrollContentBackground(.hidden)
    .scrollDismissesKeyboard(.immediately)
    .background(Color.road)
    .tint(.sign)
    .sheet(isPresented: $connecting) { ConnectView(model: model) }
    .confirmationDialog("Disconnect the \(leaving?.device ?? "comma")?", isPresented: Binding { leaving != nil } set: { if !$0 { leaving = nil } }, titleVisibility: .visible, presenting: leaving) { comma in
      Button("Disconnect", role: .destructive) { model.disconnect(comma); leaving = nil }
      Button("Cancel", role: .cancel) { leaving = nil }
    } message: { _ in Text("It needs a new code to connect again. Your places stay on this phone.") }
  }

  private var field: some View {
    HStack(spacing: 10) {
      Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
      TextField(saving.map { "Address for \($0.rawValue)" } ?? "Place, address or map link", text: $search.text)
        .focused($typing)
        .submitLabel(.search)
        .autocorrectionDisabled()
        .onSubmit { Task { await search.run(near: model.store.near) } }
        .accessibilityIdentifier("search")
      if searching {
        Button("Cancel") { finish() }.buttonStyle(.borderless)
      }
    }
    .font(.title3)
    .padding(.horizontal, 14).frame(minHeight: 54)
    .background(Color(.secondarySystemGroupedBackground), in: .rect(cornerRadius: 13))
    .onChange(of: search.text) { search.typed(near: model.store.near) }
  }

  @ViewBuilder private var results: some View {
    if let said = search.said {
      Text(said).foregroundStyle(.secondary).listRowBackground(Color.clear).listRowSeparator(.hidden)
    }
    ForEach(search.places) { place in
      PlaceRow(place: place) { pick(place) }.contextMenu { menu(place) }
    }
    ForEach(search.guesses, id: \.self) { guess in
      Button { Task { await search.open(guess, near: model.store.near).map(pick) } } label: {
        PlaceLabel(name: guess.title, detail: guess.subtitle)
      }
      .listRowBackground(Color.clear)
    }
  }

  @ViewBuilder private var places: some View {
    HStack(spacing: 10) { tile(.home); tile(.work) }
      .listRowSeparator(.hidden).listRowBackground(Color.clear)
      .listRowInsets(EdgeInsets(top: 6, leading: 16, bottom: 6, trailing: 16))

    if !model.recent.isEmpty {
      Section {
        ForEach(model.recent) { place in
          PlaceRow(place: place) { pick(place) }
            .contextMenu { menu(place) }
            .swipeActions { Button("Remove", role: .destructive) { model.forget(place) } }
        }
      } header: { Text("Recent").font(.headline).foregroundStyle(.primary) }
    }

    #if DEBUG
    if CommaLink.testHosts != nil {
      ShareLink("test share", item: URL(string: "https://maps.apple.com/place?address=1000%20Fifth%20Ave&coordinate=40.779092,-73.962932&name=The%20Met")!)
        .listRowBackground(Color.clear)
    }
    #endif

    Menu("Commas") {
      ForEach(model.commas) { comma in Button("Disconnect the \(comma.device)", role: .destructive) { leaving = comma } }
      Button("Connect another comma") { connecting = true }
    }
    .foregroundStyle(.secondary)
    .padding(.top, 14)
    .listRowBackground(Color.clear).listRowSeparator(.hidden)
  }

  private func tile(_ slot: Model.Slot) -> some View {
    let place = model.place(slot)
    return Button {
      if let place { pick(place) } else { saving = slot; typing = true }
    } label: {
      VStack(alignment: .leading, spacing: 14) {
        Text(slot.rawValue).font(.title3.weight(.bold))
        Text(place?.name ?? "Not set").font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
      }
      .frame(maxWidth: .infinity, minHeight: 62, alignment: .leading)
      .padding(15)
      .background(Color(.secondarySystemGroupedBackground), in: .rect(cornerRadius: 15))
      .contentShape(.rect(cornerRadius: 15))
    }
    .buttonStyle(.plain)
    .contextMenu {
      if place != nil {
        Button("Change") { saving = slot; typing = true }
        Button("Remove", role: .destructive) { model.set(slot, nil) }
      }
    }
  }

  @ViewBuilder private func menu(_ place: Place) -> some View {
    Button("Save as Home", systemImage: "house") { model.set(.home, place) }
    Button("Save as Work", systemImage: "briefcase") { model.set(.work, place) }
  }

  private func pick(_ place: Place) {
    let slot = saving
    finish()
    if let slot { model.set(slot, place) } else { Task { await model.go(place) } }
  }

  private func finish() {
    typing = false
    saving = nil
    search.clear()
  }
}

struct PlaceLabel: View {
  let name: String
  let detail: String

  var body: some View {
    VStack(alignment: .leading, spacing: 2) {
      Text(name).font(.body.weight(.semibold)).foregroundStyle(.primary)
      if !detail.isEmpty { Text(detail).font(.subheadline).foregroundStyle(.secondary) }
    }
    .lineLimit(1)
    .frame(maxWidth: .infinity, minHeight: 46, alignment: .leading)
    .contentShape(.rect)
  }
}

struct PlaceRow: View {
  let place: Place
  let action: () -> Void

  var body: some View {
    Button(action: action) { PlaceLabel(name: place.name, detail: place.detail) }
      .listRowBackground(Color.clear)
  }
}
