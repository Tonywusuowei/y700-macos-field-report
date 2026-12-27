#!/usr/bin/env python3
"""Coalesce Android sparse RAW chunks to a few large writes (qdl speed workaround).

Reads an Android sparse image and rewrites it with RAW runs separated only by
short DONT_CARE gaps merged into a single RAW run (the gap is zero-filled).
Large DONT_CARE runs are preserved. Semantics of a DONT_CARE gap change from
"leave the medium unchanged" to "write zeros"; only use this where that is
equivalent for your install (for a persistent-store install the pages behind
clear bitmap bits read as zero and are not used). Input is never modified.

Usage:
  python3 coalesce_sparse.py INPUT.sparse OUTPUT.sparse [--max-raw-mib 256] [--gap-mib 1]
  python3 coalesce_sparse.py INPUT.sparse --check     # print statistics only

Tested on the 256GB Stage 2B image: 214,345 chunks -> 87 chunks, 18,013,668,400 B.
The logical content was checked against the source disk with upstream
system_disk.StoreImage(); qdl wrote it at ~40 MiB/s (7m43s).
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

MAGIC = 0xED26FF3A
RAW = 0xCAC1
DONT_CARE = 0xCAC3


def read_chunks(path: Path):
    with path.open("rb") as f:
        h = struct.unpack("<IHHHHIIII", f.read(28))
        magic, major, minor, fh, ch, blk, total, n, _crc = h
        if magic != MAGIC or major != 1 or fh != 28 or ch != 12:
            sys.exit(f"{path}: unsupported sparse header")
        chunks = []
        pos = 0
        for _ in range(n):
            c, _r, sz, ts = struct.unpack("<HHII", f.read(12))
            if sz == 0:
                sys.exit(f"{path}: zero-size chunk at block {pos}")
            if c == RAW:
                if ts != 12 + sz * blk:
                    sys.exit(f"{path}: bad RAW total size at block {pos}")
                chunks.append((RAW, pos, sz, f.tell()))
                f.seek(sz * blk, 1)
            elif c == DONT_CARE:
                if ts != 12:
                    sys.exit(f"{path}: bad DONT_CARE total size at block {pos}")
                chunks.append((DONT_CARE, pos, sz, 0))
            elif c == 0xCAC4:  # CRC32 chunk (no block data)
                f.seek(4, 1)
            elif c == 0xCAC2:  # FILL chunk: treat as non-RAW and refuse merge
                chunks.append((0xCAC2, pos, sz, 0))
                f.seek(4, 1)
            else:
                sys.exit(f"{path}: unsupported chunk type {c:#x} at block {pos}")
            pos += sz
        if pos != total:
            sys.exit(f"{path}: block sum {pos} != header total {total}")
    return blk, total, chunks


def stats(path: Path):
    blk, total, chunks = read_chunks(path)
    raw = [c for c in chunks if c[0] == RAW]
    return {"blocks": total, "block_size": blk, "chunks": len(chunks), "raw_chunks": len(raw),
            "file_bytes": path.stat().st_size}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path, nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--max-raw-mib", type=int, default=256)
    ap.add_argument("--gap-mib", type=int, default=1)
    a = ap.parse_args()
    if a.check:
        print(stats(a.input))
        return 0
    if not a.output or a.output.resolve() == a.input.resolve():
        sys.exit("need a different OUTPUT path")
    if a.max_raw_mib <= 0 or a.gap_mib < 0:
        sys.exit("bad --max-raw-mib / --gap-mib")
    blk, total, chunks = read_chunks(a.input)
    if any(c[0] == 0xCAC2 for c in chunks):
        sys.exit("FILL chunks are not supported")
    max_blocks = a.max_raw_mib * 1024 * 1024 // blk
    gap_blocks = a.gap_mib * 1024 * 1024 // blk
    raw = sorted((start, start + sz, off) for c, start, sz, off in chunks if c == RAW)
    # Merge RAW runs separated by <= gap_blocks, zero-filling gaps.
    merged = []
    if raw:
        cs, ce, first_off = raw[0]
        for ns, ne, noff in raw[1:]:
            if ns - ce <= gap_blocks:
                ce = ne
            else:
                merged.append((cs, ce)); cs, ce = ns, ne
        merged.append((cs, ce))
    # Build output chunk list: RAW splits + DONT_CARE for real holes.
    out = []
    cur = 0
    for s, e in merged:
        if s > cur:
            out.append((DONT_CARE, cur, s - cur))
        at = s
        while at < e:
            n = min(e, at + max_blocks) - at
            out.append((RAW, at, n)); at += n
        cur = e
    if cur < total:
        out.append((DONT_CARE, cur, total - cur))
    if sum(n for _, _, n in out) != total:
        sys.exit("internal block accounting error")
    print(f"input: {len(chunks)} chunks -> output: {len(out)} chunks; "
          f"raw blocks {sum(n for k,_,n in out if k==RAW)}, dont-care blocks {sum(n for k,_,n in out if k==DONT_CARE)}")
    # Stream rewrite: one linear pass over RAW spans, stitching zero gaps.
    with a.input.open("rb") as src, a.output.open("wb") as dst:
        dst.write(struct.pack("<IHHHHIIII", MAGIC, 1, 0, 28, 12, blk, total, len(out), 0))
        ri = 0
        nraw = len(raw)
        for kind, start, n in out:
            if kind == DONT_CARE:
                dst.write(struct.pack("<HHII", DONT_CARE, 0, n, 12))
                continue
            end = start + n
            dst.write(struct.pack("<HHII", RAW, 0, n, 12 + n * blk))
            pos = start
            while pos < end:
                while ri < nraw and raw[ri][1] <= pos:
                    ri += 1
                if ri < nraw and raw[ri][0] <= pos < raw[ri][1]:
                    s0, e0, off = raw[ri]
                    take = min(end, e0) - pos
                    src.seek(off + (pos - s0) * blk)
                    left = take * blk
                    while left:
                        buf = src.read(min(left, 16 * 1024 * 1024))
                        if not buf:
                            sys.exit("short read from input")
                        dst.write(buf); left -= len(buf)
                    pos += take
                else:
                    nxt = raw[ri][0] if ri < nraw and raw[ri][0] < end else end
                    take = nxt - pos
                    if take <= 0:
                        sys.exit("internal span ordering error")
                    dst.write(bytes(take * blk)); pos += take
        dst.truncate()
    print("output:", a.output, a.output.stat().st_size, "bytes")
    print("NOTE: DONT_CARE gaps inside merged runs became zero bytes; verify your use case.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
