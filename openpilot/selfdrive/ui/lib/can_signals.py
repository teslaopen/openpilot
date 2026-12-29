"""Up to six of the car's own signals in small text on the driving screen (NAPCanSignals, off by default). No drawing.

It only listens: it reads the "can" messages that the panda has received, and sends nothing. A value is shown only while its message
is being heard. Otherwise it says "not heard", or "no value" when the message comes with nothing usable in it. Nothing is estimated.

The comma sits on the chassis bus (bus 0). Motor torque is there. The battery computer talks on the powertrain bus, which the comma's
harness doesn't reach on this car, so its signals are only looked for on bus 1: the free pair of the harness, once somebody wires the
powertrain bus to it (docs-nap/can-signals.md). The same number on bus 0 would be another message, and is never taken for the battery's.

Where the battery layouts come from, none of them compared with this car yet:
  0x102, 0x212, 0x302, 0x332, 0x382, 0x7E2  github.com/dalathegreat/Battery-Emulator, TESLA-LEGACY-BATTERY.cpp (Model S 2012 to 2020)
  0x102, 0x212, 0x302, 0x332, 0x382         github.com/DaniilKi/tesla-bms-studio, NOTES.md and teslamon.py (85 kWh pack on a bench)
"""
import time
from collections.abc import Callable
from dataclasses import dataclass

from opendbc.car.tesla.preap.nap_params import CAN_SIGNALS_DEFAULT, NAPParamKeys as K

CAR_BUS, BATTERY_BUS = 0, 1
MOST = 6
NOT_HEARD, NO_VALUE = "not heard", "no value"
STALE_S = 3.0         # these come several times a second
SLOW_STALE_S = 30.0   # CAC is one page of many
BUS_STALE_S = 3.0
RETRY_S = 5.0


def bits(data: bytes, start: int, size: int, signed: bool = False) -> int:
  """Little-endian, as in a DBC file's "@1"."""
  value = (int.from_bytes(data, "little") >> start) & ((1 << size) - 1)
  return value - (1 << size) if signed and value >> (size - 1) else value


def _within(value: float, low: float, high: float) -> float | None:
  return value if low <= value <= high else None


def _field(start: int, size: int, scale: float, low: float, high: float, signed: bool = False, offset: float = 0.0):
  """All bits set means "not available" in Tesla's unsigned fields."""
  def decode(data: bytes) -> float | None:
    raw = bits(data, start, size, signed)
    if len(data) * 8 < start + size or (not signed and raw == (1 << size) - 1):
      return None
    return _within(raw * scale + offset, low, high)
  return decode


def _pack_current(data: bytes) -> float | None:
  # Bytes 2 to 5 all set: the battery computer has no reading. One source takes 15 bits, two take 16. That is the same number up to
  # 1638 A, and 15 bits stay right if the last bit turns out to be a flag
  if len(data) < 4 or data[2:6] == b"\xff" * len(data[2:6]):
    return None
  return _within(bits(data, 16, 15, signed=True) * 0.1, -1600, 1600)


def _pack_voltage(data: bytes) -> float | None:
  return None if len(data) < 4 or data[2:6] == b"\xff" * len(data[2:6]) else _within(bits(data, 0, 16) * 0.01, 100, 500)


def _cells(data: bytes) -> tuple[float, float] | None:
  if len(data) < 8:
    return None
  high, low = bits(data, 0, 12) * 0.002, bits(data, 32, 12) * 0.002
  return (low, high) if 1.0 <= low <= high <= 4.5 else None


def _cell(pick: Callable[[tuple[float, float]], float]):
  def decode(data: bytes) -> float | None:
    cells = _cells(data)
    return None if cells is None else pick(cells)
  return decode


def _cac(which: int):
  """Page 0: average, lowest and highest, 12 bits each. All three have to make sense together."""
  def decode(data: bytes) -> float | None:
    if len(data) < 6:
      return None
    average, low, high = (bits(data, start, 12) * 0.1 for start in (8, 20, 32))
    return (average, low, high)[which] if 20 <= low <= average <= high <= 400 else None
  return decode


@dataclass(frozen=True)
class Signal:
  key: str                 # as it is saved
  name: str                # where it is chosen
  label: str               # on the driving screen
  unit: str
  digits: int
  bus: int
  address: int
  decode: Callable[[bytes], float | None]
  page: int | None = None  # first byte, where one message has several pages
  stale_s: float = STALE_S


def _battery(key, name, label, unit, digits, address, decode, **more) -> Signal:
  return Signal(key, name, label, unit, digits, BATTERY_BUS, address, decode, **more)


SIGNALS = (
  # tesla_preap.dbc, DI_torque1. Torque was seen following cruise in a drive log of this car (2026-12-22)
  Signal("motor_torque", "Motor torque", "Torque", "Nm", 0, CAR_BUS, 0x108, _field(16, 13, 0.25, -750, 750, signed=True)),
  Signal("motor_speed", "Motor speed", "Motor", "rpm", 0, CAR_BUS, 0x108, _field(32, 16, 1, -17000, 17000, signed=True)),
  Signal("pedal", "Accelerator pedal", "Pedal", "%", 0, CAR_BUS, 0x108, _field(48, 8, 0.4, 0, 100)),
  _battery("battery_current", "Battery current", "Current", "A", 0, 0x102, _pack_current),
  _battery("battery_voltage", "Battery voltage", "Voltage", "V", 1, 0x102, _pack_voltage),
  _battery("cac", "Cell capacity (CAC), average", "CAC", "Ah", 1, 0x7E2, _cac(0), page=0, stale_s=SLOW_STALE_S),
  _battery("cac_min", "Cell capacity (CAC), lowest", "CAC min", "Ah", 1, 0x7E2, _cac(1), page=0, stale_s=SLOW_STALE_S),
  _battery("cac_max", "Cell capacity (CAC), highest", "CAC max", "Ah", 1, 0x7E2, _cac(2), page=0, stale_s=SLOW_STALE_S),
  _battery("cell_min", "Lowest cell voltage", "Cell min", "V", 3, 0x332, _cell(lambda c: c[0])),
  _battery("cell_max", "Highest cell voltage", "Cell max", "V", 3, 0x332, _cell(lambda c: c[1])),
  _battery("cell_spread", "Cell voltage difference", "Spread", "mV", 0, 0x332, _cell(lambda c: (c[1] - c[0]) * 1000)),
  _battery("isolation", "Isolation resistance", "Isolation", "kOhm", 0, 0x212, _field(24, 8, 20, 0, 5080)),
  _battery("charge", "State of charge", "Charge", "%", 1, 0x302, _field(10, 10, 0.1, 0, 100)),
  _battery("full_energy", "Full battery energy", "Full", "kWh", 1, 0x382, _field(0, 10, 0.1, 10, 102)),
  _battery("temp_max", "Battery temperature, warmest", "Batt max", "\u00b0C", 1, 0x332, _field(24, 8, 0.5, -40, 87, offset=-40)),
  _battery("temp_min", "Battery temperature, coldest", "Batt min", "\u00b0C", 1, 0x332, _field(56, 8, 0.5, -40, 87, offset=-40)),
)
BY_KEY = {s.key: s for s in SIGNALS}
BATTERY_ADDRESSES = frozenset(s.address for s in SIGNALS if s.bus == BATTERY_BUS)


def parse_choice(text) -> tuple[str, ...]:
  """The saved list. What it doesn't know is left out, and never more than six."""
  keys = (k.strip() for k in text.split(",")) if isinstance(text, str) else ()
  return tuple(dict.fromkeys(k for k in keys if k in BY_KEY))[:MOST]


FAVORITES = parse_choice(CAN_SIGNALS_DEFAULT)


def read_choice(params) -> tuple[str, ...]:
  return parse_choice(params.get(K.CAN_SIGNAL_LIST, return_default=True))


def write_choice(params, keys) -> None:
  # an empty text would read as the default
  params.put(K.CAN_SIGNAL_LIST, ",".join(parse_choice(",".join(keys))) or "none", block=True)


def toggle_choice(params, key: str) -> bool:
  """Adds it at the end or takes it out. False: there are six already."""
  now = read_choice(params)
  if key not in now and len(now) >= MOST:
    return False
  write_choice(params, [k for k in now if k != key] if key in now else [*now, key])
  return True


class CanSignals:
  """Reads while somebody asks for it with update(), once per frame at most. Never raises: a driving screen depends on it."""

  def __init__(self, clock: Callable[[], float] = time.monotonic, open_socket=None):
    self._clock = clock
    self._open_socket = open_socket or self._subscribe
    self._addresses = {s.address for s in SIGNALS}
    self._socket = None
    self._retry_at = 0.0
    self._asked_at = 0.0
    self._latest: dict[tuple[int, int, int | None], tuple[float, bytes]] = {}
    self._bus_at: dict[int, float] = {}

  @staticmethod
  def _subscribe():
    from openpilot.cereal import messaging
    return messaging.sub_sock("can", timeout=0)

  def update(self) -> None:
    now = self._clock()
    if now == self._asked_at and self._socket is not None:
      return
    if self._socket is not None and now - self._asked_at > BUS_STALE_S:
      self._socket = None  # nobody looked for a while: what waits there is old
    self._asked_at = now
    try:
      if self._socket is None:
        if now < self._retry_at:
          return
        self._latest.clear()
        self._bus_at.clear()
        self._socket = self._open_socket()
      from openpilot.cereal import messaging
      for message in messaging.drain_sock(self._socket):
        self.add(message.can, now)
    except Exception:
      self._socket, self._retry_at = None, now + RETRY_S

  def add(self, frames, now: float) -> None:
    addresses, latest = self._addresses, self._latest
    for frame in frames:
      bus = frame.src
      if bus > BATTERY_BUS:  # the other side of the harness, and from 128 on what the comma sent itself
        continue
      self._bus_at[bus] = now
      address = frame.address
      if address in addresses:
        data = bytes(frame.dat)
        latest[(bus, address, data[0] if address == 0x7E2 and data else None)] = (now, data)

  def hears(self, bus: int) -> bool:
    return self._clock() - self._bus_at.get(bus, -1e9) < BUS_STALE_S

  @property
  def hears_battery(self) -> bool:
    return any(self._clock() - at < BUS_STALE_S for (bus, address, _), (at, _) in self._latest.items()
               if bus == BATTERY_BUS and address in BATTERY_ADDRESSES)

  def value(self, key: str) -> float | None:
    return self._read(BY_KEY[key])[0]

  def _read(self, s: Signal) -> tuple[float | None, str]:
    at, data = self._latest.get((s.bus, s.address, s.page), (-1e9, b""))
    if self._clock() - at > s.stale_s:
      return None, NOT_HEARD
    try:
      value = s.decode(data)
    except Exception:
      value = None
    return value, "" if value is not None else NO_VALUE

  def text(self, key: str) -> tuple[str, bool]:
    """What to show, and whether it is a real reading."""
    s = BY_KEY[key]
    value, problem = self._read(s)
    if value is None:
      return problem, False
    number = f"{value:.{s.digits}f}"
    if not float(number):
      number = number.lstrip("-")  # no "-0"
    return f"{number}{'' if s.unit == '%' else ' '}{s.unit}", True


can_signals = CanSignals()


def bus_note(reader: CanSignals, short: bool = False) -> str:
  """One line for the page where they are chosen."""
  if reader.hears_battery:
    return "battery heard" if short else "Hearing the battery. Its layouts come from public sources: compare them once."
  if reader.hears(BATTERY_BUS):
    return "wrong pair of wires" if short else "The two extra wires carry messages, but not the battery's. That is another pair."
  if short:
    return "car heard, battery not wired" if reader.hears(CAR_BUS) else "car not heard"
  if reader.hears(CAR_BUS):
    return "Hearing the car, but not the battery. Battery signals need two more wires."
  return "Not hearing the car. Switch it on to see values."
