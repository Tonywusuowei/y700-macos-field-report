# 实机实施方法（TB322FC / 256 GB / ZUXOS 1.5.10.063）

> 环境：macOS 主机（arm64）、Homebrew 的 `qdl` 2.9.1、凭直连 USB-C 使用 9008（Qualcomm EDL）与板载 `Sm8750Dwc3` 的 USB 调试串口。
>
> **安全前提**：本文只记录本次成功路径。刷机前请完成完整备份；门禁失败、哈希不匹配、演示脚本输出与预期不符，一律停止。`sda1..sda15` 是保护区，任何方案都不得写入。

## 0. 先理解分区与地址

设备为 256 GB、4096 字节扇区。相关 LUN0 分区（GPT 坐标，LBA 以 4096 B 扇区计）：

| 分区 | 起点..终点 | 扇区数 | 说明 |
| --- | --- | --- | --- |
| userdata（sda16） | 5,972,392..6,234,535 | 262,144 | 缩为 1 GiB，给 macOS 腾空间 |
| macos_esp（sda17） | 6,234,536..6,496,679 | 262,144 | 1 GiB FAT32 ESP |
| macos_nvram（sda18） | 6,496,680..6,498,727 | 2,048 | 8 MiB，存放 BootGuard 计数等 |
| macos（sda19） | 6,498,728..61,390,842 | 54,892,115 | 系统盘 store 分区 |

LUN4 上原厂 `boot_a` 位于 `4/113318+24576`（96 MiB）。

**永远不要写** LUN0 LBA 0..5（旧 GPT）以外的保护分区 `sda1..sda15`（LBA 6..5,972,391）。Stage 2B 才写新的 GPT 主表（LBA 0..5）和备份 GPT（LBA 61,390,843..61,390,847）。

## 1. 只读备份与核对

1. 设备进入 9008：按住 **音量加** 插 USB-C；`qdl list` 应显示 `05c6:9008` 和本机序列号。
2. 读取并保存当前 slot 的 `boot_a`、`vbmeta_a`、`dtbo_a`、主/备 GPT（`qdl -s ufs read 4/113318+24576 ...` 等）。对原厂备份做 `shasum -a 256` 并保存校验清单。
3. 用 `avbtool.py info_image` 或 `elden-sign-boot.py inspect` 检查：
   - `boot_a` 的公钥 SHA-1 是否 AOSP testkey（`2597c218…`）
   - `rollback_index`、`flags`、`location`
   - `vbmeta_a` 与 `vbmeta_system_a` 是否同一密钥链
   
   本机结论：`.063` OTA 后系统分区是 Android 16，但 `boot_a` 的指纹/密钥特征与已文档化的 `.073` 档一致；BL 锁定/绿色，可用 AOSP testkey 签名 boot_a。**请以自己设备的实测为准，不要照抄。**

4. 通过 `adb shell` 或 `dumpsys` 确认当前 slot、系统版本、`ro.boot.flash.locked` 等；记录机型、Android 版本、build fingerprint。
5. 从本机 `vendor_a` / `modem_a` 提取固件（ZAP、VPU35、触控、Wi-Fi、音频 ACF 等），保存哈希。**不要用别的系统版本的固件冒名顶替。**
6. 备份不要放到公开仓库；这份复盘不放任何镜像或密钥。

## 2. 工具链与配置

需要：

- 主仓库 `chenyuhao0628/legion-y700-gen4-macos` 的 `main`（含 `.063` 的 ZAP/VPU 多版本白名单 `ea62a2d`）及对应 `v0.15.0-elden-toolkit4.5` 工具包；
- 上游 `yzddmr6/onepluspad-2pro-macos` 的干净源码树（本次 `c5dee36`）并应用主仓库新版 `patches/v0.15.0-elden`；
- 新 `elden-prebuilt-*.tar.zst`、kernel 包与 `PREBUILT-SHA256SUMS`（用 `shasum -c` 核验）；
- 自己从设备提取的固件目录；
- 本地配置：12 GB / 256 GB、正确 `required_rollback_index`、`.063` 实测的 boot/vbmeta/firehose 哈希、保留 `.063/.096` alt 白名单。

> 上游在本次实施当天（2026-12-27 00:46 UTC 左右）才合并 `.063` 支持；Issue #9 的回复确认有宿主机单测和预构建校验，但**没有 `.063` 真机验收**。我们看到首次成功进桌面后验证了这一路线。
>
> 上游工具包解压后，本次在 macOS 上针对 `newfs_msdos` 不能处理普通文件的限制，把 `prepare_stage2b.py` 的 FAT 格式化分支改成优先使用 `mformat`（脚本本来的回退分支）；这是本地 workaround，记录在 issue 中即可。

关键配置：`required_rollback_index=1738713600`、`required_flags=0`、`required_rollback_location=0`；最终磁盘逻辑大小采用 **214406 MiB**（见第 5 节原因）。

## 3. 组装并过门禁

1. 用 `elden-assemble-macos.py` 组合 verified prebuilt、新版补丁后的 upstream、正确固件目录、本地 `.063` 配置。
   - 本次第一轮在复用旧 256 GB APFS 系统盘时用了 214422 MiB，得到 `BOOT.BIN` 通过门禁；
   - **进入桌面失败后**，确认持久 store 需要缩盘，第二轮以 **214406 MiB** 重建（见第 5 节）。
2. 核对 `BOOT.BIN`：
   - `verify_release.py` 必须 PASS（Caution 类 WARN 可能仍有，例如 Backlight / Power / Adsp / Buttons / Dpu 模块；不要用 `--strict-caution` 除非你确知影响）；
   - 二进制内同时出现 `.063` 和 `.096` 的 ZAP/VPU 哈希字节串；
   - `boot-elden-esp-raw.img` 是 GKI v4（`header_version=4`、`header_size=1584`、`ramdisk_size=0`），没有混入上游 OnePlus 的 ramoops 地址；
   - 空 seed 的 `DBRDISK1` 逻辑大小应与系统盘字节数完全一致（第二轮为 224820985856）。
3. 使用 AOSP testkey 签名生成 96 MiB 的 `boot_a`：检查 `rollback_index=1738713600`、`flags=0`、`location=0`、`pubkey_sha1=2597c218…`、签名与载荷哈希有效、`boot_header_version=4`。

## 4. 分阶段刷写

### 4.1 刷前门禁和空跑

- 用 `verify_release.py` 对 `BOOT.BIN`、`boot_a`、`esp.fat`、QDL XML 做门禁；只要有一个 FAIL 就不刷。
- 对每个 XML 执行 `qdl -n -s ufs <prog_firehose_ddr.elf> <xml>` 空跑；确认返回 0 且目标坐标如预期。
- 确认电量充足并保持供电（EDL 模式不能读电量）。

### 4.2 Stage 2A：只写 `boot_a`

- 写 LUN4 `boot_a`（`4/113318+24576`，96 MiB），回读 SHA-256 与签名镜像一致，核对 AVB 字段。
- 重启，看到 UEFI 文本 **`No macos_esp partition with the EFI system type`** 并停留约 30 秒、随后冷重启，才说明 `ABL → AVB → shim → UEFI` 通了。
- 立刻返回 Fastboot、黑屏、反复重启都不是成功；不要进入下一步。

### 4.3 Stage 2B：GPT 与系统盘

- 先写 GPT：`PrimaryGPT` 是 LBA 0..5（24,576 B），`BackupGPT` 是 LBA 61,390,843..61,390,847（20,480 B）。写前确认 XML 里没有 LUN0 保护分区地址。写后回读逐字节比对，并核对生成的 GPT 保护分区条目与备份 GPT CRC。
- 再用 `flash_stage2b_full.xml` 写：
  - `macos_esp`（1 GiB FAT32 ESP，内含 `BOOT.BIN`、`UniXNU.efi`、`unixnu.toml` 和每设备身份文件）
  - `macos_nvram`（8 MiB）
  - `macos`（**store 格式**，见下一节）
  - `LUN4 boot_a`（与 2A 相同的签名镜像）
- 用 `-R`（skip-reset）保留 Firehose 会话，写后回读比对再重启。
- 保留好各步日志与回读镜像的 SHA-256。

### 4.4 首次进桌面

- 成功时 DBG1 控制台应能看到：
  - `NativeRamBlock: self-contained store ... seed is not read`
  - `Data store state 2 ... direct 1, present ...`
  - `apfs: mountroot called!`、根卷以 `Macintosh HD` 挂载
  - `ERHAI-STATE ... WindowServer=1 loginwindow=1 Dock=1 Finder=1 SystemUIServer=1 console_user=501`
  - `ERHAI-STATE settled`
- 首批健康检查：GPU（休眠/唤醒）、显示 swap、Wi‑Fi 扫描/连接、触摸、声音。
- 之后再考虑安装上游提供的 `EldenStatus`、`EldenKeyboard`、`EldenPowerKeySleep`、`EldenOta`、`EldenHaptics`、`EldenUnlock` 等配套工具。

## 5. 系统盘与持久 store 的精确关系（本复盘最重要的一节）

新版内核 `data-persist=2` 下，`NativeRamBlock` 把系统盘放在 `macos` 分区上的持久 store 里。它和普通 APFS 镜像完全不同：

- store 开头一个块是 **`SHNGDATA` 头**：包含版本、页数、seed 哈希、`SHNGEXT1` 扩展、自包含/系统标志、present 页数、CRC；
- 接着是 **bitmap**：用位标记哪些数据页存在；
- 后面是数据页。页的大小为 4096 B。

以 256 GB 布局为例（`macos` 分区 54,892,115 个 4 KiB 块）：

- `pages` = 系统盘字节数 / 4096；持久 store 需要 `1 + ceil(pages/32768) + pages` 个分区块。
- 对 214,422 MiB（pages=54,892,032）：需要 54,893,709 块 > 54,892,115，**放不下** → 用普通 `disk.img` 写入时，内核根本找不到 store 头或容量不匹配。
- 上游 `system_disk.store_pages(partition_bytes)` 给 256 GB `macos` 分区的最大 MiB 对齐逻辑盘是 **214,415 MiB**（pages=54,890,240，`window=54,891,917`，剩 198 块）。
- macOS 的 APFS 缩盘对 7–8 MiB 的小缩容报 `-69742 ... too small`；实际选择 **214,406 MiB**（pages=54,887,936，`window=54,889,613 <= 54,892,115`，剩 2,502 块）。

**修复步骤（本次实际做法）：**

1. 复制原 `disk.img`（CoW 克隆，勿改原盘）。
2. `hdiutil attach -nomount <clone>`，`diskutil apfs resizeContainer <容器> 223745146880`（16.98 MiB 缩容），`diskutil verifyVolume` 验证 System 和 Data 卷 OK。
3. detach 后把该副本截到 214406 MiB = **224820985856 B**；修正内层 GPT（主/备头、entries CRC、last usable）。
4. 重新用该 214406 MiB 磁盘生成 BOOT.BIN（empty seed 大小变成 224820985856 B，否则内核仍会按旧页数等不到 store）。
5. 用上游 `image/system_disk.py` 的 `store_image(disk, disk.sparse, partition_bytes)` 生成**真正的 store sparse**，再用 `store_header_image(...)` 生成 `disk-header.sparse`（头块最后写）。
   - `store_image()` 产生很多小块；本次在等价前提下把 RAW 块合并（中间很短的 DONT_CARE 用零填充），从 214,345 个块缩到 **87 个块**（其中 RAW 数据约 17.9 GiB），qdl 写盘速度从 ~2 MB/s 提升到 ~40 MB/s。
   - 合并后已用上游 `StoreImage` 抽页和原始缩容盘比对，并在设备上回读验证 `SHNGDATA` 头与生成头逐字节一致。
6. 重新生成 ESP（含新 BOOT.BIN）、XML，过门禁并重新刷 Stage 2B（GPT 分区大小没变，所以可只更新 ESP/NVRAM/macos/boot_a，不必重写 GPT）。

> 不要用“直接截断 7 MiB、不管 GPT/APFS”这种做法。必须保持 APFS 容器、内层 GPT、外层分区和 BOOT.BIN seed 四者一致。
>
> 也不要手工照抄 214406；如果你从零重建或换版本，请以 `store_pages()` 与自己的分区大小为准，确认 BOOT.BIN seed、`store_header.pages`、`disk.img` 大小三者一致。

## 6. 安全边界与可恢复性

- 只读备份先于任何写入；原始 9008 备份、旧配置、旧 APFS 盘都保留不覆盖。
- `sda1..sda15` 从不写；LUN0 GPT 只写 LBA 0..5 和备份区。
- 两次 Stage 2A 通过后才进入 GPT/ESP/系统盘写入；每一步都有门禁与回读。
- 本文不提供“解锁 BL”、“强制降级”或改门禁的步骤。
- 某些工具用于扫 APFS 卷时需 `ro,nobrowse,noowners` 挂载选项（扫描 root 拥有的 `.fseventsd` 等）；这是构建机 workaround，不影响设备。

## 7. 首次成功后的状态（供对照）

- DBG1 控制台：GPU idle→slumber / wake 正常（最长唤醒 7.81 ms）；显示 5300+ swaps，0 dropped/stalled，flip 模式零拷贝；Wi‑Fi 有扫描、关联、收发。
- 主机侧 USB NCM 链路：`169.254.x.x` 对端 ping 通；DBG1/DBG3 串口存在，但用户态 USB shell（`sm8750usb`）默认未运行，SSH/屏幕共享端口也默认关闭。
- macOS 刚进桌面时时钟先被 `ERHAI-STATE` 抬到 2026-12-26T17:39:20Z 的 floor，随后正常；首次启动日志中的 `ERHAI-STATE` 有多次采样。
- 不要马上做 macOS 系统更新：版本/驱动匹配与更新后的行为未验证。

## 8. 自动旋转 / 自动亮度缺失的修复（传感器包）

首次进入桌面后，自动旋转不生效。**这不是旋转守护进程的问题，而是 ESP 缺少 `erhai-sensors.pack`。**

### 现象与日志

- `Sm8750Sensors: pack: no pack (EFI/DARWIN/erhai-sensors.pack on the ESP)`
- `Sm8750Sensors: file service: not started without a valid pack`
- `Sm8750Sensors: accel: no sensor in the list` / `sns: lookup answered type=accel found=0`
- 手动旋转的 boot-args 已存在：`sm8750-rotate=2`、`native-gop-display-rotate=90`、`erhai-touch-fixed-rotate=90`；`sm8750-rotated` 守护进程也在 Project 卷中安装。没有加速度计数据，所以自动旋转无法触发。

### 最小修复：只更新 ESP

1. 从本机 `.063` 的 `vendor_a.ext4.img`（此前 9008 只读备份取得，1.4G）中提取 TB322FC 的 `/etc/sensors`：
   - `sns_reg_config`、`config/json.lst`、`config/pakala_lsm6dso*.json` 等约 140 个文件。
   - 不要用 OnePlus 上游仓库里的 `firmware/vendor/erhai/sensors`（它是另一机型的出厂配置，不完全相同）。
2. 组装 ROM config 目录：`sns_reg.conf` 来自设备的 `sns_reg_config`；`config/` 复制设备 `config/`；写一个 `source.json` manifest（每个文件的 `path`、`source`、`sha256`）供 `make-sensor-pack.py --rom-config` 校验。
3. 运行上游 `drivers/soc/sensors/Sm8750Sensors/tools/make-sensor-pack.py --rom-config <dir> --out <upstream>/drivers/soc/out/erhai-sensors.pack`。
   - 本次 pack：**468,758 B、SSCPACK1、145 个条目**（140 个文件 + 目录）。
   - 该工具的 `--out` 只允许在仓库忽略的 `out/` 或 `private/` 下，避免把 per-unit 数据误提交。
4. 把 `erhai-sensors.pack` 拷进 ESP 的 `EFI/DARWIN/erhai-sensors.pack`（`mcopy -o -i esp.fat erhai-sensors.pack ::/EFI/DARWIN/erhai-sensors.pack`），**其余文件不变**（BOOT.BIN、IDENTITY.BIN、unixnu.toml）。
5. 用 ESP-only XML 只写 LUN0 `macos_esp`（6234536+262144），写前门禁 + `qdl -n`，写后回读 ESP 与写入镜像逐字节一致，再读回 pack 与生成包比对。
6. `qdl reset` 重启。DBG1 应看到：
   - `Sm8750Sensors: pack: ok ...`
   - `Sm8750Sensors: accel: sensor <id>, streaming at 10.000 Hz`
   - `Sm8750Sensors: accel: first sample: x=... y=... z=... m/s^2`
   - `Sm8750Sensors: light: first sample: lux=...`
   - `ERHAI-STATE settled`
7. 用户确认：**横竖屏自动旋转生效，触摸跟随正常。**

### 本次 pack 的边界（诚实记录）

这次用的是**仅 ROM 配置**的 pack，没有包含：

- 本机的 `persist` 传感器校准 registry
- `/sys/devices/soc0` 属性
- ODM 的 `json_list` / ODM 配置

生成器对此给出 warning，但服务仍加载成功并输出了加速度计、环境光数据。因此自动旋转和自动亮度在测试中正常工作；**若之后发现亮度/方向有偏差，或在其他机器上传感器不出现，需补读本机 `persist`（LUN0 `81800..89991`，8192×4KiB 块，只读）与 `soc0` 后再生成完整 pack**。完整 pack 属于单机校准数据，不可提交、不可给别的设备使用。

> 只更新 ESP 不会动 `macos` 系统盘、NVRAM、GPT 或 `boot_a`。ESP-only XML 只有一条 `macos_esp` 写入，门禁与 `qdl -n` 均需 PASS。
