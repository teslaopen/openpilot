"""The driver's own limits: which roads they are for, and that they last. The roads are made up."""
import json
import os

import numpy as np
import pytest

from openpilot.common.params import Params
from openpilot.common.prefix import OpenpilotPrefix
from openpilot.selfdrive.speedlimit import PARAM_CORRECT
from openpilot.selfdrive.speedlimit.corrections import FILE, Corrections
from openpilot.selfdrive.speedlimit.matcher import SpeedLimit
from openpilot.selfdrive.speedlimit.osm_pbf import MPH_TO_MS
from openpilot.selfdrive.speedlimit.speedlimitd import DriversLimits
from openpilot.selfdrive.speedlimit.tests.test_speed_limit_map import Drive as MapDrive, make_map, road

MAIN = [road([(0, 0), (0, 1000), (0, 2000)], mph=45, name="Main"), road([(0, 2000), (0, 3000)], mph=30, name="Main"),
        road([(-800, 1000), (0, 1000), (800, 1000)], mph=25, name="Cross")]


class Drive(MapDrive):
  def __init__(self, maps, folder):
    super().__init__(maps)
    self.corrections = Corrections(str(folder))
    self.limit = SpeedLimit(maps, corrected=self.corrections.limit)

  def correct(self, mph):
    here = self.here = self.limit.here or self.here
    if mph is None:
      self.corrections.remove(here.piece)
    else:
      self.corrections.add(here.piece, self.limit.maps_at(here), mph * MPH_TO_MS)
    self.limit.corrections_changed()
    return round(self.corrections.limit(here.piece) / MPH_TO_MS)


def test_counts_at_once_and_on_the_next_drive(tmp_path):
  maps = [make_map(tmp_path, MAIN)]
  d = Drive(maps, tmp_path)
  assert d.along((0, 100), (0, 600))[-1] == 45
  assert d.correct(35) == 35
  assert set(d.along((0, 600), (0, 1900))) == {35}
  assert d.along((0, 1900), (0, 2900))[-1] == 30  # to where the map's limit changes, no further
  again = Drive(maps, tmp_path)
  assert set(again.along((0, 50), (0, 1900))[8:]) == {35}
  assert set(again.along((0, 1900), (0, 100))[8:]) == {35}  # not a oneway road: the other direction too
  assert again.along((-700, 1000), (-100, 1000))[-1] == 25  # the street that crosses has its own


def test_a_higher_one_starts_near_where_it_was_tapped(tmp_path):
  d = Drive([make_map(tmp_path, [road([(0, k * 100) for k in range(41)], mph=45, name="Main")])], tmp_path)
  d.along((0, 100), (0, 2000))
  assert d.correct(55) == 55 and d.along((0, 2000), (0, 3900))[-1] == 55
  assert d.along((0, 100), (0, 1400))[-1] == 45 and d.along((0, 1400), (0, 2100))[-1] == 55
  assert d.correct(35) == 35 and d.along((0, 1700), (0, 2500))[-1] == 35  # the newest one counts


def test_a_road_without_a_limit_gets_one(tmp_path):
  d = Drive([make_map(tmp_path, [road([(0, 0), (0, 2000)], name="Main")])], tmp_path)
  assert d.along((0, 0), (0, 500))[-1] is None
  assert d.correct(40) == 40 and set(d.along((0, 500), (0, 1900))) == {40}


def test_one_direction_of_a_divided_road(tmp_path):
  roads = [road([(0, 0), (0, 3000)], mph=55, name="Highway", oneway="yes"), road([(-20, 3000), (-20, 0)], mph=55, name="Highway", oneway="yes")]
  d = Drive([make_map(tmp_path, roads)], tmp_path)
  d.along((0, 0), (0, 1000))
  assert d.correct(45) == 45
  assert d.along((-20, 2900), (-20, 100))[-1] == 55


def test_not_for_a_street_beside_it(tmp_path):
  roads = [road([(0, 0), (0, 3000)], mph=55, name="Highway"), road([(15, 0), (15, 3000)], mph=35, name="Frontage")]
  d = Drive([make_map(tmp_path, roads)], tmp_path)
  d.along((0, 0), (0, 1000))
  assert d.correct(45) == 45
  assert Drive(d.limit.maps_at(None) and [make_map(tmp_path, roads)], tmp_path).along((15, 100), (15, 2900))[-1] == 35


def test_back_to_the_maps_number_removes_all_of_them(tmp_path):
  d = Drive([make_map(tmp_path, MAIN)], tmp_path)
  d.along((0, 100), (0, 600))
  for mph in (35, 25, 55):
    assert d.correct(mph) == mph
  assert d.correct(None) == 45
  assert Drive([make_map(tmp_path, MAIN)], tmp_path).along((0, 100), (0, 900))[-1] == 45


def test_outlasts_a_new_map(tmp_path):
  d = Drive([make_map(tmp_path, MAIN)], tmp_path)
  d.along((0, 100), (0, 600))
  d.correct(35)
  # next month's: other numbers for the ways, drawn a few meters off and in more pieces, and other roads before it
  redrawn = [*[road([(k * 300 - 9000, 5000), (k * 300 - 9000, 6000)], mph=25, name=f"New {k}") for k in range(20)],
             road([(3, 0), (5, 300), (4, 700), (5, 1000)], mph=45, name="Main"), road([(5, 1000), (3, 1500), (0, 2000)], mph=45, name="Main"), *MAIN[1:]]
  new = make_map(tmp_path, redrawn, name="new")
  assert set(Drive([new], tmp_path).along((3, 50), (3, 1900))[8:]) == {35}


def test_never_outside_what_the_screen_offers(tmp_path):
  d = Drive([make_map(tmp_path, MAIN)], tmp_path)
  d.along((0, 100), (0, 600))
  assert d.correct(150) == 85 and d.correct(1) == 15


@pytest.mark.parametrize("content", ["", "{", "[]", '{"version": 1}',
                                     '{"version": 1, "corrections": [{"limit": "x", "pieces": [1]}]}', '{"version": 1, "corrections": 5}'])
def test_a_damaged_file_costs_no_drive_and_is_kept_aside(tmp_path, content):
  (tmp_path / FILE).write_text(content)
  d = Drive([make_map(tmp_path, MAIN)], tmp_path)
  assert d.along((0, 100), (0, 600))[-1] == 45
  assert (tmp_path / (FILE + ".bad")).read_text() == content
  assert d.correct(35) == 35 and len(Corrections(str(tmp_path)).all) == 1


@pytest.mark.parametrize("content", ['{"version": 1, "corrections": [{"limit": 15, "road": 1, "oneway": false, "made": 0, "pieces": [[1, 2]]}]}',
                                     '{"version": 1, "corrections": [{"limit": 15, "pieces": [[1, 2, 3, 4]]}]}', '{"version": 2, "corrections": []}'])
def test_pieces_that_make_no_sense(tmp_path, content):
  (tmp_path / FILE).write_text(content)
  assert Drive([make_map(tmp_path, MAIN)], tmp_path).along((0, 100), (0, 600))[-1] == 45


def test_a_full_disk_doesn_t_stop_the_drive(tmp_path):
  d = Drive([make_map(tmp_path, MAIN)], tmp_path)
  d.along((0, 100), (0, 600))
  d.corrections.path = "/proc/nowhere/" + FILE
  assert d.correct(35) == 35


def test_the_screens_requests(tmp_path):
  maps = [make_map(tmp_path, MAIN)]
  with OpenpilotPrefix():
    params = Params()
    params.put(PARAM_CORRECT, {'do': 'save', 'limit': 10.0}, block=True)
    d = Drive(maps, tmp_path)
    screen = DriversLimits(params, d.corrections, d.limit)
    d.along((0, 1000), (0, 1500))

    def ask(request, now):
      params.put(PARAM_CORRECT, request, block=True)
      screen.update(now)
      return d.mph

    screen.update(0)
    assert not d.corrections.all  # a request from before this start is about another road
    # opened on the 45, saved past the sign for 30: it is for the 45
    assert d.mph == 45 and ask({'do': 'mark'}, 10) == 45
    d.along((0, 1500), (0, 2600))
    assert ask({'do': 'save', 'limit': 35 * MPH_TO_MS}, 40) == 30
    d.along((0, 1000), (0, 1500))
    assert d.mph == 35
    assert ask({'do': 'map'}, 50) == 45
    for nonsense in ({}, {'do': 'save'}, {'do': 'save', 'limit': 'x'}, {'do': 'what'}, [], {'do': 'save', 'limit': float('nan')}):
      assert d.limit.here is not None and ask(nonsense, 60) == 45, nonsense
      assert not d.corrections.all, nonsense
    assert not d.corrections.all and params.get(PARAM_CORRECT) is None


def test_file_says_nothing_but_the_road(tmp_path):
  d = Drive([make_map(tmp_path, MAIN)], tmp_path)
  d.along((0, 100), (0, 600))
  d.correct(35)
  saved = json.load(open(tmp_path / FILE))["corrections"]
  assert len(saved) == 1 and set(saved[0]) == {"limit", "road", "oneway", "made", "pieces"} and np.shape(saved[0]["pieces"])[1] == 4
  assert not os.path.exists(tmp_path / (FILE + ".new"))
