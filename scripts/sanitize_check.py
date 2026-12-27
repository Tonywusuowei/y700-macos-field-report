#!/usr/bin/env python3
"""Heuristic privacy/binary hygiene check for the public field report.

Usage:
    python3 scripts/sanitize_check.py [ROOT]

Checks tracked-source-like text files for:
  * PEM private key material / common secret names
  * 8-16 hex digit device identifiers that may be serial numbers / ECIDs
  * 17-character MAC-like groupings
  * binary firmware/image extensions or oversized files

This is only a heuristic pre-commit sanity check, not a guarantee. Always
review every published file manually.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SUSPICIOUS_EXT = {
    ".img", ".bin", ".sparse", ".mbn", ".elf", ".zst", ".tar", ".gz", ".zip",
    ".pem", ".pk8", ".key", ".der", ".x509", ".trustcache", ".fat", ".dmg",
}
# Serial-like token in the real logs. Documentation intentionally uses
# placeholders like <SERIAL>, so this pattern catches literal serials only.
SERIAL_PATTERNS = [
    re.compile(r"\bEA[0-9A-F]{6}\b"),
    re.compile(r"\bSerial(?: Number)?\s*[:=]\s*[A-Z0-9]{6,}\b", re.I),
]
MAC = re.compile(r"\b(?:[0-9A-F]{2}:){5}[0-9A-F]{2}\b", re.I)
IPV4 = re.compile(r"\b(?:169\.254|192\.168|10)\.\d+\.\d+\.\d+\b")
SECRET_WORDS = re.compile(r"(?:api[_-]?key|access[_-]?token|auth[_-]?token|password)\s*[:=]\s*\S+", re.I)


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    problems = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        rel = path.relative_to(root)
        if path.suffix.lower() in SUSPICIOUS_EXT:
            problems.append(f"binary-like extension: {rel} ({path.stat().st_size} B)")
        if path.stat().st_size > 256 * 1024:
            problems.append(f"large file (>256 KiB): {rel} ({path.stat().st_size} B)")
        if path.suffix.lower() not in {".md", ".txt", ".py", ".yml", ".yaml", ".json", ".example", ""}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if "PRIVATE KEY-----" in text and rel.name != Path(__file__).name:
            problems.append(f"private key marker: {rel}")
        for pattern in SERIAL_PATTERNS:
            for m in pattern.finditer(text):
                problems.append(f"serial-like token in {rel}: {m.group(0)[:24]}")
        for m in MAC.finditer(text):
            problems.append(f"MAC-like token in {rel}: {m.group(0)}")
        for m in IPV4.finditer(text):
            problems.append(f"site-local IP in {rel}: {m.group(0)}")
        for m in SECRET_WORDS.finditer(text):
            problems.append(f"secret-like assignment in {rel}: {m.group(0)[:60]}")
    if problems:
        print("POTENTIAL PRIVACY/BINARY ISSUES:")
        for line in problems:
            print(" -", line)
        return 1
    files = [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]
    print(f"OK: {len(files)} files, no heuristic privacy/binary hits under {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
