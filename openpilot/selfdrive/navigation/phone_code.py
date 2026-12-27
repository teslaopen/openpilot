"""Connecting a phone to the comma's phone page: the code on the comma's screen. Used by the screens and by phone_page.py."""
import secrets
import time

PARAM_ON = 'NavPhonePage'
PARAM_CODE = 'NavPhoneCode'        # {code, until}, while the comma's screen shows a code
PARAM_PHONES = 'NavPhones'         # {phones: [{key, link, since}]}, hashes of what the phones hold
PARAM_ADDRESS = 'NavPhoneAddress'  # {number, name}, where the page is now

CODE_S = 600.0


def show_code(params, lasts: float = CODE_S) -> str:
  """A new code for the comma's screen. It counts until hide_code or that many seconds later."""
  code = f'{secrets.randbelow(10**6):06}'
  params.put(PARAM_CODE, {'code': code, 'until': time.monotonic() + lasts}, block=True)
  return code


def hide_code(params):
  params.remove(PARAM_CODE)


def connected_phones(params) -> int:
  return len((params.get(PARAM_PHONES) or {}).get('phones', []))


def switch(params, on: bool):
  """The switch in the settings. Off also forgets every phone, so that is the way to lock one out."""
  params.put_bool(PARAM_ON, on, block=True)
  if not on:
    for key in (PARAM_PHONES, PARAM_CODE, PARAM_ADDRESS):
      params.remove(key)


class ConnectPhone:
  """What the comma shows while a phone is being connected."""

  def __init__(self, params, lasts: float = CODE_S):
    self.params = params
    self._lasts = lasts
    self.code = ''
    self.address: dict | None = None
    self.connected = False
    self._phones = 0
    self._until = 0.0
    self._look = 0.0

  def open(self):
    self.connected = False
    self._phones = connected_phones(self.params)
    self._new_code()
    self._look = 0.0

  def close(self):
    self.code = ''
    hide_code(self.params)

  def _new_code(self):
    self.code = show_code(self.params, self._lasts)
    self._until = time.monotonic() + self._lasts - 5

  def update(self) -> bool:
    """Every frame. Whether something to show has changed."""
    now = time.monotonic()
    if not self.code or now < self._look:
      return False
    self._look = now + 1.0
    before = (self.code, self.address, self.connected)
    if now > self._until:
      self._new_code()
    self.address = self.params.get(PARAM_ADDRESS)
    phones = connected_phones(self.params)
    self.connected = self.connected or phones > self._phones
    return before != (self.code, self.address, self.connected)

  @property
  def link(self) -> str | None:
    """For the phone's camera. By number, which every phone can open; the page then moves to the fixed name by itself."""
    return f"http://{self.address['number']}/?code={self.code}" if self.address else None

  @property
  def digits(self) -> str:
    return f'{self.code[:3]} {self.code[3:]}'
