import CoreLocation
import Foundation

/// The phone's position once a second, also with the screen locked. It has to be started while the app is open.
@MainActor
final class Location: NSObject, CLLocationManagerDelegate {
  private let manager = CLLocationManager()
  private var take: (@MainActor (Fix) -> Void)?
  private var refuse: (@MainActor (String) -> Void)?

  override init() {
    super.init()
    manager.delegate = self
    manager.activityType = .automotiveNavigation
    manager.desiredAccuracy = kCLLocationAccuracyBestForNavigation
    manager.pausesLocationUpdatesAutomatically = false
    manager.allowsBackgroundLocationUpdates = true
    manager.showsBackgroundLocationIndicator = true
  }

  func start(_ take: @escaping @MainActor (Fix) -> Void, _ refuse: @escaping @MainActor (String) -> Void) {
    (self.take, self.refuse) = (take, refuse)
    begin()
  }

  func stop() {
    (take, refuse) = (nil, nil)
    manager.stopUpdatingLocation()
  }

  private func begin() {
    guard take != nil else { return }
    switch manager.authorizationStatus {
    case .notDetermined: manager.requestWhenInUseAuthorization()
    case .denied, .restricted: refuse?("This phone's location is off for To comma. Allow it in Settings, or let the comma find the route.")
    default: manager.startUpdatingLocation()
    }
  }

  nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
    MainActor.assumeIsolated { begin() }
  }

  nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
    guard let l = locations.last, l.timestamp.timeIntervalSinceNow > -5 else { return }
    let fix = Fix(latitude: l.coordinate.latitude, longitude: l.coordinate.longitude, course: l.course < 0 ? nil : l.course, speed: max(0, l.speed),
                  accuracy: l.horizontalAccuracy, time: l.timestamp)
    MainActor.assumeIsolated { take?(fix) }
  }

  nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {}  // it goes on trying
}

extension Guide {
  convenience init() {
    let location = Location()
    self.init(link: Link(route: RouteServer.ask,
                         send: { comma, place, route in try await CommaLink.route(comma, place, steps: JSONEncoder().encode(route.steps)) },
                         status: CommaLink.status),
              position: Position(start: location.start, stop: location.stop))
  }
}
