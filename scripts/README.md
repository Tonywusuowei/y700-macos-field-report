# scripts

| Script | What | Safety |
| --- | --- | --- |
| `sanitize_check.py` | Heuristic privacy/binary scan before publishing. | Read-only. |
| `compare_firmware_bytes.py` | Compare two locally extracted firmware directories byte-for-byte, and classify ELF differences inside vs outside PT_LOAD. | Read-only; never a signature/compatibility claim. |
| `build_sensor_pack.py` | Build `erhai-sensors.pack` from a TB322FC `vendor_a.ext4.img` backup (ROM config only) and verify `SSCPACK1`. | Reads ext4 image; output is per-device, never commit. |
| `coalesce_sparse.py` | Rewrite Android sparse to merge short-gap RAW chunks (qdl speed). | Writes a new file; DONT_CARE gaps become explicit zero bytes, verify your use case. |

Both are our own helper scripts. They contain no binary data and no device identifiers.

Example:

```bash
python3 scripts/compare_firmware_bytes.py A_DIR B_DIR --json-out REPORT.json
python3 scripts/sanitize_check.py .
```
