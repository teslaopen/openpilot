"""Comma 3X driving view, direction B quick controls, behind NAPNewLook.

handover() is the one call from augmented_road_view.py. Switch off: it
returns False before drawing or touching anything, and the stock screen
runs exactly as today. Switch on: it draws the whole driving view,
reusing the stock camera, model renderer, navigation, developer HUD and
live-tune panel, and replacing the stock HUD, LIMIT/TUNE buttons, lane
position control, driver face icon and regen banner with the new look:
speed/MAX/LIMIT largest, most-used controls on see-through edge rails
(first set always visible, second set behind MORE). Direction A remains
out (Claude, 2026-12-24); layout/colors/state are shared. Held files
(live_tune, cruise tuning, speedlimit/) are not edited;
the tuning panel is toggled and placed through its existing interface.

Performance: no blur, no per-frame allocation beyond small tuples, text
widths cached by (font, text, size) on top of measure_text_cached, and
display strings rebuilt only from cheap state derivation. The switch is
read at most once a second.
"""
import time

from openpilot.selfdrive.ui.newlook import colors, controls, layout, state

PARAM = "NAPNewLook"
_SWITCH_READ_PERIOD_S = 1.0
_switch_cache = {"value": False, "read_at": 0.0}
_touch_rects: dict[str, tuple[float, float, float, float]] = {}
_width_cache: dict[tuple[int, str, int], float] = {}


def _switch_on(params) -> bool:
  now = time.monotonic()
  if now - _switch_cache["read_at"] >= _SWITCH_READ_PERIOD_S:
    _switch_cache["value"] = bool(params.get_bool(PARAM))
    _switch_cache["read_at"] = now
  return _switch_cache["value"]


def owns_touch(pos) -> bool:
  """True when a tap belongs to a new-look control, so the road view must
  not also open the sidebar. Empty while the switch is off."""
  return any(x <= pos.x <= x + w and y <= pos.y <= y + h for x, y, w, h in _touch_rects.values())


def handover(view, rect) -> bool:
  """Draw the new-look driving view if the switch is on. Returns True when
  it drew, False when the stock screen should draw as today."""
  from openpilot.selfdrive.ui.ui_state import ui_state
  if not _switch_on(ui_state.params):
    _touch_rects.clear()
    return False
  _render_b(view, rect)
  return True


def _age(sm, service: str) -> float | None:
  return time.monotonic() - sm.recv_time[service] if sm.seen[service] else None


def _draw_banner(box, alert, bold, semi, centred, C) -> None:
  """Regen won't be enough: see-through red bottom band, road visible above
  it, solid top edge, white text >= 4.5:1 over bright and dark road.
  The fill is a filled rectangle (draw_rectangle_rec), never an outline."""
  import raylib_nb as rl
  rl.draw_rectangle_rec(box, C(colors.BANNER))
  rl.draw_rectangle_rec(rl.Rectangle(box.x, box.y, box.width, 10), C(colors.BANNER_EDGE))
  centred(bold, alert.text1, 130, box, box.y + 56, colors.WHITE)
  if alert.text2:
    centred(semi, alert.text2, 66, box, box.y + 228, colors.WHITE)



# --- Direction B: quick controls (owner pick, Claude 2026-12-24 4:51 PM) ---
_more = [False]
_toast: list = ["", 0.0]
_values: dict = {"read_at": 0.0}
_widgets: dict = {}   # name -> Widget, one per control (Claude: no tap-through)
_ctx: dict = {}       # this frame's act() for the widgets to call


def _show_toast(text: str) -> None:
  _toast[0], _toast[1] = text, time.monotonic() + 2.5


def _read_values(params) -> dict:
  """Present setting values, re-read at most twice a second (params reads
  are file IO); a tap updates its own value at once."""
  now = time.monotonic()
  if now - _values["read_at"] < 0.5:
    return _values
  from openpilot.selfdrive.controls.lib.driving_prefs import (
    PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM, clamp_follow_distance, clamp_lane_offset_cm)
  _values.update(
    read_at=now,
    lane_cm=clamp_lane_offset_cm(params.get(PARAM_LANE_OFFSET_CM, return_default=True)),
    gap_step=clamp_follow_distance(params.get(PARAM_FOLLOW_DISTANCE, return_default=True)),
    limit_offset=int(params.get("NAPSpeedLimitOffset", return_default=True) or 0),
    steering_stays_on=bool(params.get("NAPSteeringStaysOn", return_default=True)),
    lane_change=bool(params.get_bool("NAPSignalLaneChange")),
  )
  try:
    dim = params.get(controls.DIM_PARAM, return_default=True)
    _values["dim"] = None if dim is None else max(0, min(2, int(dim)))
  except Exception:
    _values["dim"] = None  # key not landed yet: control says "not yet"
  return _values


def _open_warning(title: str, why: str, accept: str, decline: str, on_accept) -> None:
  """The shared warning dialog: speed visible, closes as declined on a
  driving alert or after 15 s untouched, may_accept() decides whether an
  accept counts (ui/lib/warning_gate.py, landed preapone 58482e42f)."""
  from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
  from openpilot.system.ui.lib.application import gui_app
  from openpilot.system.ui.widgets import DialogResult

  def answered(result):
    if result == DialogResult.CONFIRM:
      on_accept()
      _values["read_at"] = 0.0

  gui_app.push_widget(WarningDialog(title, why, decline, answered, accept))


def _render_b(view, rect) -> None:
  import raylib_nb as rl
  from openpilot.cereal import log
  from openpilot.selfdrive.controls.lib.driving_prefs import lane_offset_label, preap_follow_seconds
  from openpilot.selfdrive.monitoring.toggle import (
    FIRST_TIME_TEXT, FIRST_TIME_TITLE, ICON_BLOCKED_CRITICAL_ALERT, ICON_NEEDS_ACKNOWLEDGEMENT,
    ICON_TURNED_OFF, ICON_TURNED_ON, TOAST_ON, WARNING_MOVING, WARNING_MOVING_WHY,
    acknowledge_and_turn_off, toggle_from_icon)
  from openpilot.selfdrive.ui import UI_BORDER_SIZE
  from openpilot.selfdrive.ui.lib.car_set_speed import car_set_speed
  from openpilot.selfdrive.ui.lib.speed_limit import is_held, limit_number, offset_text, road_limit, toggle_assist
  from openpilot.selfdrive.ui.onroad.alert_renderer import get_alert, is_banner
  from openpilot.selfdrive.ui.lib.warning_gate import driving_alert as gate_driving_alert, may_accept
  from openpilot.selfdrive.ui.onroad.cameraview import CameraView
  from openpilot.selfdrive.ui.widgets.warning_dialog import WarningDialog
  from openpilot.system.ui.widgets import DialogResult, Widget
  from openpilot.selfdrive.ui.ui_state import ui_state, UIStatus
  from openpilot.system.ui.lib.application import gui_app, FontWeight
  from openpilot.system.ui.lib.multilang import tr
  from openpilot.system.ui.lib.text_measure import measure_text_cached

  if not ui_state.started:
    return
  sm = ui_state.sm
  view._switch_stream_if_needed(sm)
  view._update_calibration()
  content = rl.Rectangle(rect.x + UI_BORDER_SIZE, rect.y + UI_BORDER_SIZE,
                         rect.width - 2 * UI_BORDER_SIZE, rect.height - 2 * UI_BORDER_SIZE)
  view._content_rect = content
  sx, sy = content.width / layout.SCREEN_W, content.height / layout.SCREEN_H
  Q = layout.QUICK

  def R(r: layout.Rect) -> rl.Rectangle:
    return rl.Rectangle(content.x + r[0] * sx, content.y + r[1] * sy, r[2] * sx, r[3] * sy)

  def C(c: colors.RGBA) -> rl.Color:
    return rl.Color(*c)

  bold, semi, medium = (gui_app.font(w) for w in (FontWeight.BOLD, FontWeight.SEMI_BOLD, FontWeight.MEDIUM))
  night = 0 <= ui_state.light_sensor < 35
  panel = colors.PANEL_NIGHT if night else colors.PANEL_DAY
  params = ui_state.params
  values = _read_values(params)

  def text_width(font, text: str, size: int) -> float:
    key = (id(font), text, size)
    if key not in _width_cache:
      if len(_width_cache) > 256:
        _width_cache.clear()
      _width_cache[key] = measure_text_cached(font, text, size).x
    return _width_cache[key]

  def centred(font, text: str, size: int, box: rl.Rectangle, y: float, color) -> None:
    rl.draw_text_ex(font, text, rl.Vector2(box.x + (box.width - text_width(font, text, size)) / 2, y), size, 0, C(color))

  def left(font, text: str, size: int, x: float, y: float, color) -> None:
    rl.draw_text_ex(font, text, rl.Vector2(x, y), size, 0, C(color))

  def card(box: rl.Rectangle, fill, line=colors.CARD_LINE, line_px: float = 3) -> None:
    rl.draw_rectangle_rounded(box, 0.14, 10, C(fill))
    rl.draw_rectangle_rounded_lines_ex(box, 0.14, 10, line_px, C(line))

  def fit_size(font, text: str, size: int, max_w: float) -> int:
    while size > 26 and text_width(font, text, size) > max_w:
      size -= 2
    return size

  rl.begin_scissor_mode(int(content.x), int(content.y), int(content.width), int(content.height))
  CameraView._render(view, content)

  alert = get_alert(sm)
  banner = alert is not None and is_banner(alert.alert_type)
  full_alert = alert is not None and not banner and \
    sm["selfdriveState"].alertSize == log.SelfdriveState.AlertSize.full
  if banner and view._live_tune.is_open:
    view._live_tune.toggle()  # the banner dismisses the tuning sheet at once

  known_path = state.path_known(model_age_s=_age(sm, "modelV2"), model_valid=sm.valid["modelV2"],
                                radar_age_s=_age(sm, "radarState"), radar_valid=sm.valid["radarState"])
  if known_path:
    view.model_renderer.render(content)

  car = sm["carState"]
  car_age, car_valid = _age(sm, "carState"), sm.valid["carState"]
  metric = ui_state.is_metric

  # MAX left, LIMIT right, speed centre with no box, pills beside speed:
  # the largest things, exactly as direction A.
  max_box = R(Q.max_card)
  max_d = state.max_display(age_s=car_age, valid=car_valid, v_cruise_cluster=car.vCruiseCluster, is_metric=metric)
  card(max_box, panel, line=colors.GREEN if not max_d.unknown else colors.AMBER, line_px=5)
  centred(semi, tr("MAX"), 44, max_box, max_box.y + 22, colors.AMBER if max_d.unknown else colors.GREEN)
  centred(bold, max_d.text, 130, max_box, max_box.y + 72, colors.WHITE)
  centred(semi, tr(max_d.sub_line), 36, max_box, max_box.y + 202, colors.AMBER if max_d.unknown else colors.SUB)
  car_set = car_set_speed(ui_state.CP, car, metric) if not max_d.unknown else None
  if car_set is not None:
    centred(semi, f"{tr('car set')} {car_set}", 32, max_box, max_box.y + 240, colors.SUB)

  speed_box = R(Q.speed)
  speed_d = state.speed_display(age_s=car_age, valid=car_valid, v_ego=car.vEgo,
                                v_ego_cluster=car.vEgoCluster, is_metric=metric)
  digit_color = colors.AMBER if speed_d.unknown else colors.WHITE
  dx = speed_box.x + (speed_box.width - text_width(bold, speed_d.text, 230)) / 2
  for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4)):
    rl.draw_text_ex(bold, speed_d.text, rl.Vector2(dx + ox, speed_box.y + 36 + oy), 230, 0, C(colors.DIGIT_EDGE))
  rl.draw_text_ex(bold, speed_d.text, rl.Vector2(dx, speed_box.y + 36), 230, 0, C(digit_color))
  centred(medium, tr(speed_d.unit_line), 54, speed_box, speed_box.y + 276,
          colors.AMBER if speed_d.unknown else colors.WHITE)

  cc_age, cc_valid = _age(sm, "carControl"), sm.valid["carControl"]
  steering = state.pill_display("STEERING", age_s=cc_age, valid=cc_valid,
                                active=bool(sm["carControl"].latActive) if sm.seen["carControl"] else None)
  following = state.pill_display("FOLLOWING", age_s=cc_age, valid=cc_valid,
                                 active=bool(sm["carControl"].longActive) if sm.seen["carControl"] else None)
  for pill, box_r in ((steering, Q.steering_pill), (following, Q.following_pill)):
    box = R(box_r)
    fill = colors.AMBER_BG if pill.unknown else colors.GREEN_BG if pill.state == "ON" else colors.GREY_BG
    ink = colors.AMBER if pill.unknown else colors.GREEN if pill.state == "ON" else colors.SUB
    card(box, fill, line=ink, line_px=4)
    centred(bold, f"{tr(pill.label)} {tr(pill.state)}", 38, box, box.y + 24, ink)

  limit_box = R(Q.limit_card)
  limit_ms, why = road_limit(sm)
  held = ui_state.speed_limit_assist and is_held(sm)
  limit_d = state.limit_display(limit_ms=limit_ms, why=why, held=held, assist_on=ui_state.speed_limit_assist,
                                number_text=limit_number(limit_ms, metric) if limit_ms > 0 else "",
                                offset_text=offset_text(ui_state.speed_limit_offset, metric))
  accent = {"known": colors.GREEN, "held": colors.BLUE}.get(limit_d.kind, colors.AMBER)
  if not ui_state.speed_limit_assist:
    accent = colors.SUB
  card(limit_box, panel, line=accent, line_px=5)
  centred(semi, tr(limit_d.title), 44, limit_box, limit_box.y + 22, accent)
  centred(bold, limit_d.body, 130 if limit_d.kind in ("known", "held") else 52, limit_box,
          limit_box.y + (72 if limit_d.kind in ("known", "held") else 104), colors.WHITE)
  state_line = limit_d.state_line.replace("follow limit:", "follow:")
  centred(semi, tr(state_line), fit_size(semi, tr(state_line), 36, limit_box.width - 24),
          limit_box, limit_box.y + 202, accent)

  # --- quick-control rails ---
  tune = view._live_tune.tune.tune  # CruiseTune values, via live_tune.py
  accel_name = controls.accel_preset_name(tune.up_strength, tune.jerk_up, tune.up_soon)
  dm_on = ui_state.driver_monitoring_enabled

  def rail_label(box: rl.Rectangle, text: str, tag: str = "", tag_top: bool = False) -> None:
    size = fit_size(semi, tr(text), 38, box.width - 56 - (text_width(semi, tr(tag), 34) if tag and tag_top else 0))
    left(semi, tr(text), size, box.x + 28, box.y + 10, colors.SUB)
    if tag:
      rl.draw_text_ex(semi, tr(tag), rl.Vector2(box.x + box.width - 28 - text_width(semi, tr(tag), 34),
                                                 box.y + (12 if tag_top else box.height - 46)), 34, 0, C(colors.AMBER))

  def stepper(card_r: layout.Rect, value_text: str, value_size: int = 64) -> None:
    rects = layout.stepper_rects(card_r)
    for part, glyph in (("minus", "−"), ("plus", "+")):
      box = R(rects[part])
      card(box, colors.BUTTON)
      centred(bold, glyph, 84, box, box.y + 36, colors.WHITE)
    vbox = R(rects["value"])
    centred(bold, value_text, fit_size(bold, value_text, value_size, vbox.width - 8),
            vbox, vbox.y + (160 - value_size) / 2 - 6, colors.WHITE)

  def segments(card_r: layout.Rect, names: tuple, selected: int | None) -> None:
    for i, rect in enumerate(layout.segment_rects(card_r, len(names))):
      box = R(rect)
      sel = i == selected
      card(box, colors.GREEN_BG if sel else colors.BUTTON,
           line=colors.GREEN if sel else colors.CARD_LINE, line_px=5 if sel else 3)
      centred(bold, tr(names[i]), fit_size(bold, tr(names[i]), 34, box.width - 12),
              box, box.y + 62, colors.GREEN if sel else colors.WHITE)

  def toggle_card(card_r: layout.Rect, title: str, on: bool, *, dm: bool = False, tag: str = "") -> None:
    box = R(card_r)
    edge = colors.GREEN if on else colors.RED if dm else colors.CARD_LINE
    card(box, panel, line=edge, line_px=5 if (on or dm) else 3)
    rail_label(box, title, tag)
    word = "ON" if on else "OFF"
    ink = colors.GREEN if on else colors.RED if dm else colors.SUB
    left(bold, tr(word), 92, box.x + 36, box.y + 86, ink)
    switch = rl.Rectangle(box.x + box.width - 236, box.y + 84, 200, 96)
    fill = (18, 120, 80, 255) if on else colors.RED_BG if dm else colors.SWITCH_OFF
    rl.draw_rectangle_rounded(switch, 0.5, 10, C(fill))
    rl.draw_rectangle_rounded_lines_ex(switch, 0.5, 10, 4, C(edge))
    knob_x = switch.x + (152 if on else 48)
    rl.draw_circle(int(knob_x), int(switch.y + 48), 36, C(colors.WHITE))

  def big_button(box_r: layout.Rect, title: str, sub: str) -> None:
    box = R(box_r)
    card(box, panel, line=colors.WHITE, line_px=4)
    centred(bold, tr(title), fit_size(bold, tr(title), 56, box.width - 48), box, box.y + 34, colors.WHITE)
    centred(semi, tr(sub), fit_size(semi, tr(sub), 34, box.width - 48), box, box.y + 104, colors.SUB)

  if not _more[0]:
    toggle_card(Q.card("left", 0), "Driver monitoring", dm_on, dm=True)
    box = R(Q.card("left", 1)); card(box, panel); rail_label(box, "Lane position")
    stepper(Q.card("left", 1), tr(lane_offset_label(values["lane_cm"])), 52)
    box = R(Q.card("right", 0)); card(box, panel); rail_label(box, "Following distance")
    stepper(Q.card("right", 0), f"{preap_follow_seconds(values['gap_step']):.1f} s")
    box = R(Q.card("right", 1)); card(box, panel)
    rail_label(box, "Acceleration", tag="Own" if accel_name == "Own" else "", tag_top=True)
    segments(Q.card("right", 1), controls.ACCEL_NAMES,
             controls.ACCEL_NAMES.index(accel_name) if accel_name in controls.ACCEL_NAMES else None)
    big_button(Q.button("left"), "MORE", "offset · steering · dimming")
    big_button(Q.button("right"), "CLOSE" if view._live_tune.is_open else "TUNE",
               "standard" if view._live_tune.tune.is_standard else "changed")
  else:
    box = R(Q.card("left", 0)); card(box, panel); rail_label(box, "Limit offset")
    offset = values["limit_offset"]
    shown = round(offset * 1.609344) if metric else offset
    stepper(Q.card("left", 0), f"{shown:+d} {'km/h' if metric else 'mph'}" if offset else
            f"0 {'km/h' if metric else 'mph'}", 48)
    toggle_card(Q.card("left", 1), "Steering stays on braking", values["steering_stays_on"])
    toggle_card(Q.card("right", 0), "Lane change on signal", values["lane_change"],
                tag="" if values["lane_change"] else "warning first")
    box = R(Q.card("right", 1)); card(box, panel)
    rail_label(box, "Screen dimming", tag="not yet" if values["dim"] is None else "", tag_top=True)
    segments(Q.card("right", 1), controls.DIM_NAMES, values["dim"])
    big_button(Q.button("left"), "BACK", "monitoring · lane · gap")
    big_button(Q.button("right"), "Save last minute",
               "for a report" if controls.SAVE_LAST_MINUTE_PARAM else "not yet")

  # Touch targets: exactly the drawn controls, each a Widget rendered
  # below, so a warning or settings screen on top takes the tap and
  # nothing reaches what lies behind (Claude review, 2026-12-24).
  # Under the banner or a full alert only driver monitoring stays tappable.
  _touch_rects.clear()
  if banner or full_alert:
    if full_alert:
      _more[0] = False  # driver monitoring stays one tap away
    targets = {"driver_monitoring": Q.card("left", 0)} if not _more[0] else {}
  else:
    targets = layout.quick_targets(_more[0])
    if view._live_tune.is_open:
      # the stock panel covers the left rail: its controls are not rendered
      targets = {n: r for n, r in targets.items()
                 if not layout.overlaps(r, Q.tune_panel) or n == "tune"}
      b = R(Q.tune_panel)
      _touch_rects["tune_panel"] = (b.x, b.y, b.width, b.height)
  for name, rect in targets.items():
    b = R(rect)
    _touch_rects[name] = (b.x, b.y, b.width, b.height)

  def act(name: str) -> None:
    from openpilot.selfdrive.controls.lib.driving_prefs import PARAM_FOLLOW_DISTANCE, PARAM_LANE_OFFSET_CM
    if name == "limit":
      ui_state.speed_limit_assist = not ui_state.speed_limit_assist
      toggle_assist(params, ui_state.speed_limit_assist)
    elif name == "more":
      _more[0] = True
    elif name == "back":
      _more[0] = False
    elif name == "tune":
      view._live_tune.toggle()
    elif name == "driver_monitoring":
      ss = sm["selfdriveState"]
      critical = ss.alertStatus == log.SelfdriveState.AlertStatus.critical or \
        ss.alertSize == log.SelfdriveState.AlertSize.full
      outcome = toggle_from_icon(params, critical_alert=critical)
      if outcome == ICON_TURNED_ON:
        ui_state.driver_monitoring_enabled = True
        _show_toast(TOAST_ON)
      elif outcome == ICON_TURNED_OFF:
        ui_state.driver_monitoring_enabled = False
        _show_toast("Driver monitoring OFF")
      elif outcome == ICON_BLOCKED_CRITICAL_ALERT:
        _show_toast("Alert first — monitoring stays on")
      elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT and gate_driving_alert():
        _show_toast("Alert first — monitoring stays on")
      elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT and may_accept():
        def dm_answered(result):
          if result == DialogResult.CONFIRM:
            acknowledge_and_turn_off(params, source="icon")
            ui_state.driver_monitoring_enabled = False
            _show_toast("Driver monitoring OFF")
        gui_app.push_widget(WarningDialog(WARNING_MOVING, WARNING_MOVING_WHY,
                                          "Keep it on", dm_answered, "Turn it off"))
      elif outcome == ICON_NEEDS_ACKNOWLEDGEMENT:
        from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog
        content_html = f"<h1>{FIRST_TIME_TITLE}</h1><br>" + "".join(
          f"<p>{paragraph}</p><br>" for paragraph in FIRST_TIME_TEXT.split("\n\n"))
        gui_app.push_widget(ConfirmDialog(content_html, "Keep it on", cancel_text="", rich=True))
    elif name in ("lane_position_minus", "lane_position_plus", "lane_position_value"):
      new = 0 if name.endswith("value") else controls.step_lane_cm(
        values["lane_cm"], 1 if name.endswith("plus") else -1)
      if new != values["lane_cm"]:
        values["lane_cm"] = new
        params.put(PARAM_LANE_OFFSET_CM, new)
    elif name.startswith("following_distance_") and not name.endswith("value"):
      new = controls.step_gap(values["gap_step"], 1 if name.endswith("plus") else -1)
      if new != values["gap_step"]:
        values["gap_step"] = new
        params.put(PARAM_FOLLOW_DISTANCE, new)
    elif name.startswith("acceleration_"):
      controls.apply_accel_preset(view._live_tune.tune,
                                  controls.ACCEL_NAMES[int(name.rsplit("_", 1)[1])])
    elif name.startswith("limit_offset_") and not name.endswith("value"):
      new = controls.step_limit_offset(values["limit_offset"], 1 if name.endswith("plus") else -1)
      if new != values["limit_offset"]:
        values["limit_offset"] = new
        ui_state.speed_limit_offset = new
        params.put("NAPSpeedLimitOffset", new)
    elif name in ("steering_stays_on", "lane_change_on_signal"):
      key = "steering_stays_on" if name == "steering_stays_on" else "lane_change"
      spec = controls.WARNINGS[name]
      if values[key]:  # off is one tap, always
        values[key] = False
        params.put_bool(spec["param"], False, block=True)
      else:  # on only after the warning is accepted (may be while driving)
        def turn_on(spec=spec, key=key):
          values[key] = True
          params.put_bool(spec["param"], True, block=True)
        _open_warning(spec["title"], spec["why"], spec["accept"], spec["decline"], turn_on)
    elif name.startswith("screen_dimming_"):
      if values["dim"] is None:
        _show_toast("Screen dimming: not yet")
      else:
        values["dim"] = int(name.rsplit("_", 1)[1])
        params.put(controls.DIM_PARAM, values["dim"])
    elif name == "save_last_minute":
      _show_toast("Save last minute: not yet")

  # Each control is a Widget: press inside, release inside the same
  # button, and nothing on top means the tap is ours alone.
  _ctx["act"] = act
  if "widget_cls" not in _widgets:
    class QuickControl(Widget):
      def __init__(self, name):
        super().__init__()
        self._name = name

      def _render(self, rect):
        pass  # drawn above, with the rest of the screen

      def _handle_mouse_release(self, mouse_pos):
        _ctx["act"](self._name)

    _widgets["widget_cls"] = QuickControl
  for name, (x, y, w, h) in _touch_rects.items():
    if name == "tune_panel":
      continue
    widget = _widgets.get(name)
    if widget is None:
      widget = _widgets[name] = _widgets["widget_cls"](name)
    widget.render(rl.Rectangle(x, y, w, h))

  view._dev_hud.render(content)
  view._navigation.render(view._navigation.place(content, below_lane_position=False))
  if view._live_tune.is_open and not banner:
    view._live_tune.render(R(Q.tune_panel))

  # Car-ahead chip, bottom centre; suppressed under the banner.
  lead = sm["radarState"].leadOne if sm.seen["radarState"] else None
  lead_d = state.lead_display(age_s=_age(sm, "radarState"), valid=sm.valid["radarState"],
                              present=bool(lead and lead.present),
                              d_rel_m=lead.dRel if lead else 0.0, v_lead_ms=lead.vLead if lead else 0.0,
                              v_ego_ms=car.vEgo, is_metric=metric, banner_showing=banner)
  if lead_d.show_chip:
    box = R(Q.lead_chip)
    card(box, colors.AMBER_BG if lead_d.unknown else panel,
         line=colors.AMBER if lead_d.unknown else colors.CARD_LINE)
    centred(semi, tr(lead_d.text), 44, box, box.y + 26,
            colors.AMBER if lead_d.unknown else colors.WHITE)

  if _toast[0] and time.monotonic() < _toast[1] and alert is None:
    text = tr(_toast[0])
    w = text_width(bold, text, 44) + 72
    box = rl.Rectangle(content.x + (content.width - w) / 2, content.y + 356 * sy, w, 92)
    card(box, (0, 0, 0, 225))
    centred(bold, text, 44, box, box.y + 24, colors.WHITE)

  if alert is not None and not banner:
    view.alert_renderer.render(content)  # full alerts over the panels
  if banner:
    _draw_banner(R(Q.banner), alert, bold, semi, centred, C)
  rl.end_scissor_mode()

  unknown_engagement = steering.unknown and following.unknown
  border = colors.AMBER if unknown_engagement else {
    UIStatus.ENGAGED: (22, 127, 64, 255), UIStatus.OVERRIDE: (137, 146, 141, 255),
  }.get(ui_state.status, (18, 40, 57, 255))
  rl.draw_rectangle_lines_ex(rect, UI_BORDER_SIZE, rl.BLACK)
  border_rect = rl.Rectangle(rect.x + UI_BORDER_SIZE, rect.y + UI_BORDER_SIZE,
                             rect.width - 2 * UI_BORDER_SIZE, rect.height - 2 * UI_BORDER_SIZE)
  rl.draw_rectangle_rounded_lines_ex(border_rect, 0.12, 10, UI_BORDER_SIZE, C(border))
