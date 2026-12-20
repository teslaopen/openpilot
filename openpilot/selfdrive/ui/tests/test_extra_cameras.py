import gzip
from pathlib import Path

from openpilot.common.extra_cameras import check_extra_cameras


def make_usb_camera(sys_root: Path, name="USB2.0 Camera", vid="1bcf", pid="2281"):
  dev = sys_root / "bus" / "usb" / "devices" / "1-1"
  dev.mkdir(parents=True)
  (dev / "idVendor").write_text(vid)
  (dev / "idProduct").write_text(pid)
  (dev / "product").write_text(name)
  (dev / "bDeviceClass").write_text("ef")
  iface = sys_root / "bus" / "usb" / "devices" / "1-1:1.0"
  iface.mkdir(parents=True)
  (iface / "bInterfaceClass").write_text("0e")
  return dev


def make_video_node(sys_root: Path, dev_root: Path, usb: bool, node="video0"):
  # sysfs device symlink target: USB-backed or platform (built-in) camera
  target = sys_root / ("devices/platform/soc/usb1/1-1/1-1:1.0" if usb else "devices/platform/soc/cam@0")
  target.mkdir(parents=True, exist_ok=True)
  entry = sys_root / "class" / "video4linux" / node
  entry.mkdir(parents=True)
  (entry / "device").symlink_to(target)
  dev_root.mkdir(parents=True, exist_ok=True)
  (dev_root / node).touch()


def roots(tmp_path):
  return tmp_path / "sys", tmp_path / "dev", tmp_path / "proc"


def test_none(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  sys_root.mkdir()
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "none"
  assert "spare USB-C" in r.body


def test_driver_missing(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  make_usb_camera(sys_root)
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "driver_missing"
  assert "missing the driver" in r.title
  assert "1bcf:2281" in r.detail


def test_not_ready_with_driver_module(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  make_usb_camera(sys_root)
  (sys_root / "module" / "uvcvideo").mkdir(parents=True)
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "not_ready"


def test_not_ready_with_kernel_config(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  make_usb_camera(sys_root)
  proc_root.mkdir(parents=True)
  with gzip.open(proc_root / "config.gz", "wt") as f:
    f.write("CONFIG_USB_VIDEO_CLASS=m\n")
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "not_ready"


def test_ready_only_with_usb_video_node(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  make_usb_camera(sys_root)
  make_video_node(sys_root, dev_root, usb=True)
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "ready"
  assert "video0" in r.detail


def test_builtin_camera_never_counts(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  make_video_node(sys_root, dev_root, usb=False)
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "none"


def test_non_camera_usb_ignored(tmp_path):
  sys_root, dev_root, proc_root = roots(tmp_path)
  dev = sys_root / "bus" / "usb" / "devices" / "1-2"
  dev.mkdir(parents=True)
  (dev / "idVendor").write_text("05e3")
  (dev / "idProduct").write_text("0610")
  (dev / "product").write_text("USB Hub")
  (dev / "bDeviceClass").write_text("09")
  r = check_extra_cameras(sys_root, dev_root, proc_root)
  assert r.state == "none"
