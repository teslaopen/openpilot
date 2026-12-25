"""Experimental chimes: pure detector, honest wording sources only."""
import unittest

from openpilot.selfdrive.selfdrived.chimes import ChimeDetector

DT = 0.01


def run(det, seconds, **kw):
  out = []
  base = dict(lead_enabled=True, light_enabled=True, v_ego=0.0,
              lead_present=True, lead_dist=8.0, lead_speed=0.0, stop_planned=False)
  base.update(kw)
  for _ in range(int(seconds / DT)):
    r = det.update(DT, **base)
    if r:
      out.append(r)
  return out


class TestChimes(unittest.TestCase):
  def test_off_by_default_flags_never_fire(self):
    det = ChimeDetector()
    self.assertEqual(run(det, 5, lead_enabled=False, light_enabled=False, lead_speed=5.0), [])
    self.assertEqual(run(det, 5, lead_enabled=False, light_enabled=False, stop_planned=False), [])

  def test_lead_departed_fires_once(self):
    det = ChimeDetector()
    self.assertEqual(run(det, 3), [])                    # stopped behind lead, arming
    self.assertEqual(run(det, 1, lead_speed=3.0), ["lead"])
    self.assertEqual(run(det, 3, lead_speed=3.0), [])    # once per stop

  def test_lead_pull_away_by_gap(self):
    det = ChimeDetector()
    run(det, 3)
    self.assertEqual(run(det, 1, lead_dist=13.0, lead_speed=0.4), ["lead"])

  def test_lead_vanishing_is_not_departure(self):
    det = ChimeDetector()
    run(det, 3)
    self.assertEqual(run(det, 2, lead_present=False, lead_dist=0.0, lead_speed=0.0), [])

  def test_check_light_when_planned_stop_clears(self):
    det = ChimeDetector()
    run(det, 3, lead_present=False, stop_planned=True)
    self.assertEqual(run(det, 0.3, lead_present=False, stop_planned=False), [])  # must stay cleared
    self.assertEqual(run(det, 1, lead_present=False, stop_planned=False), ["light"])
    self.assertEqual(run(det, 2, lead_present=False, stop_planned=False), [])

  def test_stop_flicker_does_not_fire(self):
    det = ChimeDetector()
    run(det, 3, lead_present=False, stop_planned=True)
    for _ in range(5):
      self.assertEqual(run(det, 0.2, lead_present=False, stop_planned=False), [])
      self.assertEqual(run(det, 0.2, lead_present=False, stop_planned=True), [])

  def test_short_stop_does_not_arm(self):
    det = ChimeDetector()
    run(det, 1)                                          # stopped only 1 s
    self.assertEqual(run(det, 0.5, lead_speed=3.0), [])

  def test_moving_never_fires_and_rearms_next_stop(self):
    det = ChimeDetector()
    run(det, 3)
    self.assertEqual(run(det, 1, lead_speed=3.0), ["lead"])
    run(det, 2, v_ego=5.0, lead_speed=5.0)               # we drive off
    run(det, 3)                                          # next stop behind a lead
    self.assertEqual(run(det, 1, lead_speed=3.0), ["lead"])

  def test_each_chime_respects_its_own_switch(self):
    det = ChimeDetector()
    run(det, 3, light_enabled=False, stop_planned=True)
    self.assertEqual(run(det, 2, light_enabled=False, stop_planned=False, lead_speed=0.0), [])
    det = ChimeDetector()
    run(det, 3, lead_enabled=False)
    self.assertEqual(run(det, 1, lead_enabled=False, lead_speed=3.0), [])


if __name__ == "__main__":
  unittest.main()
