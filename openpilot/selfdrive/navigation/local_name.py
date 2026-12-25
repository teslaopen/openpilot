"""A fixed name on the local network, like comma-4.local, and which other devices count as being on it.

A phone or computer that opens a .local name asks everybody on its network who has it (multicast DNS, RFC 6762). This answers
for one name and nothing else. The system's own answering service, if there is one, keeps working beside it.
"""
import fcntl
import ipaddress
import select
import socket
import struct
import threading
import time

from openpilot.common.swaglog import cloudlog

GROUP, PORT = '224.0.0.251', 5353
A, AAAA, ANY = 1, 28, 255
TTL = 120
LOOK_AGAIN_S = 5.0
WIFI = 'wlan0'

SIOCGIFADDR, SIOCGIFNETMASK = 0x8915, 0x891b


def own_networks(interface: str = WIFI) -> list[ipaddress.IPv4Interface | ipaddress.IPv6Interface]:
  """The Wi-Fi's addresses with their networks. Only Wi-Fi: on a SIM card's connection the neighbors are strangers."""
  found: list[ipaddress.IPv4Interface | ipaddress.IPv6Interface] = []
  with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    try:
      request = struct.pack('256s', interface.encode())
      address, mask = (socket.inet_ntoa(fcntl.ioctl(s.fileno(), what, request)[20:24]) for what in (SIOCGIFADDR, SIOCGIFNETMASK))
      found.append(ipaddress.IPv4Interface(f'{address}/{mask}'))
    except OSError:
      pass
  try:
    with open('/proc/net/if_inet6') as f:
      for line in f:
        address, _, prefix, _, _, name = line.split()
        if name == interface:
          found.append(ipaddress.IPv6Interface((int(address, 16), int(prefix, 16))))
  except OSError:
    pass
  return found


def neighbor(peer: str, own: str, networks) -> bool:
  """Whether a connection from peer to own came from the Wi-Fi network the comma is on, and not from beyond it."""
  try:
    peer_ip, own_ip = (ipaddress.ip_address(text.partition('%')[0]) for text in (peer, own))
  except ValueError:
    return False
  peer_ip, own_ip = (ip.ipv4_mapped or ip if isinstance(ip, ipaddress.IPv6Address) else ip for ip in (peer_ip, own_ip))
  return any(network.ip == own_ip and peer_ip in network.network for network in networks)


def encode_name(name: str) -> bytes:
  return b''.join(bytes([len(part)]) + part.encode() for part in name.split('.')) + b'\0'


def read_name(data: bytes, at: int) -> tuple[str, int]:
  parts: list[str] = []
  end = None
  for _ in range(64):  # a name that points to itself never ends
    length = data[at]
    if length == 0:
      return '.'.join(parts), at + 1 if end is None else end
    if length >= 0xc0:
      if end is None:
        end = at + 2
      at = (length & 0x3f) << 8 | data[at + 1]
      continue
    parts.append(data[at + 1:at + 1 + length].decode('ascii', 'replace'))
    at += 1 + length
  raise ValueError('name too long')


def record(name: str, address, legacy: bool = False) -> bytes:
  packed = address.packed
  kind = A if len(packed) == 4 else AAAA
  in_class = 1 if legacy else 0x8001  # the high bit: nobody else has this name
  return encode_name(name) + struct.pack('!HHIH', kind, in_class, 10 if legacy else TTL, len(packed)) + packed


def answer(query: bytes, name: str, addresses, legacy: bool = False) -> bytes | None:
  """What to send back for a query, or None if it's not about this name."""
  number, flags, questions = struct.unpack_from('!HHH', query)
  if flags & 0x8000:
    return None
  at, wanted, asked = 12, False, b''
  for _ in range(min(questions, 32)):
    start = at
    qname, at = read_name(query, at)
    kind, _ = struct.unpack_from('!HH', query, at)
    at += 4
    if qname.lower() == name and kind in (A, AAAA, ANY):
      wanted, asked = True, encode_name(qname) + query[at - 4:at]
    if at <= start:
      return None
  if not wanted:
    return None
  records = [record(name, address, legacy) for address in addresses]
  # A plain DNS client, not on port 5353, wants its number and question back
  return struct.pack('!HHHHHH', number if legacy else 0, 0x8400, int(legacy), len(records), 0, 0) + (asked if legacy else b'') + b''.join(records)


def taken_by(response: bytes, name: str) -> set[bytes]:
  """The addresses a response gives for this name."""
  _, flags, questions, answers, authorities, more = struct.unpack_from('!HHHHHH', response)
  found: set[bytes] = set()
  if not flags & 0x8000:
    return found
  at = 12
  for _ in range(questions):
    at = read_name(response, at)[1] + 4
  for _ in range(answers + authorities + more):
    rname, at = read_name(response, at)
    kind, _, _, length = struct.unpack_from('!HHIH', response, at)
    at += 10
    if rname.lower() == name and kind in (A, AAAA):
      found.add(response[at:at + length])
    at += length
  return found


class LocalName:
  """Answers for `name`.local. If another device on the network has it already, for `name`-2.local and so on."""

  def __init__(self, name: str, interface: str = WIFI, on_change=lambda: None):
    self.base = name
    self.name = f'{name}.local'
    self.interface = interface
    self.on_change = on_change
    self.networks = own_networks(interface)
    self._socket: socket.socket | None = None

  def start(self):
    threading.Thread(target=self._run, daemon=True).start()

  def _addresses(self) -> list:
    # Of IPv6 only the address that never leaves this network: the others change
    return [n.ip for n in self.networks if n.version == 4 or n.ip.is_link_local]

  def _open(self) -> socket.socket | None:
    own = next((n.ip for n in self.networks if n.version == 4), None)
    if own is None:
      return None
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
      s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
      s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
      s.bind(('', PORT))
      s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP) + own.packed)
      s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, own.packed)
      s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    except OSError:
      s.close()
      raise
    return s

  def _pick_name(self, s: socket.socket):
    """RFC 6762, 8.1: ask three times whether somebody has the name."""
    own = {address.packed for address in self._addresses()}
    for number in range(1, 10):
      name = f'{self.base}.local' if number == 1 else f'{self.base}-{number}.local'
      others: set[bytes] = set()
      for _ in range(3):
        s.sendto(struct.pack('!HHHHHH', 0, 0, 1, 0, 0, 0) + encode_name(name) + struct.pack('!HH', ANY, 1), (GROUP, PORT))
        until = time.monotonic() + 0.25
        while (left := until - time.monotonic()) > 0 and select.select([s], [], [], left)[0]:
          try:
            others |= taken_by(s.recvfrom(9000)[0], name) - own
          except (ValueError, IndexError, struct.error):
            pass
      if not others:
        self.name = name
        return

  def _serve(self):
    networks = own_networks(self.interface)
    if networks != self.networks or self._socket is None:
      self.networks = networks
      if self._socket is not None:
        self._socket.close()
      self._socket = self._open()
      if self._socket is not None:
        self._pick_name(self._socket)
        hello = b''.join(record(self.name, address) for address in self._addresses())
        self._socket.sendto(struct.pack('!HHHHHH', 0, 0x8400, 0, len(self._addresses()), 0, 0) + hello, (GROUP, PORT))
      self.on_change()
    if self._socket is None:
      time.sleep(LOOK_AGAIN_S)
      return
    until = time.monotonic() + LOOK_AGAIN_S
    while (left := until - time.monotonic()) > 0 and select.select([self._socket], [], [], left)[0]:
      query, sender = self._socket.recvfrom(9000)
      if not any(network.version == 4 and ipaddress.ip_address(sender[0]) in network.network for network in self.networks):
        continue
      legacy = sender[1] != PORT
      try:
        response = answer(query, self.name, self._addresses(), legacy)
      except (ValueError, IndexError, struct.error):
        continue
      if response is not None:
        self._socket.sendto(response, sender if legacy else (GROUP, PORT))

  def _run(self):
    while True:
      try:
        self._serve()
      except OSError:  # the Wi-Fi went away under it
        cloudlog.exception('local name')
        if self._socket is not None:
          self._socket.close()
          self._socket = None
        time.sleep(LOOK_AGAIN_S)
