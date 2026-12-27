#!/usr/bin/env python3
"""Build the per-device erhai-sensors.pack from a TB322FC vendor_a ext4 backup.

Read-only with respect to the vendor image. Produces a sensor pack from the
device's own /etc/sensors configuration (sns_reg_config + config/*).

This does NOT add per-unit persist calibration, soc0 identity, or ODM configs.
On the tested ZUXOS 1.5.10.063 tablet a ROM-config-only pack was sufficient
to start Sm8750Sensors and produce accelerometer + ambient-light samples.

Usage:
  python3 build_sensor_pack.py --vendor-ext4 vendor_a.ext4.img \
      --upstream /path/to/onepluspad-2pro-macos \
      --output /path/to/erhai-sensors.pack [--work /tmp/sensor-pack]

Requirements: Python 3.11+, 7z (p7zip) or bsdtar, and an upstream checkout
containing drivers/soc/sensors/Sm8750Sensors/tools/make-sensor-pack.py.

The pack is per-device data. Do not publish it or use it on another unit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def extract_sensors(vendor_ext4: Path, staging: Path) -> Path:
    """Extract etc/sensors from the ext4 image without mounting it."""
    dest = staging / "extracted"
    if shutil.which("7z"):
        subprocess.run(["7z", "x", "-y", f"-o{dest}", str(vendor_ext4), "etc/sensors"],
                       check=True, stdout=subprocess.DEVNULL)
    elif shutil.which("bsdtar"):
        subprocess.run(["bsdtar", "-xf", str(vendor_ext4), "-C", str(dest), "etc/sensors"], check=True)
    else:
        sys.exit("need 7z (brew install p7zip) or bsdtar")
    sensors = dest / "etc/sensors"
    if not (sensors / "sns_reg_config").is_file():
        sys.exit(f"missing {sensors}/sns_reg_config in vendor image")
    return sensors


def stage_rom_config(sensors: Path, rom: Path) -> int:
    """Build ROM config directory and its mandatory sha256 manifest."""
    if rom.exists():
        shutil.rmtree(rom)
    (rom / "config").mkdir(parents=True)
    shutil.copyfile(sensors / "sns_reg_config", rom / "sns_reg.conf")
    shutil.copytree(sensors / "config", rom / "config", dirs_exist_ok=True)
    files = []
    for p in sorted(rom.rglob("*")):
        if not p.is_file() or p.name == "source.json":
            continue
        rel = p.relative_to(rom).as_posix()
        source = ("vendor/etc/sensors/sns_reg_config" if rel == "sns_reg.conf"
                  else "vendor/etc/sensors/" + rel)
        files.append(dict(path=rel, source=source, sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    manifest = dict(stock_build="TB322FC vendor_a (device-owned backup)", files=files)
    (rom / "source.json").write_text(json.dumps(manifest, indent=1))
    return len(files)


def validate_pack(path: Path) -> None:
    b = path.read_bytes()
    if len(b) < 32 or b[:8] != b"SSCPACK1":
        sys.exit("not a SSCPACK1 pack")
    entries, names, total, checksum, _ = struct.unpack_from("<IIQII", b, 8)
    if total != len(b):
        sys.exit("pack: total size field != file size")
    print(f"pack: {entries} entries, {names} name bytes, {total} bytes")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vendor-ext4", type=Path, required=True,
                    help="read-only host backup of the tablet's vendor_a ext4 image")
    ap.add_argument("--upstream", type=Path, required=True,
                    help="upstream checkout containing drivers/soc/sensors/Sm8750Sensors/tools/make-sensor-pack.py")
    ap.add_argument("--output", type=Path, required=True, help="output pack path (write outside public source tree)")
    ap.add_argument("--work", type=Path, help="temporary work dir (default: tempfile)")
    args = ap.parse_args()
    upstream = args.upstream.resolve()
    generator = upstream / "drivers/soc/sensors/Sm8750Sensors/tools/make-sensor-pack.py"
    if not generator.is_file():
        sys.exit(f"generator not found: {generator}")
    work = args.work or Path(tempfile.mkdtemp(prefix="sensor-pack-"))
    work.mkdir(parents=True, exist_ok=True)
    sensors = extract_sensors(args.vendor_ext4, work)
    rom = work / "rom-config"
    n = stage_rom_config(sensors, rom)
    print(f"ROM config files: {n} (sns_reg_config + config/*)")
    # The generator only accepts an output under its own repo's out/ or private/.
    scratch = upstream / "drivers/soc/out" / f"erhai-sensors-{Path.cwd().name}-{hashlib.sha1(str(work).encode()).hexdigest()[:8]}.pack"
    scratch.parent.mkdir(exist_ok=True)
    try:
        subprocess.run([sys.executable, str(generator), "--rom-config", str(rom), "--out", str(scratch)], check=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(scratch, args.output)
    finally:
        scratch.unlink(missing_ok=True)
    validate_pack(args.output)
    print("output:", args.output)
    print("REMINDER: per-device data; do not commit or flash to another unit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
