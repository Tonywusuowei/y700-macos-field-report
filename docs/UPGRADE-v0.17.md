# 从手工 v0.15 装机升级到 v0.17.0（实测记录）

> 2026-12-28 实测：TB322FC / ZUXOS 1.5.10.063 / 12+256 GB / 锁 BL，原来是通过手工 9008 装出的 v0.15.0（自建 214406 MiB store 盘、custom 4 分区 GPT），
> 用 **v0.17.0-elden-toolkit5.5** 的预构建 + 本机 `.063` 固件在隔离目录重新组装后，**只写了 ESP**、又只写了 `boot_a`，
> 成功启动 `onepluspad-2pro-macos-0.17.0` 并进入桌面。**没有重写 GPT、macos_nvram 或 macOS 系统盘（sda19），数据保留。**

## 0. 升级到哪一版

- 主仓库 `chenyuhao0628/legion-y700-gen4-macos` main：`97c4a50`（2026-12-28 00:36 本地时间）
- Release：`v0.17.0-elden-toolkit5.5`（tag `0cf106a`）
- 上游树：`yzddmr6/onepluspad-2pro-macos` `v0.17.0`（`8ba1bac`） + toolkit5.5 的 `patches/v0.17.0-elden/*.patch` + `boards/elden`
- 目标 profile：`gpu_touch_wifi_usb_v017_dpuflip`（30 modules）

> 相比 v0.15：Metal 4 图形 / 新 TurnipMetal、触控固件头动态解析（多 ZUXOS）、传感器包接入、修复首次安装 store 挂载、外接显示 DSC 支持（上游 v0.17 声明 5K60 / 4K120 / 1440p144）、
> 更多配套工具等。v0.17 的 `verify_release` 也新增 `--custom-gpt` 来接受非标准分区布局。

## 1. 安全准备（只读 / 隔离，不写设备）

1. **不要在本机已有的 214406 MiB `disk.img` 上重建系统盘**；升级只重新组装启动文件。
2. 下载并校验（用官方 SHA256SUMS）：
   - `legion-y700-gen4-macos-toolkit-v0.17.0-elden-toolkit5.5-macos-arm64.tar.gz` — `8d658aa3…`
   - `elden-prebuilt-boot.tar.zst` — `a56b0635…`
   - `elden-prebuilt-kernel.tar.zst` — `6badad50…`
   - `elden-prebuilt-userland.tar.zst` — `ab5d4ec8…`
   - `prebuilt-manifest.json` — `991df03e…`
   - `SHA256SUMS.txt` / `PREBUILT-SHA256SUMS`：`shasum -a 256 -c`
3. 上游 clone `v0.17.0`（`--branch v0.17.0 --depth 1`），在干净树里打补丁（全部成功、零失败），复制 `boards/elden`。
   **不要**用旧的 `05-构建/onepluspad-2pro-macos`（v0.15 树）配 v0.17 预构建。
4. 用 toolkit5.5 默认 `config/elden_config.toml` 派生 `.063` 本地配置：
   - `required_rollback_index = 1738713600`（默认 `.096` 是 0）与 `allowed_rollback_indices = [0, 1738713600]`
   - `stock_boot_sha256` = `f86fcd71…`、`stock_vbmeta_sha256` = `dc44c3bb…`、`firehose_sha256` = `47845c17…`（本机 `.063` 实测）
   - `ram_gb=12`、`storage_gb=256`
   - `partitions.allowed_targets` 的 `macos_esp=6234536+262144`、`macos_nvram=6496680+2048`、`macos=6498728+54892115`（从我们已部署 GPT 得来）
   - 保留 v0.17 默认的 `.063/.096` 固件白名单
5. 本机环境的两个小坑（仅本机工具链环境，不改设备）：
   - v0.17 `elden-assemble-macos.py` 的 `wait_for_apfs_container` 默认 10 秒，我们机器上合成新 project.img 容器偶尔超过 10 秒：本地解压副本改为 60 秒（`local-apfs-wait-60s.patch`）。
   - 本机 Python3.13 没有 `cryptography`（旧 venv 的 3.14 解释器路径已失效）：在 `/tmp` 新建 3.13 venv 并 `pip install cryptography`。
6. 用 v0.17 assembler 复用现有盘、只重建启动产物：

```bash
python3 <toolkit5.5>/scripts/elden-assemble-macos.py \
  --prebuilt <v0.17的预构建目录> --upstream <v0.17.0打补丁树> \
  --fw-dir <本机 .063 固件目录> --config <本地 .063的 v0.17 配置> \
  --profile gpu_touch_wifi_usb_v017_dpuflip \
  --existing-disk <214406 MiB 的 disk.img> \
  --existing-root-inventory <旧root-inventory.json> --trust-external-root-inventory \
  --existing-apple-trustcache <旧apple.trustcache> \
  --existing-desktop-collection <旧desktop_collection.bin> \
  --disk-size-mib 214406 --vendor-dir <本机 vendor_a 解出的传感器目录> \
  --work <work> --out-release <release>
```

   - 成功输出：`BOOT.BIN` 138,611,256 B `7c658f88…`；raw boot 2,801,664 B（GKI v4，`header_version=4`，`header_size=1584`，`ramdisk_size=0`）`9fbef2e3…`；
     `UniXNU.efi` 206,336 B `9a6f166b…`；`erhai-sensors.pack` 469,228 B `db2177ed…`（146 files，含 soc0，无 persist）。
   - 最终门禁 PASS。

## 2. 打包升级用 ESP + 签名新 boot_a（仍只写 /tmp）

```bash
python3 <toolkit5.5>/scripts/prepare_stage2b.py --work-dir <stage2b-v017> \
  --config <本地 .063 v0.17 配置> --profile gpu_touch_wifi_usb_v017_dpuflip \
  --boot-bin <release>/BOOT.BIN --unixnu-efi <work>/out/UniXNU.efi \
  --raw-esp-boot <release>/boot-elden-esp-raw.img \
  --stock-boot <原厂 backup boot_a.img> \
  --avb-key <本地 AOSP testkey_rsa4096.pem> --match-reference-rollback \
  --sensors-pack <release>/erhai-sensors.pack
```

- `--work-dir` 里预先放旧的 `IDENTITY.BIN`（从当前 ESP 取），这样新 ESP 的 `IDENTITY.BIN` 与旧的一致（本机核对逐字节相同）。
- `--disk-img` **不传**：不构建 `disk.sparse`，不动系统盘。
- 新 ESP 内容：`BOOT.BIN`（v0.17）、`EFI/UNIXNU/UniXNU.efi`（v0.17，同时 `EFI/BOOT/BOOTAA64.EFI` 也是它）、`unixnu.toml`、`IDENTITY.BIN`（旧）、`erhai-sensors.pack`（新）。
- 新 `boot_a`：96 MiB、GKI v4、`rollback_index=1738713600`、`flags=0`、`location=0`、公钥 SHA‑1 `2597c218…`，签名与载荷哈希有效；**SHA-256 `3ff52ea8…`**。
- 注意：v0.17 的 `flash_esp.sh` / 文档里已说明 ESP-only 升级还是推荐路径；但新 `boot_a` 也由这次一起生成（因 `esp-shim`/FD 等有 Pitfall #77 修复）。

## 3. 实际写入（两次 9008，都只写单一分区）

先做只写 `macos_esp` 的 XML（**不是** upstream 默认同时写 esp+nvram 的 XML）：

```xml
<?xml version="1.0" ?>
<data>
  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="esp.fat" label="macos_esp"
           num_partition_sectors="262144" physical_partition_number="0" sparse="false" start_sector="6234536"/>
</data>
```

1. **ESP-only**：`qdl -s ufs -R -S <serial> <firehose.melf> flash_esp_only.xml`
   - v0.17 `verify_release.py ... --xml flash_esp_only.xml --custom-gpt` → PASS；`qdl -n` → 0
   - 写 1 GiB（27.0 s），回读 ESP 与 `esp.fat` **逐字节一致**（SHA `42d385d4…`），`BOOT.BIN`/`UniXNU.efi` 与 v0.17 release 一致
   - 重启后：`onepluspad-2pro-macos-0.17.0` 内核、新 sensor pack `154 entries, 469228 bytes ... soc0`、`ERHAI-STATE settled` ✅
2. **只写 boot_a**（LUN4 `4/113318+24576`，96 MiB，4 s）：
   - `qdl -s ufs -R -S <serial> <firehose.melf> write 4/113318+24576 boot-elden-esp-signed.img`
   - 回读与签名镜像逐字节一致（SHA `3ff52ea8…`），AVB verify 全部通过
   - 重启后同样 `Darwin 25.5.0 ... onepluspad-2pro-macos-0.17.0`、`accel: first sample: x=-0.038 y=-0.431 z=9.706 m/s^2`、`ERHAI-STATE settled` ✅

**全程没有写**：LUN0 GPT、`macos_nvram`、`macos` 系统盘（sda19）、LUN0 的 `sda1..sda15`。`macos_esp` 和 `boot_a` 是这次唯一改动的两个分区。

## 4. 回滚

- 旧 ESP 存档：`sensor-repair/esp-readback.fat`（sha `c4fd1527…`，2026-12-27 的 v0.15 ESP，含旧 BOOT.BIN/UniXNU.efi/sensors pack）→ 9008 写回 LUN0 `macos_esp`。
- 旧 `boot_a` 存档：`stage2b-214406/boot-elden-esp-signed.img` → 9008 写回 LUN4 `4/113318+24576`（旧 `boot_a` 为 `66a4be57…`）。
- `IDENTITY.BIN` 未变，回滚不影响身份。

## 5. 已知边界 / 后续

- 这是用 **v0.17 新工具链**在我们的 v0.15 手工磁盘上重组的升级，并非上游“全新安装”；系统盘沿用旧 APFS 四卷（`macos` 214406 MiB 持久 store），数据保留。
- 新 `BOOT.BIN` 有 v0.17 的 `sm8750-dp` 等新驱动，最值得试的：外接 6K/G32P 显示器（上游 v0.17 宣称 DSC 支持）、自动旋转（sensor pack 已含 soc0；仍无 persist 校准）。
- 新 ESP 的 `erhai-sensors.pack` 是 toolkit5.5 从本机 vendor + soc0 生成；比旧版多了 6 个条目（146 vs 140 files）。旧 `erhai-sensors.pack` 可从 ESP 重新生成。
- 升级后 `erhai / yzddmr6` 默认账户未变（系统盘未动）。建议在系统设置里改密/新建自己的管理员。
- 想用自己账户/`--clean-setup` 从零重装：需要重建系统盘（会清空数据），不属于这次 ESP-only 升级范畴。
- 若要进行下一步（重装/多系统/纯净设置），先备份当前 Data；不要在未验证下再刷 GPT。
- 上游 v0.17.0 的 `UniXNU.efi` 自带 Android 冷复位修复（Issue #16），若之后想加 Android 双系统，新版工具链的 `elden_multiboot.py` 已就绪，但上游文档也说明多系统实机验证仍有限。
