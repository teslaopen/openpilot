import Foundation

/// What a link from Apple Maps or Google Maps says about a place. The same rules as `send_destination.py` on the comma.
struct MapLink: Equatable {
  var latitude: Double?
  var longitude: Double?
  var name: String?      // for the screen
  var search: String?    // for a search, when the link has no position

  static func isMap(_ url: URL) -> Bool {
    let host = (url.host() ?? "").lowercased()
    return ["maps.apple.com", "maps.apple", "maps.app.goo.gl", "goo.gl"].contains(host)
      || host.wholeMatch(of: /((www|maps)\.)?google(\.[a-z]{2,3}){1,2}/) != nil
  }

  static func position(_ text: String?) -> (Double, Double)? {
    guard let text, let match = text.wholeMatch(of: /\s*(?:loc:)?([-+]?\d{1,3}(?:\.\d+)?)\s*,\s*([-+]?\d{1,3}(?:\.\d+)?)\s*/),
          let latitude = Double(match.1), let longitude = Double(match.2), abs(latitude) <= 90, abs(longitude) <= 180 else { return nil }
    return (latitude, longitude)
  }

  init(_ url: URL) {
    let parts = URLComponents(url: url, resolvingAgainstBaseURL: true)
    var query: [String: String] = [:]
    for item in parts?.queryItems ?? [] where query[item.name] == nil {
      query[item.name] = item.value?.replacingOccurrences(of: "+", with: " ")
    }
    let encoded = parts?.percentEncodedPath ?? ""
    let path = encoded.replacingOccurrences(of: "+", with: " ").removingPercentEncoding ?? encoded

    name = query["name"] ?? query["address"]
    search = query["address"]
    var found: (Double, Double)?
    // The pin itself first. Google's @ and Apple's center are only where the map was looking, so they come last.
    if let pin = path.matches(of: /!3d([-+]?\d{1,3}(?:\.\d+)?)!4d([-+]?\d{1,3}(?:\.\d+)?)/).last {
      found = Self.position("\(pin.1),\(pin.2)")
    }
    for key in ["coordinate", "destination", "daddr", "q", "query", "ll"] {
      guard let value = query[key] else { continue }
      if found == nil { found = Self.position(value) }
      if search == nil, Self.position(value) == nil { search = value }
    }
    if search == nil, let place = path.firstMatch(of: /\/(?:place|search|dir\/[^\/]*)\/([^\/@]+)/) {
      search = String(place.1)
      if found == nil { found = Self.position(search) }
    }
    if found == nil, search == nil {
      if let view = path.firstMatch(of: /\/@([-+]?\d{1,3}(?:\.\d+)?),([-+]?\d{1,3}(?:\.\d+)?)/) {
        found = Self.position("\(view.1),\(view.2)")
      } else {
        found = Self.position(query["center"])
      }
    }
    if let found { (latitude, longitude) = (found.0, found.1) }
    name = name ?? search
  }

  /// The place itself, when the link has a position.
  var place: Place? {
    guard let latitude, let longitude else { return nil }
    return Place(name: name ?? String(format: "%.5f, %.5f", latitude, longitude), latitude: latitude, longitude: longitude)
  }
}
