"""The 3X's directions box keeps clear of what else is on the driving screen."""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import raylib_nb as rl

from openpilot.cereal import log
from openpilot.selfdrive.ui.onroad import navigation
from openpilot.selfdrive.ui.onroad.alert_renderer import AlertRenderer
from openpilot.selfdrive.ui.onroad.hud_renderer import FONT_SIZES
from openpilot.selfdrive.ui.onroad.lane_position import LanePositionControl
from openpilot.system.manager.process_config import managed_processes

AlertSize = log.SelfdriveState.AlertSize
SIDEBARS = (0, 300)


class TestNavigationPanel(unittest.TestCase):
  def content(self, sidebar):
    return rl.Rectangle(sidebar + 30, 30, 2160 - sidebar - 60, 1020)

  def test_clear_of_everything(self):
    for sidebar in SIDEBARS:
      for routing in (True, False):
        with self.subTest(sidebar=sidebar, routing=routing), patch.object(navigation, 'routing', return_value=routing), \
             patch.object(navigation, 'latest_gps_source', return_value=None):
          content = self.content(sidebar)
          box = navigation.NavigationPanel.place(None, content, below_lane_position=True)
          others = {
            'lane position, with its touch area': LanePositionControl.place(None, content),
            'small alert': AlertRenderer._get_alert_rect(None, content, AlertSize.small),
            'mid alert': AlertRenderer._get_alert_rect(None, content, AlertSize.mid),
            'max speed': rl.Rectangle(content.x + 46, content.y + 45, 200, 204),
            'speed': rl.Rectangle(content.x + content.width / 2 - FONT_SIZES.current_speed, content.y, 2 * FONT_SIZES.current_speed, 300),
          }
          lane = others['lane position, with its touch area']
          lane.height += 30
          for name, rect in others.items():
            self.assertFalse(rl.check_collision_recs(box, rect), name)
          self.assertLessEqual(box.x + box.width, content.x + content.width)

  def test_moves_up_without_lane_position(self):
    with patch.object(navigation, 'routing', return_value=True):
      content = self.content(0)
      self.assertEqual(navigation.NavigationPanel.place(None, content, below_lane_position=False).y, LanePositionControl.place(None, content).y)

  def test_shown_with_a_destination(self):
    for enabled, destination, size, shown in [(True, True, AlertSize.none, True), (True, True, AlertSize.mid, True), (True, True, AlertSize.full, False),
                                              (False, True, AlertSize.none, False), (True, False, AlertSize.none, False)]:
      state = MagicMock(navigation_enabled=enabled, nav_destination_set=destination, sm={'selfdriveState': SimpleNamespace(alertSize=size)})
      with patch.object(navigation, 'ui_state', state):
        self.assertEqual(navigation.NavigationPanel._should_show(), shown)


class TestProcesses(unittest.TestCase):
  def test_no_map_on_the_3x(self):
    params = MagicMock()
    params.get_bool.return_value = True
    for device, runs_map in (('tizi', False), ('mici', True)):
      with patch('openpilot.system.manager.process_config.HARDWARE') as hardware:
        hardware.get_device_type.return_value = device
        self.assertTrue(managed_processes['navd'].should_run(True, params, None))
        self.assertEqual(managed_processes['mapsd'].should_run(True, params, None), runs_map)


if __name__ == '__main__':
  unittest.main()
