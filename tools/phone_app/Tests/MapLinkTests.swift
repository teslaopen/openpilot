import XCTest
@testable import ToComma

final class MapLinkTests: XCTestCase {
  /// The same links as `test_send_destination.py`.
  func testLinks() throws {
    let pin = "!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d40.779092!4d-73.962932"
    for (text, name) in [
      ("https://maps.apple.com/place?address=1000%20Fifth%20Ave&coordinate=40.779092,-73.962932&name=The%20Met&place-id=I1", "The Met"),
      ("https://maps.apple.com/?address=1000%20Fifth%20Ave&ll=40.779092,-73.962932&q=The%20Met", "1000 Fifth Ave"),
      ("https://maps.apple.com/?q=40.779092,-73.962932", "40.77909, -73.96293"),
      ("https://www.google.com/maps/place/The+Met/@40.7,-73.9,17z/data=\(pin)?entry=ttu", "The Met"),
      ("https://www.google.com/maps/search/?api=1&query=40.779092%2C-73.962932", "40.77909, -73.96293"),
      ("https://www.google.com/maps/@40.779092,-73.962932,15z", "40.77909, -73.96293"),
    ] {
      let url = try XCTUnwrap(URL(string: text), text)
      XCTAssertTrue(MapLink.isMap(url), text)
      let place = try XCTUnwrap(MapLink(url).place, text)
      XCTAssertEqual(place.latitude, 40.779092, accuracy: 1e-9, text)
      XCTAssertEqual(place.longitude, -73.962932, accuracy: 1e-9, text)
      XCTAssertEqual(place.name, name, text)
    }
  }

  func testLinksWithoutAPosition() throws {
    let link = MapLink(try XCTUnwrap(URL(string: "https://www.google.com/maps/place/Ferry+Building,+San+Francisco,+CA/data=!4m2!3m1!1s0x0:0x0")))
    XCTAssertNil(link.place)
    XCTAssertEqual(link.search, "Ferry Building, San Francisco, CA")
    XCTAssertNil(MapLink(try XCTUnwrap(URL(string: "https://maps.app.goo.gl/abc?g_st=ic"))).search)
  }

  func testOnlyMaps() throws {
    for text in ["https://evil.example/maps", "https://maps.apple.com.evil.example/", "https://google.evil.example/maps", "https://notgoogle.com/"] {
      XCTAssertFalse(MapLink.isMap(try XCTUnwrap(URL(string: text))), text)
    }
  }

  func testStore() throws {
    let defaults = try XCTUnwrap(UserDefaults(suiteName: "test"))
    defaults.removePersistentDomain(forName: "test")
    let store = Store(defaults: defaults)
    XCTAssertTrue(store.commas.isEmpty)
    store.keep(Comma(device: "comma 4", name: "comma-4.local:8080", number: "172.20.10.5:8080", key: "a"))
    store.keep(Comma(device: "comma 3X", name: "comma-3x.local:8080", number: nil, key: "b"))
    store.keep(Comma(device: "comma 4", name: "comma-4.local:8080", number: "172.20.10.6:8080", key: "c"))
    XCTAssertEqual(store.commas.map(\.key), ["b", "c"])
    let place = Place(name: "Ferry Building", latitude: 37.7955, longitude: -122.3937)
    store.remember(place)
    store.remember(place)
    store.home = place
    XCTAssertEqual(store.recent, [place])
    XCTAssertEqual(store.home, place)
    store.home = nil
    XCTAssertNil(store.home)
  }

  /// The share button finds what the app saved only if both have the same shared storage.
  func testSharedStorage() throws {
    let group = try XCTUnwrap(Bundle.main.object(forInfoDictionaryKey: "AppGroup") as? String)
    XCTAssertNotNil(FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group))
  }
}
