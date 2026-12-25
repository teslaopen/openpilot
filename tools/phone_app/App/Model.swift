import Foundation
import Observation

/// What the home screen shows. Asks the chosen comma every two seconds while the app is open.
@MainActor @Observable
final class Model {
  let store: Store
  private(set) var commas: [Comma] = []
  private(set) var chosen: Comma?
  private(set) var home: Place?
  private(set) var work: Place?
  private(set) var recent: [Place] = []
  private(set) var going: Going?
  private(set) var problem: String?
  private(set) var answered = false     // the chosen comma, since it was chosen
  private var sending = 0

  init(store: Store = Store()) {
    #if DEBUG
    if ProcessInfo.processInfo.arguments.contains("-fresh") {
      ["commas", "chosen", "home", "work", "recent", "near"].forEach(store.defaults.removeObject)
    }
    #endif
    self.store = store
    read()
  }

  /// Also after the share button changed something.
  func read() {
    commas = store.commas
    let last = chosen?.id
    chosen = commas.first { $0.id == store.chosen } ?? commas.first
    if chosen?.id != last { going = nil; problem = nil; answered = false }
    (home, work, recent) = (store.home, store.work, store.recent)
  }

  func choose(_ comma: Comma) {
    store.chosen = comma.id
    read()
    Task { await refresh() }
  }

  func connected(_ comma: Comma, home: Place?, work: Place?) {
    store.keep(comma)
    if store.home == nil { store.home = home }
    if store.work == nil { store.work = work }
    choose(comma)
  }

  func disconnect(_ comma: Comma) {
    Task { await CommaLink.leave(comma) }
    store.commas = store.commas.filter { $0.id != comma.id }
    read()
  }

  func keepAsking() async {
    read()
    while !Task.isCancelled {
      await refresh()
      try? await Task.sleep(for: .seconds(2))
    }
  }

  func refresh() async {
    guard let comma = chosen, sending == 0 else { return }
    await take(from: comma) { try await CommaLink.status(comma) }
  }

  private func take(from comma: Comma, _ ask: () async throws -> Status) async {
    let before = sending
    do {
      let status = try await ask()
      guard chosen?.id == comma.id, sending == before else { return }
      (going, problem, answered) = (status.going, nil, true)
      if let near = status.near { store.near = Place(name: "", latitude: near.latitude, longitude: near.longitude) }
    } catch let error as CommaError {
      guard chosen?.id == comma.id, sending == before else { return }
      (going, problem) = (nil, error.errorDescription)
    } catch {}
  }

  func go(_ place: Place) async {
    guard let comma = chosen else { return }
    store.remember(place)
    read()
    sending += 1
    problem = nil
    going = Going(name: place.name, state: "Sending", turn: nil)
    await take(from: comma) { try await CommaLink.go(comma, place) }
    sending -= 1
  }

  func stop() async {
    guard let comma = chosen else { return }
    sending += 1
    await take(from: comma) { try await CommaLink.stop(comma) }
    sending -= 1
  }

  enum Slot: String, Identifiable { case home = "Home", work = "Work"; var id: String { rawValue } }

  func place(_ slot: Slot) -> Place? { slot == .home ? home : work }

  func set(_ slot: Slot, _ place: Place?) {
    if slot == .home { store.home = place } else { store.work = place }
    read()
  }

  func forget(_ place: Place) {
    store.recent = store.recent.filter { $0.id != place.id }
    read()
  }
}
