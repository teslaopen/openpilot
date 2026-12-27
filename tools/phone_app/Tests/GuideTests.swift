import XCTest
@testable import ToComma

/// Made-up drives: the car moves, the server knows one corner, the comma keeps what it gets.
@MainActor final class GuideTests: XCTestCase {
  static let place = Place(name: "Harbor", latitude: 37.80, longitude: -122.40)
  let comma = Comma(device: "comma 4", name: "comma-4.local:8080", number: nil, key: "k")
  var asked: [Fix] = [], sent: [Route] = [], watching = false
  var offline = false, refused = false, silent = false
  var going: Going? = Going(name: "Harbor", state: "", latitude: 37.80, longitude: -122.40, route: false)
  var give: (@MainActor (Fix) -> Void)?, refuse: (@MainActor (String) -> Void)?
  var now = Date()

  func guide() -> Guide {
    let guide = Guide(link: Guide.Link(
      route: { [unowned self] fix, place in
        asked.append(fix)
        if offline { throw RouteServer.Failure.offline }
        if refused { throw RouteServer.Failure.refused }
        return Self.route([(fix.latitude, fix.longitude), (fix.latitude, place.longitude), (place.latitude, place.longitude)])
      },
      send: { [unowned self] _, _, route in
        if silent { throw CommaError.silent("comma 4") }
        sent.append(route)
        going?.route = true
        return Status(going: going)
      },
      status: { [unowned self] _ in
        if silent { throw CommaError.silent("comma 4") }
        return Status(going: going)
      }), position: Guide.Position(start: { [unowned self] in (give, refuse, watching) = ($0, $1, true) }, stop: { [unowned self] in watching = false }))
    guide.start(comma, Self.place)
    return guide
  }

  static func route(_ points: [(Double, Double)]) -> Route {
    Route(steps: zip(points, points.dropFirst()).map { a, b in
      Route.Step(distance: 100, duration: 10, geometry: pack([a, b]), bannerInstructions: [])
    })
  }

  static func pack(_ points: [(Double, Double)]) -> String {
    var last = (0, 0), packed = ""
    for point in points {
      let next = (Int((point.0 * 1e6).rounded()), Int((point.1 * 1e6).rounded()))
      for difference in [next.0 - last.0, next.1 - last.1] {
        var value = difference < 0 ? ~(difference << 1) : difference << 1
        while value >= 0x20 { packed.append(Character(UnicodeScalar(UInt8((value & 0x1f | 0x20) + 63)))); value >>= 5 }
        packed.append(Character(UnicodeScalar(UInt8(value + 63))))
      }
      last = next
    }
    return packed
  }

  func drive(_ guide: Guide, _ seconds: Int, _ latitude: Double, _ longitude: Double, course: Double? = 90, speed: Double = 12, accuracy: Double = 5) async {
    for _ in 0..<seconds {
      now += 1
      await guide.take(Fix(latitude: latitude, longitude: longitude, course: course, speed: speed, accuracy: accuracy, time: now))
    }
  }

  func testPolyline() {
    let line = Route.decode("__lhkAnbov}D?_kH?owH")
    XCTAssertEqual(line.map(\.latitude), [40, 40, 40])
    XCTAssertEqual(line.map(\.longitude), [-99.9998, -99.995, -99.99])
    let points = [(37.7954, -122.3937), (-1.5, 0.25)]
    XCTAssertEqual(Route.decode(Self.pack(points)).map(\.latitude), points.map(\.0))
    XCTAssertTrue(Route.decode("\u{1}\u{2}").isEmpty)
    XCTAssertTrue(Route.decode(String(repeating: "~", count: 99)).isEmpty)
  }

  func testMissedTurn() async {
    let guide = guide()
    await drive(guide, 60, 37.78, -122.45)
    XCTAssertEqual([asked.count, sent.count], [1, 1])                  // one route, however long the drive
    XCTAssertEqual(guide.said, "On this route.")
    await drive(guide, 5, 37.78, -122.39)                              // past the corner at -122.40
    XCTAssertEqual([asked.count, sent.count], [2, 2])
    XCTAssertEqual(sent.last?.line.first?.longitude ?? 0, -122.39, accuracy: 1e-6)
    await drive(guide, 30, 37.78, -122.395, course: 270)
    XCTAssertEqual(asked.count, 2)
    await drive(guide, 5, 37.78, -122.395, course: 90)                 // the wrong way along it
    XCTAssertEqual(asked.count, 3)
    XCTAssertTrue(guide.on && watching)
  }

  func testNoInternet() async {
    let guide = guide()
    await drive(guide, 10, 37.78, -122.45)
    offline = true
    await drive(guide, 24, 37.78, -122.39)
    XCTAssertEqual(asked.count, 1 + 5)                                 // after 4 s and then every 5
    XCTAssertEqual(guide.said, "No internet. Trying again.")
    await drive(guide, 1, 37.78, -122.41)                              // back on the old route
    XCTAssertEqual(guide.said, "On this route.")
    await drive(guide, 10, 37.78, -122.41)
    XCTAssertEqual(asked.count, 6)
    (offline, refused) = (false, true)
    await drive(guide, 75, 37.78, -122.39)
    XCTAssertEqual(asked.count, 6 + 4)                                 // a server that says no is asked after 10, 20, 40 s
  }

  func testCommaAway() async {
    let guide = guide()
    silent = true
    await drive(guide, 20, 37.78, -122.45)
    XCTAssertEqual([asked.count, sent.count], [1, 0])
    silent = false
    await drive(guide, 5, 37.78, -122.45)
    XCTAssertEqual([asked.count, sent.count], [1, 1])                  // sent as soon as it answers
    going?.route = false                                               // the comma started again
    await drive(guide, 12, 37.78, -122.42)
    XCTAssertEqual([asked.count, sent.count], [2, 2])
    silent = true
    await drive(guide, 16 * 60, 37.78, -122.42)
    XCTAssertFalse(guide.on || watching)
    XCTAssertEqual(guide.ended, "The comma 4 didn't answer for 15 minutes.")
  }

  func testEnds() async {
    for (change, why) in [(nil, "Directions ended."), (Going(name: "Else", state: "", latitude: 1, longitude: 2, route: false), "The comma 4 is going somewhere else.")] {
      going = Going(name: "Harbor", state: "", latitude: 37.80, longitude: -122.40, route: false)
      let guide = guide()
      await drive(guide, 10, 37.78, -122.45)
      going = change
      await drive(guide, 6, 37.78, -122.45)
      XCTAssertEqual(guide.ended, why)
      XCTAssertFalse(watching)
    }
    going = Going(name: "Harbor", state: "", latitude: 37.80, longitude: -122.40, route: false)
    let guide = guide(), before = asked.count
    await drive(guide, 60, 37.8005, -122.4012, speed: 4)               // looks for a place to park, off the route
    XCTAssertEqual(asked.count, before + 1)
    await drive(guide, 200, 37.8005, -122.4005, speed: 0)
    XCTAssertEqual(guide.ended, "You're there.")
    XCTAssertFalse(watching)
  }

  func testPosition() async {
    let guide = guide()
    await drive(guide, 20, 37.78, -122.45, accuracy: 3000)
    XCTAssertEqual(asked.count, 0)
    XCTAssertTrue(guide.said.contains("Precise Location"))
    refuse?("off")
    XCTAssertEqual(guide.ended, "off")
    let last = self.guide()
    await drive(last, 32 * 60, 37.78, -122.45, speed: 0)
    XCTAssertEqual(last.ended, "This phone hasn't moved for 30 minutes.")
  }

  func testQuestion() throws {
    let fix = Fix(latitude: 37.78, longitude: -122.45, course: 359.7, speed: 12, accuracy: 5, time: now)
    let url = try XCTUnwrap(RouteServer.address(from: fix, to: Self.place, language: "en-US", server: "https://valhalla1.openstreetmap.de/route"))
    let json = try XCTUnwrap(URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first?.value)
    let question = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(json.utf8)) as? [String: Any])
    let start = try XCTUnwrap((question["locations"] as? [[String: Any]])?.first)
    XCTAssertEqual(start["heading"] as? Int, 0)
    XCTAssertEqual(question["format"] as? String, "osrm")
    XCTAssertFalse(url.absoluteString.contains(" "))
  }
}
