import CoreLocation
import XCTest

/// The free Macs at GitHub can be very slow.
private let patience: TimeInterval = 4

/// The whole way against two pretend commas (pretend_comma.py): connect, search, go, switch, share, end. It keeps a picture of each screen.
final class FlowTests: XCTestCase {
  let app = XCUIApplication()

  override func setUp() {
    continueAfterFailure = true  // the later screens are worth a picture too
    app.launchArguments = ["-fresh"]
    app.launchEnvironment["COMMA_HOSTS"] = "127.0.0.1:8080,127.0.0.1:8081"
    app.launchEnvironment["ROUTE_SERVER"] = "http://127.0.0.1:8090/route"
  }

  override func record(_ issue: XCTIssue) {
    picture("problem \(Int(Date().timeIntervalSince1970) % 100000)")
    super.record(issue)
  }

  private func picture(_ name: String) {
    let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
    picture.name = name
    picture.lifetime = .keepAlways
    add(picture)
  }

  private func connect(_ device: String) {
    let button = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", device)).firstMatch, again = app.buttons["Look again"].firstMatch
    for _ in 0..<5 where !button.waitForExistence(timeout: 20) { if again.exists { again.tap() } }
    button.waitThenTap(5)
    let code = app.textFields["code"]
    XCTAssertTrue(code.waitForExistence(timeout: 5 * patience))
    code.tap()
    if device == "comma 4" {
      code.typeText("000000")
      XCTAssertTrue(app.staticTexts["That is not the code on the comma."].waitForExistence(timeout: 10 * patience))
      picture("2 wrong code")
    }
    code.typeText("123456")
  }

  func testEverything() throws {
    app.launch()
    picture("1 first start")
    app.buttons["Connect a comma"].firstMatch.waitThenTap(10)
    connect("comma 4")
    let sign = app.descendants(matching: .any)["sign"].firstMatch
    XCTAssertTrue(sign.waitForExistence(timeout: 10 * patience))
    wait(sign, says: "Where to?")
    picture("3 connected")

    app.buttons["Connect or disconnect a comma"].firstMatch.waitThenTap(5)
    XCTAssertTrue(app.staticTexts["Connect again with a new code"].firstMatch.waitForExistence(timeout: 15 * patience))
    picture("4 both found")
    connect("comma 3X")
    app.buttons["comma 4"].firstMatch.waitThenTap(10)

    let search = app.textFields["search"]
    search.waitThenTap(10)
    search.typeText("Ferry Building San Francisco")
    Thread.sleep(forTimeInterval: 4)
    picture("5 search")
    search.typeText("\n")
    let first = app.buttons.containing(NSPredicate(format: "label CONTAINS[c] 'Ferry Building'")).firstMatch
    XCTAssertTrue(first.waitForExistence(timeout: 20 * patience))
    picture("6 results")
    first.press(forDuration: 1.2)
    app.buttons["Save as Home"].firstMatch.waitThenTap(5)
    be(37.7749, -122.4194)
    first.tap()
    let allow = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow While Using App"].firstMatch
    XCTAssertTrue(allow.waitForExistence(timeout: 15 * patience))
    picture("7 location")
    allow.tap()
    wait(sign, says: "Oak Street", 15)
    let guide = app.staticTexts["guide"].firstMatch
    for i in 0..<20 where !guide.exists || !guide.label.contains("On this route") { be(37.7749, -122.4190 + 0.0002 * Double(i)) }
    wait(guide, says: "On this route")
    picture("7 going")
    XCTAssertEqual(sent(), 1)

    // In the background, past the corner, and then away from the route
    XCUIDevice.shared.press(.home)
    Thread.sleep(forTimeInterval: 3)
    for i in 0..<8 { be(37.7749, -122.4140 + 0.0002 * Double(i)) }
    XCTAssertEqual(sent(), 1)
    for i in 0..<20 where sent() < 2 { be(37.7780 + 0.0002 * Double(i), -122.4100) }
    XCTAssertEqual(sent(), 2, "no new route after a missed turn, with the app in the background")
    picture("7 in the background")
    app.activate()
    wait(guide, says: "On this route")

    app.buttons["comma 3X"].firstMatch.tap()
    wait(sign, says: "Where to?", 15)
    app.buttons["comma 4"].firstMatch.tap()
    app.buttons["End directions"].firstMatch.waitThenTap(15)
    wait(sign, says: "Where to?", 15)

    app.buttons["test share"].firstMatch.waitThenTap(5)
    Thread.sleep(forTimeInterval: 3)
    picture("8 share sheet")
    let sheet = app.cells.matching(NSPredicate(format: "label CONTAINS[c] 'To comma'")).firstMatch
    if !sheet.waitForExistence(timeout: 5) { print(app.debugDescription) }
    sheet.waitThenTap(5)
    let send = app.buttons["Send to comma 3X"].firstMatch
    XCTAssertTrue(send.waitForExistence(timeout: 15 * patience))
    Thread.sleep(forTimeInterval: 1.5)
    picture("9 share")
    send.tap()
    XCTAssertTrue(app.staticTexts["The Met is on the comma 3X"].firstMatch.waitForExistence(timeout: 15 * patience))
    picture("10 shared")
    app.terminate()
    app.launchArguments = []
    app.launch()
    wait(app.descendants(matching: .any)["sign"].firstMatch, says: "The Met", 20)
    picture("11 after sharing")
  }

  /// The simulated iPhone says where it is only when that changes.
  private func be(_ latitude: Double, _ longitude: Double) {
    XCUIDevice.shared.location = XCUILocation(location: CLLocation(latitude: latitude, longitude: longitude))
    Thread.sleep(forTimeInterval: 1)
  }

  /// How many routes the pretend comma 4 got, by its log. The simulated iPhone can read the Mac's files.
  private func sent() -> Int {
    ((try? String(contentsOfFile: "/tmp/comma4.txt", encoding: .utf8)) ?? "").components(separatedBy: "a route from the phone").count - 1
  }

  private func wait(_ element: XCUIElement, says text: String, _ timeout: TimeInterval = 10) {
    let found = expectation(for: NSPredicate(format: "label CONTAINS %@", text), evaluatedWith: element)
    if XCTWaiter().wait(for: [found], timeout: timeout * patience) != .completed {
      picture("failed")
      XCTFail("no \"\(text)\" in \"\(element.exists ? element.label : "nothing")\"")
    }
  }
}

extension XCUIElement {
  func waitThenTap(_ timeout: TimeInterval, file: StaticString = #filePath, line: UInt = #line) {
    guard waitForExistence(timeout: timeout * patience) else { return XCTFail("\(self) isn't there", file: file, line: line) }
    tap()
  }
}
