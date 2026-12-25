import Foundation

/// Somewhere to drive to, as the comma's page knows it.
struct Place: Codable, Equatable, Identifiable {
  var name: String
  var detail: String
  var latitude: Double
  var longitude: Double

  var id: String { String(format: "%.5f,%.5f", locale: Locale(identifier: "en_US_POSIX"), latitude, longitude) }

  init(name: String, detail: String = "", latitude: Double, longitude: Double) {
    self.name = name
    self.detail = detail
    self.latitude = latitude
    self.longitude = longitude
  }

  init(from decoder: Decoder) throws {
    let values = try decoder.container(keyedBy: CodingKeys.self)
    name = try values.decode(String.self, forKey: .name)
    detail = try values.decodeIfPresent(String.self, forKey: .detail) ?? ""
    latitude = try values.decode(Double.self, forKey: .latitude)
    longitude = try values.decode(Double.self, forKey: .longitude)
  }

  private enum CodingKeys: String, CodingKey { case name, detail, latitude, longitude }
}
