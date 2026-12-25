"""Comma 3X driving view, direction A, behind the NAPNewLook switch.

handover() is the one call from augmented_road_view.py. Switch off: it
returns False before drawing or touching anything, and the stock screen
runs exactly as today. Switch on: it draws the whole driving view,
reusing the stock camera, model renderer, driver-state, navigation,
developer HUD, lane-position control and live-tune panel, and replacing
the stock HUD, LIMIT button, TUNE button and regen banner with the new
look. Held files (live_tune, cruise tuning, speedlimit/) are not edited;
the tuning panel is toggled and placed through its existing interface.

Performance: no blur, no per-frame allocation beyond small tuples, text
widths cached by (font, text, size) on top of measure_text_cached, and
display strings rebuilt only from cheap state derivation. The switch is
read at most once a second.
"""
import time

from openpilot.selfdrive.ui.newlook import colors, layout, state

PARAM = "NAPNewLook"
_SWITCH_READ_PERIOD_S = 1.0
_switch_cache = {"value": False, "read_at": 0.0}
_touch_rects: dict[str, tuple[float, float, float, float]] = {}
_width_cache: dict[tuple[int, str, int], float] = {}
_pressed: list[str | None] = [None]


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
  _render(view, rect)
  return True


def _age(sm, service: str) -> float | None:
  return time.monotonic() - sm.recv_time[service] if sm.seen[service] else None


def _render(view, rect) -> None:
  import raylib_nb as rl
  from openpilot.selfdrive.ui import UI_BORDER_SIZE
  from openpilot.selfdrive.ui.lib.car_set_speed import car_set_speed
  from openpilot.selfdrive.ui.lib.speed_limit import is_held, limit_number, offset_text, road_limit, toggle_assist
  from openpilot.selfdrive.ui.onroad.alert_renderer import get_alert, is_banner
  from openpilot.selfdrive.ui.onroad.cameraview import CameraView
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
  # Design space is 2160x1080; scale layout rects into the content rect.
  sx, sy = content.width / layout.SCREEN_W, content.height / layout.SCREEN_H

  def R(r: layout.Rect) -> rl.Rectangle:
    return rl.Rectangle(content.x + r[0] * sx, content.y + r[1] * sy, r[2] * sx, r[3] * sy)

  def C(c: colors.RGBA) -> rl.Color:
    return rl.Color(*c)

  bold, semi, medium = (gui_app.font(w) for w in (FontWeight.BOLD, FontWeight.SEMI_BOLD, FontWeight.MEDIUM))
  night = 0 <= ui_state.light_sensor < 35
  panel = colors.PANEL_NIGHT if night else colors.PANEL_DAY

  def text_width(font, text: str, size: int) -> float:
    key = (id(font), text, size)
    if key not in _width_cache:
      if len(_width_cache) > 256:
        _width_cache.clear()
      _width_cache[key] = measure_text_cached(font, text, size).x
    return _width_cache[key]

  def centred(font, text: str, size: int, box: rl.Rectangle, y: float, color) -> None:
    rl.draw_text_ex(font, text, rl.Vector2(box.x + (box.width - text_width(font, text, size)) / 2, y), size, 0, C(color))

  def card(box: rl.Rectangle, fill, line=colors.CARD_LINE, line_px: float = 3) -> None:
    rl.draw_rectangle_rounded(box, 0.14, 10, C(fill))
    rl.draw_rectangle_rounded_lines_ex(box, 0.14, 10, line_px, C(line))

  rl.begin_scissor_mode(int(content.x), int(content.y), int(content.width), int(content.height))
  CameraView._render(view, content)

  alert = get_alert(sm)
  banner = alert is not None and is_banner(alert.alert_type)
  if banner and view._live_tune.is_open:
    view._live_tune.toggle()  # the banner dismisses the tuning sheet at once

  # Path, lanes and lead chevron only while model + radar are fresh.
  known_path = state.path_known(model_age_s=_age(sm, "modelV2"), model_valid=sm.valid["modelV2"],
                                radar_age_s=_age(sm, "radarState"), radar_valid=sm.valid["radarState"])
  if known_path:
    view.model_renderer.render(content)

  car = sm["carState"]
  car_age, car_valid = _age(sm, "carState"), sm.valid["carState"]
  metric = ui_state.is_metric

  # MAX, left. "your limit" on its own line; car's set speed below when it differs.
  max_box = R(layout.LAYOUT.max_card)
  max_d = state.max_display(age_s=car_age, valid=car_valid, v_cruise_cluster=car.vCruiseCluster, is_metric=metric)
  card(max_box, panel)
  centred(semi, tr("MAX"), 44, max_box, max_box.y + 22, colors.AMBER if max_d.unknown else colors.SUB)
  centred(bold, max_d.text, 130, max_box, max_box.y + 72, colors.WHITE)
  centred(semi, tr(max_d.sub_line), 36, max_box, max_box.y + 212, colors.AMBER if max_d.unknown else colors.SUB)
  car_set = car_set_speed(ui_state.CP, car, metric) if not max_d.unknown else None
  if car_set is not None:
    centred(semi, f"{tr('car set')} {car_set}", 32, max_box, max_box.y + 248, colors.SUB)

  # Speed, centre, above the horizon, no box: dark edge on the digits.
  speed_box = R(layout.LAYOUT.speed)
  speed_d = state.speed_display(age_s=car_age, valid=car_valid, v_ego=car.vEgo,
                                v_ego_cluster=car.vEgoCluster, is_metric=metric)
  digit_color = colors.AMBER if speed_d.unknown else colors.WHITE
  dx = speed_box.x + (speed_box.width - text_width(bold, speed_d.text, 230)) / 2
  for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4)):
    rl.draw_text_ex(bold, speed_d.text, rl.Vector2(dx + ox, speed_box.y + oy), 230, 0, C(colors.DIGIT_EDGE))
  rl.draw_text_ex(bold, speed_d.text, rl.Vector2(dx, speed_box.y), 230, 0, C(digit_color))
  centred(medium, tr(speed_d.unit_line), 54, speed_box, speed_box.y + 238,
          colors.AMBER if speed_d.unknown else colors.WHITE)

  # Engagement pills beside the speed, costing no height. Words, not colour alone.
  cc_age, cc_valid = _age(sm, "carControl"), sm.valid["carControl"]
  steering = state.pill_display("STEERING", age_s=cc_age, valid=cc_valid,
                                active=bool(sm["carControl"].latActive) if sm.seen["carControl"] else None)
  following = state.pill_display("FOLLOWING", age_s=car_age, valid=car_valid,
                                 active=bool(car.cruiseState.enabled) if sm.seen["carState"] else None)
  for pill, box_r in ((steering, layout.LAYOUT.steering_pill), (following, layout.LAYOUT.following_pill)):
    box = R(box_r)
    fill = colors.AMBER_BG if pill.unknown else colors.GREEN_BG if pill.state == "ON" else colors.GREY_BG
    ink = colors.AMBER if pill.unknown else colors.GREEN if pill.state == "ON" else colors.SUB
    card(box, fill, line=ink, line_px=3)
    centred(bold, f"{tr(pill.label)} {tr(pill.state)}", 40, box, box.y + 22, ink)

  if not known_path:
    box = R(layout.LAYOUT.path_unknown)
    card(box, colors.AMBER_BG, line=colors.AMBER)
    centred(semi, tr("path unknown"), 36, box, box.y + 8, colors.AMBER)

  # LIMIT, right: one tap toggles following the limit, same setting as stock.
  limit_box = R(layout.LAYOUT.limit_card)
  limit_ms, why = road_limit(sm)
  held = ui_state.speed_limit_assist and is_held(sm)
  limit_d = state.limit_display(limit_ms=limit_ms, why=why, held=held, assist_on=ui_state.speed_limit_assist,
                                number_text=limit_number(limit_ms, metric) if limit_ms > 0 else "",
                                offset_text=offset_text(ui_state.speed_limit_offset, metric))
  accent = {"known": colors.GREEN, "held": colors.BLUE}.get(limit_d.kind, colors.AMBER)
  if not ui_state.speed_limit_assist:
    accent = colors.SUB
  card(limit_box, panel, line=accent, line_px=5)
  centred(semi, tr(limit_d.title), 40, limit_box, limit_box.y + 18, accent)
  centred(bold, limit_d.body, 96 if limit_d.kind in ("known", "held") else 48, limit_box,
          limit_box.y + (64 if limit_d.kind in ("known", "held") else 92), colors.WHITE)
  centred(semi, tr(limit_d.state_line), 34, limit_box, limit_box.y + limit_box.height - 52, accent)

  # TUNE under LIMIT; the stock panel, placed under MAX, dismissed by the banner.
  tune_box = R(layout.LAYOUT.tune_button)
  card(tune_box, panel, line=colors.WHITE if view._live_tune.is_open else colors.CARD_LINE, line_px=4)
  centred(bold, tr("CLOSE" if view._live_tune.is_open else "TUNE"), 44, tune_box, tune_box.y + 14, colors.WHITE)
  centred(semi, tr("standard" if view._live_tune.tune.is_standard else "changed"), 32, tune_box,
          tune_box.y + 66, colors.SUB if view._live_tune.tune.is_standard else colors.GREEN)

  _touch_rects.clear()
  _touch_rects["limit"] = (limit_box.x - 24, limit_box.y - 24, limit_box.width + 48, limit_box.height + 48)
  _touch_rects["tune"] = (tune_box.x - 24, tune_box.y, tune_box.width + 48, tune_box.height + 24)
  _handle_taps(view, toggle_assist)

  view._dev_hud.render(content)
  view._navigation.render(view._navigation.place(content, below_lane_position=view._lane_position.is_visible))
  if alert is not None and not banner:
    view.alert_renderer.render(content)
  view.driver_state_renderer.render(content)
  view._lane_position.render(R(layout.LAYOUT.lane_position))
  if view._live_tune.is_open and not banner:
    panel_box = R(layout.LAYOUT.tune_panel)
    _touch_rects["tune_panel"] = (panel_box.x, panel_box.y, panel_box.width, panel_box.height)
    view._live_tune.render(panel_box)

  # Car-ahead chip, bottom left; suppressed under the banner.
  lead = sm["radarState"].leadOne if sm.seen["radarState"] else None
  lead_d = state.lead_display(age_s=_age(sm, "radarState"), valid=sm.valid["radarState"],
                              present=bool(lead and lead.present),
                              d_rel_m=lead.dRel if lead else 0.0, v_lead_ms=lead.vLead if lead else 0.0,
                              v_ego_ms=car.vEgo, is_metric=metric, banner_showing=banner)
  if lead_d.show_chip and not view._live_tune.is_open:
    box = R(layout.LAYOUT.lead_chip)
    card(box, colors.AMBER_BG if lead_d.unknown else panel, line=colors.AMBER if lead_d.unknown else colors.CARD_LINE)
    centred(semi, tr(lead_d.text), 40, box, box.y + 24, colors.AMBER if lead_d.unknown else colors.WHITE)

  if banner:
    _draw_banner(R(layout.LAYOUT.banner), alert, bold, semi, centred, C)
  rl.end_scissor_mode()

  # Border: engagement colour, amber when engagement is unknown, never frozen green.
  unknown_engagement = steering.unknown and following.unknown
  border = colors.AMBER if unknown_engagement else {
    UIStatus.ENGAGED: (22, 127, 64, 255), UIStatus.OVERRIDE: (137, 146, 141, 255),
  }.get(ui_state.status, (18, 40, 57, 255))
  rl.draw_rectangle_lines_ex(rect, UI_BORDER_SIZE, rl.BLACK)
  border_rect = rl.Rectangle(rect.x + UI_BORDER_SIZE, rect.y + UI_BORDER_SIZE,
                             rect.width - 2 * UI_BORDER_SIZE, rect.height - 2 * UI_BORDER_SIZE)
  rl.draw_rectangle_rounded_lines_ex(border_rect, 0.12, 10, UI_BORDER_SIZE, C(border))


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


def _handle_taps(view, toggle_assist) -> None:
  """LIMIT and TUNE taps, one tap each, on release inside the control.
  Uses the same mouse events the stock widgets consume."""
  import raylib_nb as rl
  from openpilot.selfdrive.ui.ui_state import ui_state
  from openpilot.system.ui.lib.application import gui_app
  for event in gui_app.mouse_events:
    if event.slot != 0:
      continue
    hit = next((name for name, (x, y, w, h) in _touch_rects.items() if name != "tune_panel" and
                rl.check_collision_point_rec(rl.Vector2(event.pos.x, event.pos.y), rl.Rectangle(x, y, w, h))), None)
    if event.left_pressed:
      _pressed[0] = hit
    elif event.left_released:
      if hit is not None and hit == _pressed[0]:  # slid off is not a tap
        if hit == "limit":
          ui_state.speed_limit_assist = not ui_state.speed_limit_assist
          toggle_assist(ui_state.params, ui_state.speed_limit_assist)
        elif hit == "tune":
          view._live_tune.toggle()
      _pressed[0] = None
