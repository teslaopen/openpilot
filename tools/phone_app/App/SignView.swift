import SwiftUI

extension Color {
  static let sign = Color("Sign")
  static let signQuiet = Color("SignQuiet")
  static let road = Color("Road")
}

/// The road sign: where the comma is going. Its tabs say which comma this is.
struct SignView: View {
  let model: Model
  var onConnect: () -> Void

  private var quiet: Bool { model.going == nil }
  private var paint: Color { quiet ? .signQuiet : .sign }

  var body: some View {
    VStack(alignment: .trailing, spacing: -4) {
      HStack(alignment: .bottom, spacing: 6) {
        ForEach(model.commas) { comma in
          let chosen = comma.id == model.chosen?.id
          Button { model.choose(comma) } label: {
            Text(comma.device)
              .font(.subheadline.weight(.semibold))
              .padding(.horizontal, 14).padding(.top, chosen ? 7 : 5).padding(.bottom, 9)
              .background(chosen ? paint : .signQuiet.opacity(0.55), in: UnevenRoundedRectangle(topLeadingRadius: 9, topTrailingRadius: 9))
              .foregroundStyle(.white.opacity(chosen ? 1 : 0.85))
              .contentShape(.rect)
          }
          .accessibilityAddTraits(chosen ? .isSelected : [])
        }
      }
      .buttonStyle(.plain)
      .padding(.trailing, 16)

      board
        .padding(18)
        .frame(maxWidth: .infinity, minHeight: 124, alignment: .leading)
        .overlay { RoundedRectangle(cornerRadius: 13).strokeBorder(.white, lineWidth: 2.5) }
        .padding(5)
        .background(paint, in: .rect(cornerRadius: 17))
        .foregroundStyle(.white)
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("sign")
    }
    .animation(.snappy(duration: 0.25), value: model.going?.name)
  }

  @ViewBuilder private var board: some View {
    VStack(alignment: .leading, spacing: 5) {
      if let going = model.going {
        if let turn = going.turn {
          HStack(spacing: 14) {
            Image(systemName: Self.arrow(turn.way)).font(.system(size: 36, weight: .bold)).frame(width: 46)
            VStack(alignment: .leading, spacing: 1) {
              Text(turn.distance).font(.title.weight(.bold))
              Text(turn.text).font(.body.weight(.semibold))
            }
          }
          Rectangle().fill(.white.opacity(0.45)).frame(height: 2).padding(.vertical, 7)
        }
        Text(going.name).font(.title2.weight(.bold))
        Text(going.state)
      } else if let problem = model.problem {
        Text("No connection").font(.title2.weight(.bold))
        Text(problem)
      } else if model.chosen == nil {
        Text("No comma yet").font(.title2.weight(.bold))
        Text("Connect one to send it places.")
      } else {
        Text("Where to?").font(.title2.weight(.bold))
        Text(model.answered ? "Tap a place and it goes to the comma." : "Looking for the \(model.chosen?.device ?? "comma")")
      }
    }
  }

  static func arrow(_ way: String) -> String {
    switch way {
    case "there": "mappin.and.ellipse"
    case "uturn": "arrow.uturn.down"
    case _ where way.contains("slight left"): "arrow.up.left"
    case _ where way.contains("slight right"): "arrow.up.right"
    case _ where way.contains("left"): "arrow.turn.up.left"
    case _ where way.contains("right"): "arrow.turn.up.right"
    default: "arrow.up"
    }
  }
}
