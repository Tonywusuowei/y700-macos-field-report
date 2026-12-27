# 校验命令与脱敏清单

> 下面的命令/值仅用于说明本次核验方法与量级；不要照抄没有确认过的地址或镜像哈希。所有原始命令输出都留在构建日志中，不放进公开仓库。

## 1. 9008 只读回读（示例）

```bash
qdl list
# 读到的是设备序列号；发布文档前请脱敏。

# 只读回读（不写设备）
qdl -s ufs -S <SERIAL> <prog_firehose_ddr.elf> read 4/113318+24576  boot_a.orig.img
qdl -s ufs -S <SERIAL> <prog_firehose_ddr.elf> read 0/0+6            gpt_main0.orig.bin
qdl -s ufs -S <SERIAL> <prog_firehose_ddr.elf> read 0/61390843+5     gpt_backup0.orig.bin

shasum -a 256 boot_a.orig.img gpt_main0.orig.bin gpt_backup0.orig.bin
```

`-R`（skip-reset）用于写后保持 Firehose 会话以做回读校验；非必要不要省略。

## 2. BOOT.BIN / 签名 boot_a 的关键校验

```bash
# 项目自带门禁（示例路径按你的工作目录替换）
python3 toolkit/scripts/verify_release.py \
  --config <你的.063配置.toml> --profile gpu_touch_wifi_usb_s4b6b_dpuflip \
  --boot-bin release/BOOT.BIN --boot-a stage2b/boot-elden-esp-signed.img \
  --esp-fat stage2b/esp.fat --allow-boot-a
```

期望：

- `verify_release.py` 硬门禁 PASS；Caution 类 WARN 可存在（本次：Backlight / ErhaiPower / ErhaiAdsp / ErhaiButtons / Sm8750Dpu 模块）。
- 固件门禁能查到 `.063` 的 GPU ZAP / VPU35 哈希（以及兼容的 `.096`）。
- raw boot 为 GKI v4：`ANDROID!` magic、`header_version=4`、`header_size=1584`、`ramdisk_size=0`。
- boot_a AVB：`pubkey_sha1=2597c218aae470a130f61162feaae70afd97f011`、`rollback_index=1738713600`、`flags=0`、`location=0`、签名与载荷哈希有效。

> 本次最终 `BOOT.BIN` 哈希（仅供参考，随版本/日期变化）：
> `466a4cb3c6effa6eead8106a6cdb9fe711eadd1933aa2fe3e607033d539584eb`。
>
> 第一次通过门禁但**不能**带进桌面的 214422 MiB BOOT.BIN 是 `f1ab38c0…`；不要把它当最终产物。

## 3. 系统盘 / store 的一致性

- 216 GB 布局中，先确认 `BOOT.BIN` 的 DBRDISK1 seed 逻辑大小 == `disk.img` 文件大小。
- `disk-header.sparse` 的头块应包含 `SHNGDATA`（8 字节）、`SHNGEXT1`（8 字节）；`store_header()` 计算：

```python
pages = logical_bytes // 4096
bitmap_blocks = ceil(pages / (8 * 4096))
window = 1 + bitmap_blocks + pages
assert window <= partition_blocks        # 256GB: 54,892,115
```

- 本次最终：逻辑盘 214,406 MiB（224,820,985,856 B；54,887,936 页），bitmap 1,676 块，window 54,889,613 块 ≤ 54,892,115；store header 的 `pages=54887936`、`present=4284220`。
- 用上游 `image/system_disk.py` 的 `StoreImage` 抽页与 `disk.img` 比较；再在设备回读 `macos` 分区第 0 块，确认为 `SHNGDATA` 头并与生成头逐字节一致。
- 在首次成功启动日志中确认：
  - `NativeRamBlock: self-contained store ... the seed is not read`
  - `Data store state 2 ... direct 1, present 4284220`
  - `ERHAI-STATE ... WindowServer=1 loginwindow=1 Dock=1 Finder=1 SystemUIServer=1 console_user=501` 和 `ERHAI-STATE settled`

## 4. GPT 红线

- 不写 LUN0 LBA 6..5,972,391（`sda1..sda15`）。
- GPT-only XML 只含：`PrimaryGPT` LUN0 0+6、`BackupGPT` LUN0 61,390,843+5。
- 独立检查主/备 GPT：header CRC、entries CRC、主/备头 current/alternate/entries LBA 互相一致，前 15 个保护分区条目与原件逐字节一致。
- 部分版本的 `verify_release.py` 对 GPT-only XML 的 `PrimaryGPT`/`BackupGPT` 标签不在 `allowed_targets` 中会报 FAIL；不要改门禁，改用独立检查 + `qdl -n` 空跑并保留日志，或按新版本工具说明处理。

## 5. QDL 空跑

```bash
cd <stage2b目录>
qdl -n -s ufs <prog_firehose_ddr.elf> flash_gpt0_macos.xml
qdl -n -s ufs <prog_firehose_ddr.elf> flash_stage2b_full.xml
```

期望返回 0，且打印的 program 条目标签/坐标与设计一致（本次最终 5 条：`macos_esp`、`macos_nvram`、`macos`×2、`boot_a`）。`qdl -n` 只验证解析与文件可达，不写设备。

## 6. 进入桌面后的只读健康检查

```bash
# DBG1 是内核 console（115200 8N1，USB CDC-ACM）
# 主机上可用 screen / picocom / 自写 select+termios 读取。
# 只看日志、不做 reset/poke：
#   NativeGopDisplay: ... swaps submitted/shown, dropped, ticks stalled
#   Sm8750Gpu: gpu idle -> slumber / gpu wake ...
#   Sm8750Wifi: ... scan/association/tx/rx stats
#   ERHAI-STATE uptime_s=...
```

不要把 DBG1 的 `reset` / `panic` / `poke` 命令当普通诊断用；它们是会改变设备状态的 monitor 命令。

## 7. 脱敏清单（公开仓库前已做）

- 移除：设备序列号、USB 对端 MAC/IP、APFS/UUID/ECID、NVRAM 标识、私钥/token、SSH key、个人用户名与路径。
- **不放**：`BOOT.BIN`、`boot-elden-esp-signed.img`、raw boot、`disk.img`/`disk.sparse`/`disk-header.sparse`、`esp.fat`、`macos_nvram.img`、`project.img`、GPT 二进制、预构建 tar.zst、`.mbn/.elf/.bin` 固件、任何 Apple 解密产物、`key`/`pem`/`pk8`。
- 公开文档只写方法、坐标规则、版本/哈希的“示例”与隐私检查脚本。
- 可用本仓库 `scripts/sanitize_check.py` 在提交前扫描工作树；该脚本只做启发式扫描，不能替代人工复核。
