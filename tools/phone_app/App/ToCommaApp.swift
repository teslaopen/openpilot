import SwiftUI

@main
struct ToCommaApp: App {
  @State private var model = Model()
  @Environment(\.scenePhase) private var phase

  var body: some Scene {
    WindowGroup {
      HomeView(model: model)
        .task(id: phase) { if phase == .active { await model.keepAsking() } }
    }
  }
}
