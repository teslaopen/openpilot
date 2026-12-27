import Foundation
import Observation

/// Keeps the comma's route right while the phone is in the car, also with the screen locked: works out the way, notices a missed turn,
/// and sends the comma each new way. Everything happens when a fix arrives, because that is what wakes the app in the background.
@MainActor @Observable
final class Guide {
  struct Link {
    var route: (Fix, Place) async throws -> Route
    var send: (Comma, Place, Route) async throws -> Status
    var status: (Comma) async throws -> Status
  }
  /// The phone's own position. `start` gives every fix, and the reason if there won't be any.
  struct Position {
    var start: @MainActor (@escaping @MainActor (Fix) -> Void, @escaping @MainActor (String) -> Void) -> Void
    var stop: @MainActor () -> Void
  }

  static let look = 5.0            // seconds between questions to the comma, and between tries without internet
  static let longest = 80.0        // seconds between tries that the route server refuses
  static let silence = 15 * 60.0   // then the car is off, or the phone went away with somebody
  static let there = 150.0, still = 3 * 60.0, parked = 30 * 60.0

  private(set) var comma: Comma?
  private(set) var place: Place?
  private(set) var said = ""       // what it is doing, for the screen
  private(set) var ended: String?  // why it stopped by itself

  @ObservationIgnored private let link: Link
  @ObservationIgnored private let position: Position
  @ObservationIgnored private var follower: Follower?
  @ObservationIgnored private var unsent: Route?
  private enum Need { case nothing, missed, fresh }     // a new way: after a missed turn, or because the comma has none
  @ObservationIgnored private var need = Need.fresh
  @ObservationIgnored private var busy = false
  @ObservationIgnored private var round = 0            // answers from before the last start or stop don't count
  @ObservationIgnored private var refusals = 0
  @ObservationIgnored private var nextRoute = Date.distantPast
  @ObservationIgnored private var nextLook = Date.distantPast
  @ObservationIgnored private var heard: Date?
  @ObservationIgnored private var standing: Date?
  @ObservationIgnored private var moved: Date?

  init(link: Link, position: Position) { (self.link, self.position) = (link, position) }

  var on: Bool { comma != nil }

  func start(_ comma: Comma, _ place: Place) {
    round += 1
    (self.comma, self.place, ended, said) = (comma, place, nil, "Looking for this phone's position.")
    (follower, unsent, need, busy, refusals, heard, standing) = (nil, nil, .fresh, false, 0, nil, nil)
    (nextRoute, nextLook) = (.distantPast, .distantPast)
    moved = nil
    let mine = round
    position.start({ [weak self] fix in Task { await self?.take(fix) } }, { [weak self] why in if self?.round == mine { self?.stop(why) } })
  }

  func stop(_ why: String? = nil) {
    guard on else { return }
    round += 1
    (comma, place, follower, unsent, ended) = (nil, nil, nil, nil, why)
    position.stop()
  }

  func take(_ fix: Fix) async {
    guard let comma, let place else { return }
    if heard == nil { heard = fix.time }
    if moved == nil || fix.speed > 3 { moved = fix.time }
    guard fix.accuracy > 0, fix.accuracy <= 65 else {
      if follower == nil { said = "This phone's position isn't exact yet. If it stays like this, allow Precise Location." }
      return
    }

    let distance = Flat.distance(fix, place.latitude, place.longitude)
    if distance < Self.there, fix.speed < 2 {
      if fix.time.timeIntervalSince(standing ?? fix.time) >= Self.still { return stop("You're there.") }
      standing = standing ?? fix.time
    } else {
      standing = nil
    }
    if fix.time.timeIntervalSince(moved!) > Self.parked { return stop("This phone hasn't moved for 30 minutes.") }
    if fix.time.timeIntervalSince(heard!) > Self.silence { return stop("The \(comma.device) didn't answer for 15 minutes.") }

    let parking = distance < Self.there && fix.speed < 7
    if !parking { follower?.take(fix) }
    if follower?.missed == true, need == .nothing {
      (need, unsent, said) = (.missed, nil, "Finding a new route.")
    } else if follower?.missed == false, need == .missed {  // back on the old one, before there was a new one
      (need, said) = (.nothing, "On this route.")
    }
    guard !busy else { return }
    busy = true
    let mine = round
    await work(fix, comma, place, mine)
    if round == mine { busy = false }
  }

  private func work(_ fix: Fix, _ comma: Comma, _ place: Place, _ mine: Int) async {
    if need != .nothing, fix.time >= nextRoute {
      do {
        let route = try await link.route(fix, place)
        guard round == mine else { return }
        (follower, unsent, need, refusals) = (Follower(route), route, .nothing, 0)
        nextRoute = fix.time + Self.look
        nextLook = .distantPast
      } catch {
        guard round == mine else { return }
        if error as? RouteServer.Failure == .refused { refusals += 1 }
        nextRoute = fix.time + min(Self.longest, refusals == 0 ? Self.look : 10 * pow(2, Double(refusals - 1)))
        said = refusals == 0 ? "No internet. Trying again." : "The route server isn't answering. Trying again."
      }
    }
    guard fix.time >= nextLook else { return }
    nextLook = fix.time + Self.look
    do {
      let status: Status
      if let route = unsent {
        status = try await link.send(comma, place, route)
        guard round == mine else { return }
        if unsent == route { unsent = nil }
        said = "On this route."
      } else {
        status = try await link.status(comma)
        guard round == mine else { return }
      }
      heard = fix.time
      guard let going = status.going else { return stop("Directions ended.") }
      if let there = going.place, there.id != place.id { return stop("The \(comma.device) is going somewhere else.") }
      if going.route == false, unsent == nil { need = .fresh }   // the comma started again
    } catch let error as CommaError {
      guard round == mine else { return }
      if case .silent = error { said = "The \(comma.device) isn't answering. Trying again." } else { stop(error.errorDescription) }
    } catch {}
  }
}
