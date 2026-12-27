import Foundation

/// A comma this phone is connected to.
struct Comma: Codable, Equatable, Identifiable {
  var device: String      // "comma 4"
  var name: String        // "comma-4.local:8080", stays the same
  var number: String?     // where it answered last, for a network that doesn't pass names on
  var key: String

  var id: String { name }
  var short: String { device.replacingOccurrences(of: "comma ", with: "") }
}

/// What the app and its share button both know. It stays on this phone.
struct Store {
  let defaults: UserDefaults

  init(defaults: UserDefaults? = nil) {
    let group = Bundle.main.object(forInfoDictionaryKey: "AppGroup") as? String
    self.defaults = defaults ?? group.flatMap { UserDefaults(suiteName: $0) } ?? .standard
  }

  private func read<T: Decodable>(_ key: String) -> T? {
    defaults.data(forKey: key).flatMap { try? JSONDecoder().decode(T.self, from: $0) }
  }

  private func write<T: Encodable>(_ key: String, _ value: T?) {
    defaults.set(value.flatMap { try? JSONEncoder().encode($0) }, forKey: key)
  }

  var commas: [Comma] {
    get { read("commas") ?? [] }
    nonmutating set { write("commas", newValue) }
  }
  var chosen: String? {
    get { defaults.string(forKey: "chosen") }
    nonmutating set { defaults.set(newValue, forKey: "chosen") }
  }
  var home: Place? {
    get { read("home") }
    nonmutating set { write("home", newValue) }
  }
  var work: Place? {
    get { read("work") }
    nonmutating set { write("work", newValue) }
  }
  var recent: [Place] {
    get { read("recent") ?? [] }
    nonmutating set { write("recent", newValue) }
  }
  /// Where the car was last, to search near it.
  var near: Place? {
    get { read("near") }
    nonmutating set { write("near", newValue) }
  }

  /// Whether this phone finds the route and keeps the comma on it, as long as nobody switched that off.
  var plans: Bool {
    get { !defaults.bool(forKey: "comma plans") }
    nonmutating set { defaults.set(!newValue, forKey: "comma plans") }
  }

  func remember(_ place: Place) {
    recent = Array(([place] + recent.filter { $0.id != place.id }).prefix(20))
  }

  func keep(_ comma: Comma) {
    commas = (commas.filter { $0.id != comma.id } + [comma]).sorted { $0.device < $1.device }
  }
}
