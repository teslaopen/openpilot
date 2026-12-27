import Foundation

/// Where the phone is, once a second.
struct Fix: Equatable {
  var latitude: Double
  var longitude: Double
  var course: Double?       // degrees from north, nil when it isn't known
  var speed: Double         // m/s
  var accuracy: Double      // meters
  var time: Date
}

/// A way to a place, as OpenStreetMap's route server gives it and the comma takes it (`openpilot/selfdrive/navigation/phone_route.py`).
struct Route: Equatable {
  struct Banner: Codable, Equatable {
    struct Line: Codable, Equatable { var text: String?; var type: String?; var modifier: String? }
    var distanceAlongGeometry: Double
    var primary: Line
    var secondary: Line?
  }
  struct Step: Codable, Equatable {
    var distance: Double
    var duration: Double
    var geometry: String
    var bannerInstructions: [Banner]
  }

  var steps: [Step]
  var line: [(latitude: Double, longitude: Double)] { steps.flatMap { Self.decode($0.geometry) } }

  /// Points packed as in Google's polylines, with 6 decimals.
  static func decode(_ packed: String) -> [(latitude: Double, longitude: Double)] {
    var numbers: [Int] = [], value = 0, shift = 0
    for byte in packed.utf8 {
      let chunk = Int(byte) - 63
      guard chunk >= 0, shift < 50 else { return [] }
      value |= (chunk & 0x1f) << shift
      shift += 5
      if chunk < 0x20 {
        numbers.append(value & 1 == 1 ? ~(value >> 1) : value >> 1)
        (value, shift) = (0, 0)
      }
    }
    var points: [(latitude: Double, longitude: Double)] = [], latitude = 0, longitude = 0
    for i in stride(from: 0, to: numbers.count - 1, by: 2) {
      latitude += numbers[i]
      longitude += numbers[i + 1]
      points.append((Double(latitude) / 1e6, Double(longitude) / 1e6))
    }
    return points
  }
}

/// Meters east and north, good enough around the places it compares.
struct Flat {
  static let perDegree = 111_195.0
  var latitude: Double
  var longitude: Double

  func meters(_ latitude: Double, _ longitude: Double) -> (x: Double, y: Double) {
    ((longitude - self.longitude) * Self.perDegree * cos(self.latitude * .pi / 180), (latitude - self.latitude) * Self.perDegree)
  }

  static func distance(_ fix: Fix, _ latitude: Double, _ longitude: Double) -> Double {
    let (x, y) = Flat(latitude: fix.latitude, longitude: fix.longitude).meters(latitude, longitude)
    return hypot(x, y)
  }
}

/// Notices a missed turn: the car is off the line, or drives along it the wrong way, for four fixes in a row.
struct Follower {
  static let off = 30.0, inARow = 4
  private let line: [(latitude: Double, longitude: Double)]
  private var misses = 0

  init(_ route: Route) { line = route.line }

  var missed: Bool { misses >= Self.inARow }

  mutating func take(_ fix: Fix) {
    misses = isOn(fix) ? 0 : misses + 1
  }

  /// Any part of the route counts, because the comma goes on from there. Where two parts are near each other, the better direction counts.
  private func isOn(_ fix: Fix) -> Bool {
    let flat = Flat(latitude: fix.latitude, longitude: fix.longitude), limit = max(Self.off, fix.accuracy)
    guard var a = line.first.map({ flat.meters($0.latitude, $0.longitude) }) else { return false }
    for point in line.dropFirst() {
      let b = flat.meters(point.latitude, point.longitude)
      defer { a = b }
      let (dx, dy) = (b.x - a.x, b.y - a.y), square = dx * dx + dy * dy
      guard square > 0 else { continue }
      let part = min(1, max(0, -(a.x * dx + a.y * dy) / square))
      guard hypot(a.x + part * dx, a.y + part * dy) <= limit else { continue }
      guard let course = fix.course, fix.speed > 3 else { return true }
      let turned = abs((course - atan2(dx, dy) * 180 / .pi + 540).truncatingRemainder(dividingBy: 360) - 180)
      if turned < 120 { return true }
    }
    return false
  }
}

/// Asks the same public route server as the comma does (FOSSGIS's Valhalla, OpenStreetMap data). It allows light use only.
enum RouteServer {
  enum Failure: Error, Equatable { case offline, refused }

  static func address(from fix: Fix, to place: Place, language: String, server: String) -> URL? {
    var start: [String: Any] = ["lat": fix.latitude, "lon": fix.longitude]
    if let course = fix.course, fix.speed > 3 { start["heading"] = Int(course.rounded()) % 360; start["heading_tolerance"] = 90 }
    let question: [String: Any] = ["locations": [start, ["lat": place.latitude, "lon": place.longitude]], "costing": "auto", "format": "osrm",
                                   "banner_instructions": true, "language": language]
    guard let json = try? JSONSerialization.data(withJSONObject: question, options: .sortedKeys), var address = URLComponents(string: server) else { return nil }
    address.queryItems = [URLQueryItem(name: "json", value: String(decoding: json, as: UTF8.self))]
    return address.url
  }

  static var server: String {
    #if DEBUG
    if let test = ProcessInfo.processInfo.environment["ROUTE_SERVER"] { return test }
    #endif
    return "https://valhalla1.openstreetmap.de/route"
  }

  static func ask(from fix: Fix, to place: Place) async throws -> Route {
    struct Answer: Decodable {
      struct Way: Decodable { struct Leg: Decodable { var steps: [Route.Step] }; var legs: [Leg] }
      var routes: [Way]
    }
    guard let url = address(from: fix, to: place, language: Locale.preferredLanguages.first ?? "en-US", server: server) else { throw Failure.refused }
    var request = URLRequest(url: url, timeoutInterval: 10)
    request.setValue("to-comma-app", forHTTPHeaderField: "User-Agent")
    request.setValue("to-comma-app", forHTTPHeaderField: "X-Client-Id")
    guard let (data, response) = try? await URLSession.shared.data(for: request) else { throw Failure.offline }
    guard (response as? HTTPURLResponse)?.statusCode == 200, let steps = try? JSONDecoder().decode(Answer.self, from: data).routes.first?.legs.first?.steps,
          !steps.isEmpty else { throw Failure.refused }
    return Route(steps: steps)
  }
}
