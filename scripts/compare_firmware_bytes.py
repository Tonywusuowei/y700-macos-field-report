#!/usr/bin/env python3
"""Read-only raw-byte comparison of two locally extracted firmware directories.

Usage:
  python3 scripts/compare_firmware_bytes.py A_DIR B_DIR [--json-out REPORT]

For 32-bit ELF firmware, differing bytes are also counted inside and outside
file-backed PT_LOAD ranges. Non-load ELF data may contain hashes/certificates;
this classification is not signature verification or a compatibility claim.
Exit status: 0 all common firmware files byte-identical, 1 differences, 2 error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys


def ranges_of(diff: list[int], merge_gap: int = 0) -> list[tuple[int, int]]:
    """Merge differing byte offsets into inclusive ranges."""
    if not diff:
        return []
    spans = []
    start = previous = diff[0]
    for pos in diff[1:]:
        if pos - previous > merge_gap + 1:
            spans.append((start, previous))
            start = pos
        previous = pos
    spans.append((start, previous))
    return spans


def merge_intervals(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end_exclusive in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end_exclusive))
        else:
            merged.append((start, end_exclusive))
    return merged


def elf32_pt_load_file_ranges(data: bytes) -> list[tuple[int, int]] | None:
    """Return validated, merged file ranges for nonempty PT_LOAD segments."""
    if len(data) < 52 or data[:6] != b"\x7fELF\x01\x01":
        return None
    phoff = struct.unpack_from("<I", data, 28)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 42)
    if phentsize < 32 or phnum == 0 or phoff + phentsize * phnum > len(data):
        return None
    loads = []
    for index in range(phnum):
        p_type, p_offset, _vaddr, _paddr, p_filesz, _memsz, _flags, _align = (
            struct.unpack_from("<IIIIIIII", data, phoff + index * phentsize)
        )
        if p_type != 1 or p_filesz == 0:
            continue
        if p_offset + p_filesz > len(data):
            return None
        loads.append((p_offset, p_offset + p_filesz))
    return merge_intervals(loads) or None


def diff_in_ranges(diff: list[int], intervals: list[tuple[int, int]]) -> list[int]:
    """Select sorted diff offsets inside sorted, nonoverlapping half-open ranges."""
    selected = []
    interval_index = 0
    for pos in diff:
        while interval_index < len(intervals) and intervals[interval_index][1] <= pos:
            interval_index += 1
        if interval_index == len(intervals):
            break
        if intervals[interval_index][0] <= pos:
            selected.append(pos)
    return selected


def common_prefix_suffix(a: bytes, b: bytes) -> tuple[int, int]:
    n = min(len(a), len(b))
    prefix = 0
    while prefix < n and a[prefix] == b[prefix]:
        prefix += 1
    suffix = 0
    while suffix < n - prefix and a[len(a) - 1 - suffix] == b[len(b) - 1 - suffix]:
        suffix += 1
    return prefix, suffix


def compare_file(a_path: Path, b_path: Path, near_gap: int) -> dict:
    a, b = a_path.read_bytes(), b_path.read_bytes()
    n = min(len(a), len(b))
    diff = [i for i in range(n) if a[i] != b[i]]
    diff += list(range(n, max(len(a), len(b))))  # added/removed tail bytes
    changed_bytes = len(diff)
    runs = ranges_of(diff)
    near = ranges_of(diff, near_gap)
    prefix, suffix = common_prefix_suffix(a, b)
    report = {
        "a_bytes": len(a), "b_bytes": len(b),
        "a_sha256": hashlib.sha256(a).hexdigest(),
        "b_sha256": hashlib.sha256(b).hexdigest(),
        "same_sha256": a == b, "same_size": len(a) == len(b),
        "differing_bytes": changed_bytes,
        "differing_percent_of_shorter": round(100.0 * changed_bytes / n, 4) if n else 0.0,
        "common_prefix_bytes": prefix, "common_suffix_bytes": suffix,
        "first_difference_offset": diff[0] if diff else None,
        "last_difference_offset": diff[-1] if diff else None,
        "adjacent_run_count": len(runs),
        "all_adjacent_runs": [
            {"start": s, "end_exclusive": e + 1, "length": e - s + 1} for s, e in runs
        ],
        "display_run_gap": near_gap,
        "display_runs": [
            {"start": s, "end_exclusive": e + 1, "length": e - s + 1,
             "a_hex": a[s:e + 1].hex(), "b_hex": b[s:e + 1].hex()}
            for s, e in near
        ],
    }
    # ELF32 code/data classification only when BOTH files have valid layouts.
    la = elf32_pt_load_file_ranges(a)
    lb = elf32_pt_load_file_ranges(b)
    if la is not None and lb is not None:
        diff_load = diff_in_ranges(diff, la)
        diff_outside = diff_in_ranges(diff, lb)
        report["elf32"] = {
            "a_pt_load_file_ranges": [list(x) for x in la],
            "b_pt_load_file_ranges": [list(x) for x in lb],
            "pt_load_layout_same": la == lb,
            "diff_bytes_in_a_pt_load": len(diff_load),
            "diff_bytes_in_b_pt_load": len(diff_outside),
            "diff_bytes_outside_both_pt_load": len(diff) - len(
                diff_in_ranges(diff, merge_intervals(la + lb))
            ),
        }
    return report


def print_report(rel: str, report: dict) -> None:
    print(f"\n{rel}: {'IDENTICAL' if report['same_sha256'] else 'DIFFERENT'}"
          f"  A={report['a_bytes']} B={report['b_bytes']} bytes")
    if report["same_sha256"]:
        return
    print(f"  changed bytes: {report['differing_bytes']} "
          f"({report['differing_percent_of_shorter']}% of shorter)")
    if report["first_difference_offset"] is not None:
        print(f"  first=0x{report['first_difference_offset']:x}; "
              f"last=0x{report['last_difference_offset']:x}; "
              f"same prefix={report['common_prefix_bytes']} B; "
              f"same suffix={report['common_suffix_bytes']} B")
    print(f"  differing runs after merging gaps <= {report['display_run_gap']} B: "
          f"{len(report['display_runs'])}")
    for item in report["display_runs"][:8]:
        print(f"    [0x{item['start']:x}, 0x{item['end_exclusive']:x}) "
              f"({item['length']} bytes)")
    if len(report["display_runs"]) > 8:
        print(f"    ... {len(report['display_runs']) - 8} more in the full run list")
    if "elf32" in report:
        e = report["elf32"]
        print(f"  ELF32 PT_LOAD layout same={e['pt_load_layout_same']}; "
              f"diff in A PT_LOAD={e['diff_bytes_in_a_pt_load']}, "
              f"in B PT_LOAD={e['diff_bytes_in_b_pt_load']}, "
              f"outside both={e['diff_bytes_outside_both_pt_load']}")
        for name in ("a_pt_load_file_ranges", "b_pt_load_file_ranges"):
            print(f"  {name}: " + ", ".join(
                f"[0x{s:x}, 0x{t:x})" for s, t in e[name]
            ))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a_dir", type=Path)
    ap.add_argument("b_dir", type=Path)
    ap.add_argument("--json-out", type=Path, help="optional machine-readable report path")
    ap.add_argument("--near-gap", type=int, default=4, help="merge displayed ranges across small equal gaps")
    ap.add_argument("--only", help="compare only paths containing this literal substring")
    args = ap.parse_args()
    a_dir, b_dir = args.a_dir.resolve(), args.b_dir.resolve()
    if not a_dir.is_dir() or not b_dir.is_dir() or args.near_gap < 0:
        ap.error("A_DIR and B_DIR must be directories; --near-gap must be >= 0")
    if args.json_out and any(args.json_out.resolve() == p for p in (a_dir, b_dir)):
        ap.error("--json-out must not be an input directory")
    if args.json_out and args.json_out.resolve().is_dir():
        ap.error("--json-out must be a file path")
    files = []
    only_a = []
    for a_path in sorted(a_dir.rglob("*")):
        if not a_path.is_file() or a_path.name == "SHA256SUMS.txt" or "__pycache__" in a_path.parts:
            continue
        rel = a_path.relative_to(a_dir).as_posix()
        if args.only and args.only not in rel:
            continue
        b_path = b_dir / rel
        if b_path.is_file():
            files.append((rel, a_path, b_path))
        else:
            only_a.append(rel)
    if not files:
        print("no common firmware files to compare", file=sys.stderr)
        return 2
    reports = []
    for rel, a_path, b_path in files:
        report = compare_file(a_path, b_path, args.near_gap)
        report["relative_path"] = rel
        report["a_path"] = str(a_path)
        report["b_path"] = str(b_path)
        reports.append(report)
        print_report(rel, report)
    if only_a:
        print("\nOnly in A: " + ", ".join(only_a))
    if args.json_out:
        args.json_out.write_text(json.dumps({
            "a_dir": str(a_dir), "b_dir": str(b_dir), "files": reports,
            "only_in_a": only_a,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nreport: {args.json_out.resolve()}")
    return 0 if all(r["same_sha256"] for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
