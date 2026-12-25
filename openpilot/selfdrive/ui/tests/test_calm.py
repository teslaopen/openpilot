from types import SimpleNamespace
from unittest import mock

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.common.params import Params
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.ui.lib import calm as module
from openpilot.selfdrive.ui.lib import calm_screen
from openpilot.selfdrive.ui.lib.calm import BRIGHT, CALM, FADED, TOUCH_S, Calm, Palette, Tone, calm_path, clamp_screen_colors
from openpilot.selfdrive.ui.lib.calm_screen import CalmScreen, needs_the_driver
from openpilot.selfdrive.ui.onroad.alert_renderer import Alert
from openpilot.selfdrive.ui.onroad.augmented_road_view import BORDER_COLORS
from openpilot.selfdrive.ui.ui_state import UIStatus, ui_state

Size, Status = log.SelfdriveState.AlertSize, log.SelfdriveState.AlertStatus
TONES = [v for v in vars(module).values() if isinstance(v, Tone)]
DT = 0.05


def rgba(c):
  return c.r, c.g, c.b, c.a


def run(c, seconds, light=80.0, alert=False, wanted=True, touching=False):
  for _ in range(round(seconds / DT)):
    c.update(DT, wanted, alert, light, touching)


def settled(light=80.0):
  c = Calm()
  c.start(True)
  run(c, 20, light)
  return c


class TestCalm(OpenpilotTestCase):
  def test_setting(self):
    assert Params().get("NAPScreenColors", return_default=True) == CALM
    assert [clamp_screen_colors(x) for x in (0, 1, 2, -1, None)] == [CALM, BRIGHT, CALM, CALM, CALM]

  def test_bright_changes_nothing(self):
    c = Calm()
    run(c, 30, 5.0, wanted=False)
    color = rl.Color(12, 200, 90, 133)
    assert not c.on and c.controls == 1.0 and c.mix(30, 14) == 30
    assert all(rgba(c.tone(color, tone)) == rgba(color) for tone in TONES)

  def test_never_brighter_than_before(self):
    for light in (80.0, 5.0):
      c = settled(light)
      for tone in TONES:
        for color in ((255, 255, 255, 255), (128, 216, 166, 200), (255, 0, 0, 90), (0, 0, 0, 166)):
          r, g, b, a = rgba(c.tone(rl.Color(*color), tone))
          assert max(r, g, b) <= max(color[:3]) and a <= color[3]

  def test_a_warning_brings_everything_back_in_one_frame(self):
    for light in (80.0, 5.0):
      c = settled(light)
      assert c.amount == 1.0 and abs(c.controls - FADED[light < 50]) < 1e-6
      c.update(DT, True, True, light, False)
      assert c.amount == 0.0 and c.controls == 1.0 and rgba(c.tone(rl.WHITE, module.TEXT)) == (255, 255, 255, 255)
      c.update(DT, True, False, light, False)
      assert 0.0 < c.amount < 0.1  # and goes away slowly

  def test_night_comes_slowly_and_street_lamps_do_not_flicker(self):
    c = settled(80.0)
    assert c.night == 0.0
    run(c, 2.5, 5.0)
    assert c.night == 0.0  # a bridge
    run(c, 1.0, 5.0)
    assert 0.0 < c.night < 0.2
    run(c, 10.0, 5.0)
    assert c.night == 1.0
    for _ in range(40):  # lamp after lamp
      run(c, 1.0, 60.0)
      run(c, 0.5, 5.0)
      assert c.night == 1.0
    run(c, 60, 25.0)  # in between: stays what it is
    assert c.night == 1.0
    run(c, 60, -1.0)  # nobody knows
    assert c.night == 1.0
    run(c, 20, 60.0)
    assert c.night == 0.0

  def test_a_drive_that_starts_in_the_dark(self):
    c = Calm()
    c.start(True)
    run(c, 1.0, -1.0)
    assert c.night == 0.0 and c.amount == 1.0
    c.update(DT, True, False, 4.0, False)
    assert c.night == 1.0

  def test_controls_fade_and_come_back_on_any_touch(self):
    c = settled()
    c.update(DT, True, False, 80.0, True)
    assert c.controls == 1.0
    run(c, TOUCH_S - DT)
    assert c.controls == 1.0
    run(c, 1.5)
    assert abs(c.controls - FADED[0]) < 1e-6
    palette = Palette(A=(rl.Color(100, 100, 100, 200), Tone()))
    with mock.patch.object(module, "calm", c), c.fading(c.controls):
      assert palette.A.a == round(200 * FADED[0])
      with c.fading(1.0):
        assert palette.A.a == 200
      assert palette.A.a == round(200 * FADED[0])
    assert c._fade == 1.0

  def test_borders_still_tell_apart(self):
    for light in (80.0, 5.0):
      c = settled(light)
      colors = [rgba(c.tone(BORDER_COLORS[s], module.BORDER))[:3] for s in (UIStatus.DISENGAGED, UIStatus.ENGAGED, UIStatus.OVERRIDE)]
      for i, a in enumerate(colors):
        for b in colors[i + 1:]:
          assert sum(abs(x - y) for x, y in zip(a, b, strict=True)) > 45, colors

  def test_the_path_gets_stronger_where_the_car_slows(self):
    white, red = rl.Color(240, 240, 240, 102), rl.Color(220, 60, 60, 102)
    with mock.patch.object(module, "calm", settled(5.0)):
      (plain, slowing), (edge, red_edge) = calm_path([white, red], True)
      assert plain.a < 102 * 0.3 and slowing.a > 2 * plain.a and red_edge.a > edge.a > plain.a
      fixed, _ = calm_path([white, red], False)  # a color the driver chose says nothing about slowing
      assert fixed[0].a == fixed[1].a


class TestCalmScreen(OpenpilotTestCase):
  def test_which_alerts(self):
    assert not needs_the_driver(None) and not needs_the_driver(Alert(size=Size.none, status=Status.critical))
    assert not needs_the_driver(Alert(size=Size.small, status=Status.normal, alert_type="steeringStaysOn/warning"))
    for size in (Size.small, Size.mid):
      for status in (Status.userPrompt, Status.critical):
        assert needs_the_driver(Alert(size=size, status=status))
    assert needs_the_driver(Alert(size=Size.full, status=Status.normal))
    assert needs_the_driver(Alert(size=Size.mid, status=Status.normal, alert_type="preapBrakeSoon/warning"))

  def test_only_on_this_car(self):
    for fingerprint, colors, calm in (("TESLA_MODEL_S_PREAP", CALM, True), ("TESLA_MODEL_S_PREAP", BRIGHT, False), ("HONDA_CIVIC", CALM, False)):
      with mock.patch.object(ui_state, "CP", SimpleNamespace(carFingerprint=fingerprint)), mock.patch.object(ui_state, "screen_colors", colors):
        assert calm_screen.screen_colors_calm() == calm
    with mock.patch.object(ui_state, "CP", None):
      assert not calm_screen.screen_colors_calm()

  def test_starts_calm_and_a_warning_wins(self):
    c, now, alert = Calm(), [100.0], [None]
    with mock.patch.object(calm_screen, "calm", c), mock.patch.object(calm_screen, "screen_colors_calm", lambda: True), \
         mock.patch.object(calm_screen, "get_alert", lambda sm: alert[0]), mock.patch.object(calm_screen.time, "monotonic", lambda: now[0]), \
         mock.patch.object(ui_state, "light_sensor", 80.0):
      screen = CalmScreen()
      screen.update()
      assert c.amount == 1.0
      now[0] += DT
      alert[0] = Alert(size=Size.full, status=Status.critical)
      screen.update()
      assert c.amount == 0.0
      now[0] += 30.0  # the driving screen was away: the warning still wins
      screen.update()
      assert c.amount == 0.0
