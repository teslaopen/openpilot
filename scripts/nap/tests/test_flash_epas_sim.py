"""Simulated EPAS service tests: fake panda/CAN/UDS/ECU, real host logic.

This validates refusal, backup, write, readback, and recovery logic. It does
not validate ISO-TP, DBC decode, panda USB, or a real ECU; those need the
staged on-car test. Every refusal asserts no download/transfer/erase.
"""
import importlib.util
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
FIRMWARE = ROOT / "scripts/nap/firmware"
STOCK = (FIRMWARE / "epas-firmware-0x7000-0x45fff.bin").read_bytes()
BOOTLOADER = str(FIRMWARE / "epas-bootloader-0x3ff7000-0x3ffacbd.bin")
MESSAGES = ("DI_torque2", "ESP_B", "BrakeMessage", "GTW_status", "EPAS_sysStatus")
ADDR = {n: 0x100 + i for i, n in enumerate(MESSAGES)}
SIZES = {"DI_torque2": 6, "ESP_B": 8, "BrakeMessage": 8, "GTW_status": 8, "EPAS_sysStatus": 8}


class Timeout(Exception):
  pass


class NRC(Exception):
  pass


class Clock:
  def __init__(self):
    self.t = 0.0

  def monotonic(self):
    return self.t

  def sleep(self, d):
    self.t += d


def good_vl():
  return {"DI_torque2": {"DI_gear": 1}, "ESP_B": {"ESP_vehicleSpeed": 0.0},
          "BrakeMessage": {"driverBrakeStatus": 2}, "GTW_status": {"GTW_driveRailReq": 1},
          "EPAS_sysStatus": {"EPAS_steeringFault": 0}}


class Harness:
  def __init__(self, tmp_path, mem=STOCK, vl=None, voltage=13500, frames=None, stale=False,
               faults=None, hook=None, store=None, params_fail=False, silent_fail=False, zero_seed=False, flip_after=False, wake_after=None):
    self.tmp = tmp_path
    self.vl = vl or good_vl()
    self.store = store if store is not None else {}
    self.params_fail, self.silent_fail, self.zero_seed, self.flip_after = params_fail, silent_fail, zero_seed, flip_after
    self.wake_after = wake_after
    self.closed = False
    self.panda = self._panda(voltage, frames, stale)
    self.uds = self._uds(mem, faults or {}, hook)
    self.fe = self._load()

  def _panda(self, voltage, frames, stale):
    h = self

    class Panda:
      def __init__(self):
        self.frames = frames if frames is not None else [(a, b"\0" * SIZES[n], 0) for n, a in ADDR.items()]
        self.n = 0

      def set_safety_mode(self, m):
        if h.silent_fail and m == "sil":
          raise OSError("usb gone")

      def can_clear(self, x):
        pass

      def can_recv(self):
        self.n += 1
        if h.wake_after is not None and self.n <= h.wake_after:
          return []
        if h.wake_after is not None:
          h.vl["BrakeMessage"]["driverBrakeStatus"] = 2
          h.vl["GTW_status"]["GTW_driveRailReq"] = 1
        return [] if stale and self.n > 3 else list(self.frames)

      def health(self):
        return {"voltage": voltage}

      def close(self):
        h.closed = True
    return Panda()

  def _uds(self, mem, faults, hook):
    h = self

    class UDS:
      def __init__(self):
        self.mem, self.log, self.counts, self.timeout, self.dl = bytearray(mem), [], {}, 1, None

      def _f(self, m, *a):
        self.counts[m] = self.counts.get(m, 0) + 1
        self.log.append((m, a))
        if hook:
          hook(h, m, self.counts[m])
        e = faults.get((m, self.counts[m])) or faults.get(m)
        if e:
          raise e

      def diagnostic_session_control(self, t):
        self._f("session", t)

      def security_access(self, t, k=None):
        self._f("seed" if t == 1 else "key", t)
        return (b"\0\0\0\0" if h.zero_seed else b"\x01\x02\x03\x04") if t == 1 else None

      def read_memory_by_address(self, addr, n):
        self._f("read", addr, n)
        o = addr - h.fe.FW_START_ADDR
        return bytes(self.mem[o:o + n])

      def routine_control(self, t, rid, data=None):
        self._f("routine", rid)
        if rid == 0xFF00:
          self.mem[:] = b"\xff" * len(self.mem)
        if rid == 0xDC03 and h.flip_after:
          self.mem[1000] ^= 1

      def request_download(self, addr, n):
        self._f("download", addr, n)
        self.dl = [addr, 0]
        return 258

      def transfer_data(self, cnt, data):
        self._f("transfer", cnt, len(data))
        if self.dl[0] == h.fe.FW_START_ADDR:
          self.mem[self.dl[1]:self.dl[1] + len(data)] = data
        self.dl[1] += len(data)

      def request_transfer_exit(self):
        self._f("exit")

      def tester_present(self):
        self._f("tester")

      def ecu_reset(self, t):
        self._f("reset", t)
        raise Timeout()
    return UDS()

  def _load(self):
    h = self
    saved = {k: sys.modules.get(k) for k in
             ("openpilot", "openpilot.common", "openpilot.common.nap_setup_state", "openpilot.common.params",
              "opendbc", "opendbc.car", "opendbc.car.uds", "opendbc.can", "openpilot.cereal", "panda", "flash_epas_sim")}
    self._saved = saved
    for n in ("openpilot", "openpilot.common", "opendbc", "opendbc.car", "openpilot.cereal"):
      sys.modules.setdefault(n, types.ModuleType(n))

    def load(name, path):
      spec = importlib.util.spec_from_file_location(name, path)
      mod = importlib.util.module_from_spec(spec)
      sys.modules[name] = mod
      spec.loader.exec_module(mod)
      return mod

    load("openpilot.common.nap_setup_state", ROOT / "openpilot/common/nap_setup_state.py")
    uds = types.ModuleType("opendbc.car.uds")
    uds.MessageTimeoutError, uds.NegativeResponseError = Timeout, NRC
    uds.SESSION_TYPE = types.SimpleNamespace(EXTENDED_DIAGNOSTIC=3, PROGRAMMING=2)
    uds.ACCESS_TYPE = types.SimpleNamespace(REQUEST_SEED=1, SEND_KEY=2)
    uds.ROUTINE_CONTROL_TYPE = types.SimpleNamespace(START=1)
    uds.ROUTINE_IDENTIFIER_TYPE = types.SimpleNamespace(ERASE_MEMORY=0xFF00)
    uds.RESET_TYPE = types.SimpleNamespace(HARD=1)
    uds.UdsClient = lambda panda, addr, bus=0, timeout=1: h.uds
    sys.modules["opendbc.car.uds"] = uds
    can = types.ModuleType("opendbc.can")

    class CANParser:
      def __init__(self, dbc, msgs, bus):
        self.dbc = types.SimpleNamespace(name_to_msg={n: types.SimpleNamespace(address=a, size=SIZES[n], name=n) for n, a in ADDR.items()})
        self.vl = h.vl

      def update(self, strings):
        return {a for _, frames in strings for a, _, _ in frames}
    can.CANParser = CANParser
    sys.modules["opendbc.can"] = can
    sys.modules["openpilot.cereal"].car = types.SimpleNamespace(
      CarParams=types.SimpleNamespace(SafetyModel=types.SimpleNamespace(elm327="elm", silent="sil")))
    pm = types.ModuleType("panda")
    pm.Panda = lambda: h.panda
    sys.modules["panda"] = pm
    prm = types.ModuleType("openpilot.common.params")

    class Params:
      def get_bool(self, k):
        return bool(h.store.get(k, False))

      def put_bool(self, k, v):
        h.store[k] = v

      def put(self, k, v):
        if h.params_fail:
          raise OSError("params down")
        h.store[k] = v

      def get(self, k):
        return h.store.get(k)
    prm.Params = Params
    sys.modules["openpilot.common.params"] = prm
    fe = load("flash_epas_sim", ROOT / "scripts/nap/flash_epas.py")
    fe.time = Clock()
    return fe

  def close(self):
    for k, v in self._saved.items():
      if v is None:
        sys.modules.pop(k, None)
      else:
        sys.modules[k] = v

  def run(self, args=("--accept-risk",), bootloader=BOOTLOADER):
    os.environ["NAP_EPAS_BACKUP_DIR"] = str(self.tmp / "bk")
    try:
      return self.fe.main(list(args) + ["--bootloader", bootloader])
    finally:
      os.environ.pop("NAP_EPAS_BACKUP_DIR", None)

  @property
  def writes(self):
    return [x for x in self.uds.log if x[0] in ("download", "transfer", "exit") or (x[0] == "routine" and x[1][0] in (0xFF00, 0x0301))]

  @property
  def state(self):
    return self.store.get("NAPSetupEpasState")


@pytest.fixture
def make(tmp_path):
  harnesses = []

  def _make(**kw):
    h = Harness(tmp_path, **kw)
    harnesses.append(h)
    return h
  yield _make
  for h in harnesses:
    h.close()


def patched(h):
  return h.fe.update_checksums(h.fe.patch_firmware(STOCK, h.fe.FW_START_ADDR), h.fe.FW_START_ADDR)


def mutate(mem, off, data):
  m = bytearray(mem)
  m[off:off + len(data)] = data
  return bytes(m)


def test_stock_extract_flash_and_readback(make):
  h = make()
  assert h.run(("--extract-only",)) == 0 and h.state == "backup_verified" and not h.writes
  h = make()
  assert h.run() == 0 and h.state == "flashed" and bytes(h.uds.mem) == patched(h)


def test_noop_and_restore(make):
  h = make()
  p = patched(h)
  h = make(mem=p)
  assert h.run() == 0 and not h.writes and h.state == "flashed"
  h = make(mem=p)
  assert h.run(("--accept-risk", "--restore")) == 0 and bytes(h.uds.mem) == STOCK
  h = make()
  assert h.run(("--accept-risk", "--restore")) == 0 and not h.writes


def test_crc_corruption_and_unsupported_refused(make):
  crc_bad = mutate(STOCK, 0x79c0 - 0x7000 + 8, b"\xde\xad\xbe\xef")
  for mem in (crc_bad, mutate(STOCK, 5000, b"\xaa"), mutate(STOCK, 0x31750 - 0x7000, b"XXXX")):
    h = make(mem=mem)
    assert h.run() == 1 and not h.writes


def test_recovery_restore_from_verified_backup(make, tmp_path):
  backup = tmp_path / "stock.bin"
  backup.write_bytes(STOCK)
  h = make(mem=b"\xff" * len(STOCK), store={"NAPSetupEpasBackup": str(backup), "NAPSetupEpasState": "recovery_required"})
  assert h.run(("--accept-risk", "--restore")) == 0 and bytes(h.uds.mem) == STOCK and h.state == "backup_verified"


@pytest.mark.parametrize("change", [
  lambda v: v["DI_torque2"].update(DI_gear=4), lambda v: v["DI_torque2"].update(DI_gear=2),
  lambda v: v["DI_torque2"].update(DI_gear=3), lambda v: v["ESP_B"].update(ESP_vehicleSpeed=3.0),
  lambda v: v["ESP_B"].update(ESP_vehicleSpeed=float("nan")),
  lambda v: v["BrakeMessage"].update(driverBrakeStatus=1), lambda v: v["GTW_status"].update(GTW_driveRailReq=0),
])
def test_preflight_refusals_send_no_write(make, change):
  v = good_vl()
  change(v)
  h = make(vl=v)
  assert h.run() == 1 and not h.writes


@pytest.mark.parametrize("kw", [
  {"voltage": 11000}, {"voltage": 17000}, {"voltage": None}, {"stale": True},
  {"frames": [(a, b"\0" * SIZES[n], 0) for n, a in ADDR.items() if n != "EPAS_sysStatus"]},
])
def test_missing_stale_and_voltage_refused(make, kw):
  h = make(**kw)
  assert h.run() == 1 and not h.writes


def test_final_preflight_and_faults(make):
  def release(h, m, n):
    if m == "read" and n == 2016:
      h.vl["BrakeMessage"]["driverBrakeStatus"] = 1
  h = make(hook=release)
  assert h.run() == 1 and not h.writes and h.state == "backup_verified"
  for faults in ({("session", 1): NRC("x")}, {("read", 1000): Timeout()}):
    h = make(faults=faults)
    assert h.run() == 1 and not h.writes
  for faults in ({("transfer", 200): Timeout()}, {("routine", 3): NRC("dc03")}, {("read", 2017): Timeout()}):
    h = make(faults=faults)
    assert h.run() == 1 and h.state == "recovery_required"


def test_readback_mismatch_saved_and_sentinel(make, tmp_path):
  h = make(flip_after=True)
  assert h.run() == 1 and h.state == "recovery_required"
  assert any("readback-mismatch" in p.name for p in (tmp_path / "bk").iterdir())


def test_fail_closed_edges(make, tmp_path):
  bad = tmp_path / "bl.bin"
  bad.write_bytes(b"x" * 15550)
  h = make()
  assert h.run(bootloader=str(bad)) == 1 and not h.writes and h.state != "recovery_required"
  h = make(params_fail=True)
  assert h.run() == 1 and not h.writes
  h = make()
  assert h.run(args=()) == 1 and h.uds.log == []
  h = make(silent_fail=True)
  assert h.run(("--extract-only",)) == 0 and h.closed
  h = make(zero_seed=True)
  assert h.run(("--extract-only",)) == 0 and not any(x[0] == "key" for x in h.uds.log)


def test_preflight_waits_for_car_to_wake(make):
  # Fresh vehicle: bus silent and drive rail down at first, ready seconds
  # later. Preflight must wait for readiness, not refuse on first snapshot.
  v = good_vl()
  v["BrakeMessage"]["driverBrakeStatus"] = 1
  v["GTW_status"]["GTW_driveRailReq"] = 0
  h = make(vl=v, wake_after=300)
  assert h.run(("--extract-only",)) == 0 and h.state == "backup_verified" and not h.writes
