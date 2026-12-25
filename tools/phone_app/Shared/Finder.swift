import Foundation
import MapKit

/// Finds the place somebody shared or typed. Apple's search knows shops and house numbers that OpenStreetMap doesn't.
enum Finder {
  static func search(_ text: String, near: Place?) async -> [Place] {
    let request = MKLocalSearch.Request()
    request.naturalLanguageQuery = text
    if let near { request.region = region(around: near) }
    guard let answer = try? await MKLocalSearch(request: request).start() else { return [] }
    return answer.mapItems.map(place)
  }

  static func region(around place: Place) -> MKCoordinateRegion {
    MKCoordinateRegion(center: CLLocationCoordinate2D(latitude: place.latitude, longitude: place.longitude), latitudinalMeters: 80_000, longitudinalMeters: 80_000)
  }

  static func place(_ item: MKMapItem) -> Place {
    let mark = item.placemark
    let street = [mark.subThoroughfare, mark.thoroughfare].compactMap { $0 }.joined(separator: " ")
    let name = item.name ?? (street.isEmpty ? "Place" : street)
    let detail = [street, mark.locality ?? "", mark.administrativeArea ?? ""].filter { !$0.isEmpty && $0 != name }.joined(separator: ", ")
    return Place(name: name, detail: detail, latitude: mark.coordinate.latitude, longitude: mark.coordinate.longitude)
  }

  /// What a maps app shared: a link, a position or an address. Nil when only the comma may still make something of it.
  static func shared(_ text: String, near: Place?) async -> Place? {
    let words = text.split(whereSeparator: \.isWhitespace).map(String.init)
    if var url = words.lazy.compactMap({ $0.lowercased().hasPrefix("http") ? URL(string: $0) : nil }).first {
      guard MapLink.isMap(url) else { return nil }
      var link = MapLink(url)
      if link.place == nil, link.search == nil, let full = await followed(url) {
        url = full
        link = MapLink(full)
      }
      if let place = link.place { return place }
      guard let search = link.search else { return nil }
      return await Self.search(search, near: near).first
    }
    if let (latitude, longitude) = MapLink.position(text) {
      return Place(name: String(format: "%.5f, %.5f", latitude, longitude), latitude: latitude, longitude: longitude)
    }
    return await search(text, near: near).first
  }

  /// Where a short link leads, going only from one maps address to the next.
  private static func followed(_ url: URL) async -> URL? {
    final class Follow: NSObject, URLSessionTaskDelegate {
      var last: URL?
      func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                      newRequest request: URLRequest) async -> URLRequest? {
        guard let next = request.url, MapLink.isMap(next) else { return nil }
        last = next
        let link = MapLink(next)
        return link.place != nil || link.search != nil ? nil : request
      }
    }
    let follow = Follow()
    var request = URLRequest(url: url, timeoutInterval: 10)
    request.setValue("bytes=0-0", forHTTPHeaderField: "Range")
    _ = try? await URLSession(configuration: .ephemeral).data(for: request, delegate: follow)
    return follow.last
  }
}
