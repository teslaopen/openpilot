#!/usr/bin/env python3
"""Rain on the windshield and other cars' lamps, from the road camera (pre-AP Model S).

Runs only while automatic wipers or beams are switched on. It only publishes:
controlsd passes it on and opendbc/car/tesla/preap/body.py talks to the car.
"""
import os
import time

import numpy as np

import openpilot.cereal.messaging as messaging
from openpilot.cereal import log
from openpilot.cereal.visionipc import VisionStreamType
from msgq.visionipc import VisionIpcClient
from openpilot.common.params import Params
from openpilot.common.realtime import set_core_affinity
from openpilot.common.swaglog import cloudlog
from openpilot.common.transformations.camera import DEVICE_CAMERAS, view_frame_from_device_frame
from openpilot.common.transformations.orientation import rot_from_euler
from openpilot.selfdrive.glass.beams import LEAD_PROB, BeamJudge
from openpilot.selfdrive.glass.lights import find_lamps
from openpilot.selfdrive.glass.rain import WiperTimer, reduce

LAMP_EVERY = 4  # pictures: 5 times a second


def horizon_row(rpy, focal, height):
  """Row of the horizon in the picture, for the calibrated mounting angles."""
  ahead = view_frame_from_device_frame @ rot_from_euler(rpy) @ np.array([1.0, 0.0, 0.0])
  return float(height / 2 + focal * ahead[1] / ahead[2])


def planes(buf):
  """Brightness and red chroma, without copying. NV12: V is every second byte of the lower plane."""
  data = np.frombuffer(buf.data, dtype=np.uint8)
  y = data[:buf.stride * buf.height].reshape(buf.height, buf.stride)[:, :buf.width]
  uv = data[buf.uv_offset:buf.uv_offset + buf.stride * (buf.height // 2)].reshape(buf.height // 2, buf.stride)
  return y, uv[:, 1:buf.width:2]


class Glass:
  def __init__(self):
    self.timer = WiperTimer()
    self.judge = BeamJudge()
    self.wipe_count = 0
    self.driver_wipes = None
    self.frame = 0
    self.lamps = []
    self.crowded = False

  def step(self, sm, y, v, t, focal, wipers, beams):
    """One picture. Returns a message for every LAMP_EVERY-th one."""
    start = time.monotonic()
    self.frame += 1
    CS = sm['carState']
    if self.driver_wipes is not None and CS.preapBody.driverWipes != self.driver_wipes:
      self.timer.wiped(t, driver=True)
    self.driver_wipes = CS.preapBody.driverWipes
    if (wipers or beams) and self.timer.update(t, reduce(y, focal)) and wipers and CS.preapBody.inDrive:
      self.wipe_count = (self.wipe_count + 1) % 256
    if self.frame % LAMP_EVERY:
      return None

    exposure = sm['narrowRoadCameraState'].exposureValPercent
    calib = sm['extrinsicsCalibration']
    if beams:
      camera_ok = calib.calStatus == log.ExtrinsicsCalibration.Status.calibrated and len(calib.rpyCalib) == 3 and \
                  sm.alive['narrowRoadCameraState']
      self.lamps, self.crowded = [], False
      if camera_ok:
        self.lamps, self.crowded = find_lamps(y, v, horizon_row(calib.rpyCalib, focal, y.shape[0]), focal)
      leads = sm['modelV2'].leadsV3
      lead = (len(leads) > 0 and leads[0].prob > LEAD_PROB) or sm['radarState'].leadOne.present or not sm.alive['modelV2']
      self.judge.update(t, exposure, self.crowded or len(self.lamps) > 0, lead, CS.vEgo, self.timer.raining, camera_ok)
    else:
      self.judge = BeamJudge()

    msg = messaging.new_message('glassState', valid=True)
    g = msg.glassState
    g.wipeCount, g.raining, g.water = self.wipe_count, self.timer.raining, float(self.timer.water)
    g.beams, g.reason = self.judge.beams, self.judge.reason
    g.lamps = len(self.lamps)
    g.nearestLamp = float(max((-s.y for s in self.lamps), default=0.0))
    g.exposure = float(exposure)
    g.processingTime = time.monotonic() - start
    return msg


def main():
  set_core_affinity([0, 1, 2, 3])  # the slow cores, behind everything that drives
  os.nice(5)
  params = Params()
  pm = messaging.PubMaster(['glassState'])
  sm = messaging.SubMaster(['narrowRoadCameraState', 'extrinsicsCalibration', 'modelV2', 'radarState', 'carState', 'deviceState'])
  client = VisionIpcClient("camerad", VisionStreamType.VISION_STREAM_NARROW_ROAD, True)
  glass = Glass()
  wipers = beams = False
  focal = None

  while True:
    if not client.is_connected():
      if not client.connect(False):
        time.sleep(.2)
      continue
    buf = client.recv()
    if buf is None:
      continue
    sm.update(0)
    if glass.frame % 20 == 0:
      wipers, beams = params.get_bool("NAPAutoWipers"), params.get_bool("NAPAutoBeams")
    if focal is None:
      if not sm.seen['deviceState'] or not sm.seen['narrowRoadCameraState']:
        continue
      camera = DEVICE_CAMERAS[(str(sm['deviceState'].deviceType), str(sm['narrowRoadCameraState'].sensor))].narrow_road
      focal = camera.focal_length * buf.width / camera.width
      cloudlog.info(f"glassd: {buf.width}x{buf.height}, focal length {focal:.0f}")
    y, v = planes(buf)
    msg = glass.step(sm, y, v, client.timestamp_sof / 1e9, focal, wipers, beams)
    if msg is not None:
      pm.send('glassState', msg)


if __name__ == "__main__":
  main()
