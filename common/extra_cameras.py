"""Read-only check for extra (backup / mirror) USB cameras.

This only looks. It never opens a camera, never talks to the car, and
never touches the built-in cameras openpilot drives with. It answers one
question for the settings screen: if someone plugs a cheap camera (or an
analog camera through a USB capture dongle) into the spare USB-C port,
can this comma see it as a video device?

States, in plain words (the UI shows `title` and `body` as-is):
  ready          a USB video device exists -> "Camera found and ready"
  driver_missing camera plugged in, but no uvcvideo driver on this comma
  not_ready      camera plugged in and driver present, but no video
                 device yet (power, hub, or replug)
  none           nothing that looks like a camera is plugged in

"Ready" is only ever reported when a USB-backed /dev/video* node exists.
Built-in cameras sit on platform buses, not USB, so they never count.
"""
import gzip
import os
from dataclasses import dataclass, field
from pathlib import Path

# USB interface class 0x0e = Video (webcams and UVC capture dongles).
VIDEO_INTERFACE_CLASS = "0e"


@dataclass
class UsbCamera:
  name: str
  vid_pid: str
  video_nodes: list[str] = field(default_factory=list)


@dataclass
class ExtraCameraResult:
  state: str  # ready | driver_missing | not_ready | none
  title: str
  body: str
  detail: str  # small technical line for reporting back


def _read(path: Path) -> str:
  try:
    return path.read_text(errors="ignore").strip()
  except OSError:
    return ""


def _usb_video_devices(sys_root: Path) -> list[UsbCamera]:
  """USB devices with a Video-class interface, from sysfs."""
  cameras = []
  usb_root = sys_root / "bus" / "usb" / "devices"
  if not usb_root.is_dir():
    return cameras
  for dev in sorted(usb_root.iterdir()):
    if ":" in dev.name:  # interface entry, handled via its parent device
      continue
    vid, pid = _read(dev / "idVendor"), _read(dev / "idProduct")
    if not vid or not pid:
      continue
    is_video = _read(dev / "bDeviceClass") == VIDEO_INTERFACE_CLASS
    if not is_video:
      for iface in sorted(usb_root.glob(dev.name + ":*")):
        if _read(iface / "bInterfaceClass") == VIDEO_INTERFACE_CLASS:
          is_video = True
          break
    if not is_video:
      continue
    name = _read(dev / "product") or "USB camera"
    cameras.append(UsbCamera(name=name, vid_pid=f"{vid}:{pid}"))
  return cameras


def _usb_video_nodes(sys_root: Path, dev_root: Path) -> list[str]:
  """ /dev/video* nodes backed by USB (extra cameras), not built-ins."""
  nodes = []
  v4l_root = sys_root / "class" / "video4linux"
  if not v4l_root.is_dir():
    return nodes
  for entry in sorted(v4l_root.iterdir()):
    if not entry.name.startswith("video"):
      continue
    try:
      device_path = os.path.realpath(entry / "device")
    except OSError:
      continue
    # USB devices resolve under .../usbN/...; built-in MIPI cameras
    # resolve under platform/soc buses and must not count as extra.
    if "/usb" not in device_path:
      continue
    node = dev_root / entry.name
    if node.exists():
      nodes.append(str(node))
  return nodes


def _driver_present(sys_root: Path, proc_root: Path) -> bool:
  if (sys_root / "module" / "uvcvideo").exists():
    return True
  if (sys_root / "bus" / "usb" / "drivers" / "uvcvideo").exists():
    return True
  config_gz = proc_root / "config.gz"
  try:
    with gzip.open(config_gz, "rt", errors="ignore") as f:
      for line in f:
        if line.startswith("CONFIG_USB_VIDEO_CLASS="):
          return line.strip().endswith(("=y", "=m"))
  except OSError:
    pass
  return False


def check_extra_cameras(sys_root: Path = Path("/sys"), dev_root: Path = Path("/dev"),
                        proc_root: Path = Path("/proc")) -> ExtraCameraResult:
  cameras = _usb_video_devices(sys_root)
  nodes = _usb_video_nodes(sys_root, dev_root)
  driver = _driver_present(sys_root, proc_root)

  cam_detail = ", ".join(f"{c.name} ({c.vid_pid})" for c in cameras) or "no USB camera"
  detail = f"{cam_detail}; video: {', '.join(nodes) or 'none'}; uvcvideo driver: {'yes' if driver else 'no'}"

  if nodes:
    return ExtraCameraResult(
      "ready", "Camera found and ready",
      "This comma can see your extra camera. Showing it on screen while "
      "you back up or change lanes is the next step; this check only "
      "proves the camera works here.",
      detail)
  if cameras and not driver:
    return ExtraCameraResult(
      "driver_missing", "Camera plugged in, but this comma is missing the driver",
      "Your camera is plugged in, but this comma's system has no driver "
      "for USB cameras, so it cannot use it yet. Send the small line "
      "below to whoever gave you this software; adding the driver is "
      "the next step. Nothing is wrong with your camera.",
      detail)
  if cameras:
    return ExtraCameraResult(
      "not_ready", "Camera plugged in, but not ready yet",
      "This comma sees something that looks like a camera, but it did "
      "not turn into a usable video device. Push the plug in firmly, "
      "try a powered USB hub (three cameras need one), then check again.",
      detail)
  return ExtraCameraResult(
    "none", "No extra camera found",
    "Plug a USB camera into the spare USB-C port on the comma, then "
    "check again. A cheap backup or mirror camera also works through a "
    "USB capture dongle. Do not plug anything into the car cable port.",
    detail)
