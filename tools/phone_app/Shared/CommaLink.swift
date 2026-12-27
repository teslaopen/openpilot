import Foundation

struct Turn: Decodable, Equatable {
  var way: String
  var text: String
  var distance: String
}

struct Going: Decodable, Equatable {
  var name: String
  var state: String
  var turn: Turn?
  var latitude: Double?
  var longitude: Double?
  var route: Bool?      // whether the comma has a route from a phone; nil from a comma that doesn't take one

  var place: Place? { latitude.flatMap { a in longitude.map { Place(name: name, latitude: a, longitude: $0) } } }
}

struct Status: Decodable, Equatable {
  struct Position: Decodable, Equatable { var latitude: Double; var longitude: Double }
  var going: Going?
  var near: Position?
}

struct Hello: Decodable, Equatable, Identifiable {
  var comma: String
  var name: String
  var number: String?
  var id: String { name }
}

enum CommaError: LocalizedError, Equatable {
  case silent(String)
  case forgotten(String)
  case said(String)

  var errorDescription: String? {
    switch self {
    case .silent(let device): "The \(device) isn't answering. Is it on, and on this phone's hotspot or the same Wi-Fi?"
    case .forgotten(let device): "The \(device) doesn't know this phone any more. Connect it again."
    case .said(let text): text
    }
  }
}

/// Talks to the comma's phone page (`openpilot/selfdrive/navigation/phone_page.py`). It can set or end the destination and ask what
/// the directions are doing. The comma refuses anything else.
enum CommaLink {
  static let port = 8080
  static let names = ["comma-4.local:8080", "comma-3x.local:8080"]

  /// For the tests: commas at these addresses instead of the real ones.
  static var testHosts: [String]? {
    #if DEBUG
    return ProcessInfo.processInfo.environment["COMMA_HOSTS"]?.split(separator: ",").map(String.init)
    #else
    return nil
    #endif
  }

  private static let session: URLSession = {
    let settings = URLSessionConfiguration.ephemeral
    settings.httpCookieStorage = nil
    settings.httpMaximumConnectionsPerHost = 4
    settings.connectionProxyDictionary = [:]
    return URLSession(configuration: settings)
  }()

  private static func ask(_ host: String, _ path: String, key: String? = nil, body: [String: Any]? = nil, timeout: TimeInterval) async throws -> (Int, Data) {
    guard let url = URL(string: "http://\(host)\(path)") else { throw URLError(.badURL) }
    var request = URLRequest(url: url, timeoutInterval: timeout)
    request.setValue(key, forHTTPHeaderField: "X-Phone-Key")
    if let body {
      request.httpMethod = "POST"
      request.setValue("application/json", forHTTPHeaderField: "Content-Type")
      request.httpBody = try JSONSerialization.data(withJSONObject: body)
    }
    let (data, response) = try await session.data(for: request)
    return ((response as? HTTPURLResponse)?.statusCode ?? 0, data)
  }

  static func hello(_ host: String, timeout: TimeInterval = 3) async -> Hello? {
    guard let (status, data) = try? await ask(host, "/hello", timeout: timeout), status == 200,
          var hello = try? JSONDecoder().decode(Hello.self, from: data) else { return nil }
    hello.number = host
    return hello
  }

  // MARK: Finding commas

  /// Every comma that answers: by its fixed name first, then by asking each address of the phone's own hotspot or Wi-Fi.
  static func find(everywhere: Bool) async -> [Hello] {
    if let testHosts { return await askAll(testHosts, timeout: 3) }
    let named = await askAll(names, timeout: 4)
    guard everywhere, named.count < names.count else { return named }
    let all = named + (await askAll(neighbors(), timeout: 2.5))
    return all.reduce(into: []) { list, hello in if !list.contains(where: { $0.name == hello.name }) { list.append(hello) } }
  }

  private static func askAll(_ hosts: [String], timeout: TimeInterval) async -> [Hello] {
    await withTaskGroup(of: Hello?.self) { group in
      var waiting = hosts[...]
      for _ in 0..<min(48, hosts.count) { if let host = waiting.popFirst() { group.addTask { await hello(host, timeout: timeout) } } }
      var found: [Hello] = []
      while let hello = await group.next() {
        if let hello { found.append(hello) }
        if let host = waiting.popFirst() { group.addTask { await Self.hello(host, timeout: timeout) } }
      }
      return found.sorted { $0.comma < $1.comma }
    }
  }

  /// The other addresses on the phone's Wi-Fi and hotspot. Only small networks: an iPhone's hotspot has 13 of them, a home 253.
  static func neighbors() -> [String] {
    var first: UnsafeMutablePointer<ifaddrs>?
    guard getifaddrs(&first) == 0, let first else { return [] }
    defer { freeifaddrs(first) }
    var hosts: [String] = []
    for item in sequence(first: first, next: { $0.pointee.ifa_next }).map(\.pointee) {
      guard let address = item.ifa_addr, address.pointee.sa_family == UInt8(AF_INET), let mask = item.ifa_netmask,
            item.ifa_flags & UInt32(IFF_BROADCAST) != 0, item.ifa_flags & UInt32(IFF_UP) != 0 else { continue }
      func value(_ pointer: UnsafeMutablePointer<sockaddr>) -> UInt32 {
        pointer.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { UInt32(bigEndian: $0.pointee.sin_addr.s_addr) }
      }
      let own = value(address), bits = value(mask)
      guard ~bits < 256, ~bits > 1 else { continue }
      for number in (own & bits) + 1 ..< (own & bits | ~bits) where number != own {
        hosts.append("\(number >> 24).\(number >> 16 & 255).\(number >> 8 & 255).\(number & 255):\(port)")
      }
    }
    return hosts
  }

  // MARK: Connecting

  static func pair(_ hello: Hello, code: String) async throws -> (Comma, home: Place?, work: Place?) {
    struct Answer: Decodable {
      struct Places: Decodable { var home: Place?; var work: Place? }
      var key: String
      var places: Places?
    }
    let host = hello.number ?? hello.name
    let answer = try await decode(Answer.self, device: hello.comma) {
      try await ask(host, "/api/pair", body: ["code": code, "app": true], timeout: 8)
    }
    return (Comma(device: hello.comma, name: hello.name, number: hello.number, key: answer.key), answer.places?.home, answer.places?.work)
  }

  private struct Problem: Decodable { var error: String }

  private static func decode<T: Decodable>(_ type: T.Type, device: String, _ asked: () async throws -> (Int, Data)) async throws -> T {
    let status: Int, data: Data
    do {
      (status, data) = try await asked()
    } catch is CancellationError {
      throw CancellationError()
    } catch let error as URLError where error.code == .cancelled {
      throw CancellationError()
    } catch {
      throw CommaError.silent(device)
    }
    if status == 401 { throw CommaError.forgotten(device) }
    guard status == 200 else { throw CommaError.said((try? JSONDecoder().decode(Problem.self, from: data))?.error ?? "The \(device) refused that.") }
    do { return try JSONDecoder().decode(type, from: data) } catch { throw CommaError.said("The \(device) runs an older version of its phone page.") }
  }

  // MARK: Directions

  private static func call<T: Decodable>(_ comma: Comma, _ path: String, body: [String: Any]? = nil, timeout: TimeInterval) async throws -> T {
    guard let host = await routes.host(of: comma, timeout: timeout) else { throw CommaError.silent(comma.device) }
    do {
      return try await decode(T.self, device: comma.device) { try await ask(host, path, key: comma.key, body: body, timeout: 8) }
    } catch let error as CommaError {
      if case .silent = error { await routes.forget(comma) }
      throw error
    }
  }

  static let routes = Routes()

  /// Where each comma answers right now.
  actor Routes {
    private var known: [String: String] = [:]
    private var searched: [String: Date] = [:]

    func forget(_ comma: Comma) { known[comma.name] = nil }

    /// By the fixed name and by the address from last time, whichever is faster. If neither works, by asking around, at most twice a minute.
    func host(of comma: Comma, timeout: TimeInterval) async -> String? {
      if let host = known[comma.name] { return host }
      let hosts = CommaLink.testHosts ?? Array(Set([comma.name, comma.number].compactMap { $0 }))
      var found = await Self.first(hosts, comma.name, timeout)
      if found == nil, CommaLink.testHosts == nil, Date().timeIntervalSince(searched[comma.name] ?? .distantPast) > 30 {
        searched[comma.name] = Date()
        found = await CommaLink.find(everywhere: true).first { $0.name == comma.name }?.number
      }
      known[comma.name] = found
      return found
    }

    /// Asks for the comma's name first, because another device may have its old address by now, and that one must not get the key.
    private static func first(_ hosts: [String], _ name: String, _ timeout: TimeInterval) async -> String? {
      await withTaskGroup(of: String?.self) { group in
        for host in hosts { group.addTask { await CommaLink.hello(host, timeout: timeout)?.name == name ? host : nil } }
        for await host in group { if let host { group.cancelAll(); return host } }
        return nil
      }
    }
  }

  static func status(_ comma: Comma) async throws -> Status {
    try await call(comma, "/api/status", timeout: 4)
  }

  private static func json(_ place: Place) -> [String: Any] {
    ["name": place.name, "detail": place.detail, "latitude": place.latitude, "longitude": place.longitude]
  }

  /// plans: this phone sends the route too, so the comma waits a moment for it.
  static func go(_ comma: Comma, _ place: Place, plans: Bool = false) async throws -> Status {
    try await call(comma, "/api/go", body: ["place": json(place), "plans": plans], timeout: 5)
  }

  /// steps: a list as JSON.
  static func route(_ comma: Comma, _ place: Place, steps: Data) async throws -> Status {
    try await call(comma, "/api/route", body: ["place": json(place), "steps": JSONSerialization.jsonObject(with: steps)], timeout: 5)
  }

  static func stop(_ comma: Comma) async throws -> Status {
    try await call(comma, "/api/stop", body: [:], timeout: 5)
  }

  static func leave(_ comma: Comma) async {
    struct Nothing: Decodable {}
    _ = try? await call(comma, "/api/leave", body: [:], timeout: 3) as Nothing
  }

  /// Hands the shared text to the comma, which can also look up links. For what this phone couldn't make sense of.
  static func share(_ comma: Comma, _ text: String) async throws -> Status {
    try await call(comma, "/api/share", body: ["text": text], timeout: 5)
  }
}
