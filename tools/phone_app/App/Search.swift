import Foundation
import MapKit
import Observation

/// Suggestions while typing, and places for what was typed or pasted.
@MainActor @Observable
final class Search: NSObject, MKLocalSearchCompleterDelegate {
  var text = ""
  private(set) var guesses: [MKLocalSearchCompletion] = []
  private(set) var places: [Place] = []
  private(set) var said: String?
  @ObservationIgnored private lazy var completer: MKLocalSearchCompleter = {
    let completer = MKLocalSearchCompleter()
    completer.delegate = self
    completer.resultTypes = [.address, .pointOfInterest]
    return completer
  }()
  @ObservationIgnored private var asked = ""

  private var isLink: Bool { text.contains("://") }

  func typed(near: Place?) {
    guard text != asked else { return }
    (places, said) = ([], nil)
    if isLink {
      guesses = []
      Task { await run(near: near) }
    } else if text.trimmingCharacters(in: .whitespaces).isEmpty {
      guesses = []
    } else {
      if let near { completer.region = Finder.region(around: near) }
      completer.queryFragment = text
    }
  }

  func run(near: Place?) async {
    let words = text.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !words.isEmpty else { return }
    asked = text
    (guesses, said) = ([], "Searching")
    let found = isLink || MapLink.position(words) != nil ? [await Finder.shared(words, near: near)].compactMap { $0 } : await Finder.search(words, near: near)
    guard asked == text else { return }
    places = found
    said = found.isEmpty ? "Nothing found. Try the street and town, or check this phone's internet." : nil
  }

  func open(_ guess: MKLocalSearchCompletion, near: Place?) async -> Place? {
    let request = MKLocalSearch.Request(completion: guess)
    if let near { request.region = Finder.region(around: near) }
    guard let item = try? await MKLocalSearch(request: request).start().mapItems.first else {
      said = "Apple's search didn't answer. Try again."
      return nil
    }
    return Finder.place(item)
  }

  func clear() {
    (text, asked, guesses, places, said) = ("", "", [], [], nil)
  }

  nonisolated func completerDidUpdateResults(_ completer: MKLocalSearchCompleter) {
    MainActor.assumeIsolated {
      guard text != asked, !isLink, !text.isEmpty else { return }
      guesses = completer.results
    }
  }

  nonisolated func completer(_ completer: MKLocalSearchCompleter, didFailWithError error: Error) {}
}
