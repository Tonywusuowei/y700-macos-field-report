# scripts

| Script | What | Safety |
| --- | --- | --- |
| `sanitize_check.py` | Heuristic privacy/binary scan before publishing. | Read-only. |
| `compare_firmware_bytes.py` | Compare two locally extracted firmware directories byte-for-byte, and classify ELF differences inside vs outside PT_LOAD. | Read-only; never a signature/compatibility claim. |

Both are our own helper scripts. They contain no binary data and no device identifiers.

Example:

```bash
python3 scripts/compare_firmware_bytes.py A_DIR B_DIR --json-out REPORT.json
python3 scripts/sanitize_check.py .
```
