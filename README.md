# Lenovo Legion Y700 Gen 4（TB322FC）原生 macOS + Android 双系统实机复盘（v0.15 → v0.17 → v1.1）

> **ZUXOS 1.5.10.063（Android 16）→ macOS 27.3（v0.15.0 → v0.17.0 → v1.0.2 → v1.1.0）→ Android + macOS 双系统** 的实机记录：方法、构建流程、刷机命令、踩到的坑、修复与验证。
>
> **本项目只包含方法文档、我们自己的脚本/补丁、脱敏截图，不包含任何 Apple / Lenovo / Qualcomm 专有二进制，也不包含私钥、序列号、设备镜像或固件。**

## 当前状态（2026-12-31）

| 项目 | 当前值 |
| --- | --- |
| 机型 | Lenovo Legion Y700 Gen 4，**TB322FC / `elden`，12 GB + 256 GB** |
| 起始系统 | **ZUXOS 1.5.10.063**（Android 16，`BQ2A.250610` / `ST_260111`），bootloader **锁定 / green** |
| 当前形态 | **Android（ZUXOS）+ macOS 27.3 双系统**，UniXNU 菜单选择；macOS 已进桌面 |
| macOS 版本 | **v1.1.0-elden（Pre-release）**（内核 `onepluspad-2pro-macos-1.1.0/xnu-12377.121.6`；上游 `7e6ee045`/`1.1.0` + `patches/v1.1.0-elden`；profile `gpu_touch_wifi_usb_v017_dpuflip`）。此前依次用过 v0.17.0 → v1.0.2（12-29）→ v1.1.0（12-31） |
| 磁盘布局 | `sda16 userdata` **82.39 GiB** · `sda17 macos_esp` 1 GiB · `sda18 macos_nvram` 8 MiB · `sda19 macos` **128.00 GiB**（`macos_disk_size_mib=131067`） |
| 多系统启动 | LUN4 `boot_a` = Stage 0（内嵌原厂 `.063` Android GKI 内核）+ UEFI→macOS；AVB rollback index `1738713600` |
| 启动菜单 | `unixnu.toml`：`default = "macos"`、`timeout = 5`；条目 macOS / Android / Restart / Power off / Fastboot |
| 全流程写入范围 | `sda1..sda15` **从未写入**；`super`（Android 系统）未写；重划 GPT 主/备表 + 新 ESP/NVRAM/macOS store/Stage0 `boot_a` 是同一次 9008 会话写入 |
| 已实测 | 双系统首次：菜单加载、5 秒进 macOS、`Data store state 2 (resumed)`、`ERHAI-STATE settled`；**v1.0.2（12-29）与 v1.1.0（12-31）两次 9008 升级**：只写 `macos_esp`+`boot_a`（1.1 GiB / 30 秒 / exit=0），启动均见 `onepluspad-2pro-macos-1.0.0` / `-1.1.0` 内核、`exec of WindowServer at 42 s`、**`ERHAI-STATE settled`**；两次升级间 Android 分区未动 |
| 尚未实测 | **Android 首次启动**（需先在 Recovery 做 `Format data / Wipe userdata`）；菜单选 Android / `boot-switch` 的来回切换；双系统下的 6K 外接、自动旋转复测；v1.1.0 的 EldenCenter / 图形机内 OTA 未在本机验证 |

> **免责声明**：这是一次特定机型 / 版本 / 布局的实机记录，不是万能刷机教程。刷机会变砖、丢数据；照着做前请自行完整备份并核对每个分区坐标。作者不对任何设备损坏负责。

## 双系统是怎么做到的（一页版）

### 盘怎么分（`--preset android-macos --grow-target android`）

| 分区 | LBA（4 KiB 扇区） | 大小 |
| --- | --- | --- |
| `sda1..sda15`（原厂保护） | 6..5,972,391 | 23.4 GiB，**不动** |
| `sda16 userdata`（Android） | 5,972,392..27,570,175 | **82.39 GiB**（其余全给 Android） |
| `sda17 macos_esp` | 27,570,176..27,832,319 | 1 GiB |
| `sda18 macos_nvram` | 27,832,320..27,834,367 | 8 MiB |
| `sda19 macos` | 27,834,368..61,388,799 | **128.00 GiB**（推荐值，`macos_disk_size_mib=131067`） |

### 构建四步

1. **缩 macOS 系统盘**：`disk.img` 用 `diskutil apfs resizeContainer` 缩到 131,067 MiB，截断并修内层 GPT，`verifyVolume` 两卷通过。
2. **按新尺寸重新组装 `BOOT.BIN`**（关键）：官方 `scripts/elden-assemble-macos.py --existing-disk disk-131067.img --existing-root-inventory <旧清单> --trust-external-root-inventory --disk-size-mib 131067`。组装器用新盘大小生成空 seed：`DBRDISK1 logical=137,433,710,592`（=33,553,152 页）。**必须重跑，不能沿用单系统 `BOOT.BIN`。**
3. **重做 store + sparse**：上游 `system_disk.store_image()` 生成 `SHNGDATA`（pages=33,553,152，present=4,284,397）；用 **16 MiB RAW chunk 上限**重新合并（`scripts/coalesce_sparse.py --max-raw-mib 16`，新版校验拒绝 >64 MiB 块）。
4. **生成多系统 bundle**：`scripts/elden_multiboot.py stage --preset android-macos --grow-target android ... --boot-bin <新 BOOT.BIN> --android-boot <stock boot_a.img> --avb-key <AOSP testkey pem> --build-esp-fat`，放入 `disk.sparse` / `disk-header.sparse`。输出新 GPT 主/备表、Stage 0 `boot_a`、带 Android 菜单的 ESP、NVRAM、XML。

### 门禁

```bash
python3 scripts/elden_multiboot.py doctor --bundle <bundle> --require-user-payloads       # 0 errors / 0 warnings
python3 scripts/verify_release.py --config <新布局 config>.toml \
  --profile gpu_touch_wifi_usb_v017_dpuflip --boot-bin <新 BOOT.BIN> --esp-fat <esp.fat> \
  --xml flash_stage2b_multiboot.xml --custom-gpt --allow-boot-a \
  --boot-a boot-elden-multiboot-signed.img \
  --disk-sparse disk.sparse --disk-header-sparse disk-header.sparse                     # PASS
python3 scripts/verify_release.py --config <config>.toml --xml flash_gpt0_multiboot.xml --custom-gpt   # PASS
qdl -n -s ufs <firehose> flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml            # rc=0
```

配置里 `[partitions.allowed_targets.*]` 的 LBA/扇区数必须改成新布局（见 `docs/DUAL-BOOT.md` §2.6），否则校验会按旧 214406 盘尺寸误报。

### 刷机（一次 9008 会话，写完自动复位）

```bash
qdl -s ufs -S <serial> <xbl_s_devprg_ns.melf> \
  flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml
```

- 写入：GPT 主/备表 → `macos_esp` → `macos_nvram` → macOS store sparse → LUN4 `boot_a`；**不写 `sda1..sda15`，不写 `super`**。
- 实测：**17.9 GiB / 1093 块 / 9 分 40 秒 / `exit=0`**（此前的正确流程）。
- 复位后 USB 短暂超时属正常；看到 `erhai macOS debug` 即已启动；约 4–5 分钟后 USB 口消失是 macOS s2idle 断 USB，不是复位。

### 踩到的大坑（详见 [docs/DUAL-BOOT.md](docs/DUAL-BOOT.md) §4）

第一次刷完 `qdl exit=0`、菜单也加载了（`Menu installed macos android (0x6)`），但 macOS **进度条卡住、约 300 秒后重启**。串口：

```
NativeRamBlock: persistent store refused: the macos partition is smaller than the store
NativeRamBlock: Data store state 4 (failed), header 9, first LBA 0, 54887936 pages
rootvnode is not set
```

**根因**：沿用了 v0.17 单系统构建的 `BOOT.BIN`，它的空 seed 仍声明旧 214,406 MiB 盘（54,887,936 页）；新 `macos` 分区只有 128 GiB（33,554,432 个 4 KiB 扇区），store 窗口 `1 + 1676 + 54,887,936 = 54,889,613 > 33,554,432`，内核拒绝挂载。

**修复**：用官方组装器对 131,067 MiB 的 `disk.img` 完整重跑（不是手改 seed 字节），重新生成 ESP/GPT/bundle，同一条 `qdl` 命令重刷后：

- `NativeRamBlock: Data store state 2 (resumed), first LBA 27834368, 33553152 pages, seed 92b8e8a4, store seed 92b8e8a4`
- `erhai-boot-guard: exec of WindowServer at 43 s`
- `ERHAI-STATE settled`（`WindowServer=1 loginwindow=1 Dock=1 Finder=1 console_user=501`）

**教训**：多系统改过 macOS 分区尺寸后，**`BOOT.BIN`、store、`disk.img` 三者尺寸必须同源**；`verify_release.py` 不会替你检查 seed 与分区的匹配，这一步只能靠流程保证或串口日志发现。

## 版本与来源（本次实际使用）

| 阶段 | 主仓库 `chenyuhao0628/legion-y700-gen4-macos` | 上游 `yzddmr6/onepluspad-2pro-macos` | 工具包 |
| --- | --- | --- | --- |
| 首次 v0.15 安装（2026-12-27） | `ea62a2d` | `c5dee36`（v0.15.0） + `patches/v0.15.0-elden` | `v0.15.0-elden-toolkit4.5` |
| 升级 v0.17.0（2026-12-28） | `97c4a50`（main） | `8ba1bac`（v0.17.0） + `patches/v0.17.0-elden` | `v0.17.0-elden-toolkit5.5`（`0cf106a`） |
| 双系统（2026-12-28） | `97c4a50`（main） | `8ba1bac` + `patches/v0.17.0-elden` | 组装器同上；**校验用主仓库 `97c4a50` 的 `verify_release.py`**（工具包 5.5 自带旧版会误报多系统 XML） |
| 升级 v1.0.2（2026-12-29） | `v1.0.2-elden`（`1e3cf70`） | `v1.0.0`（`4c19514`）+ `patches/v1.0.0-elden`（沿用） | 官方 v1.0.2 预构建；9008 只写 ESP+`boot_a` |
| 升级 v1.1.0（2026-12-31） | `v1.1.0-elden`（`4446a9a8`） | **`7e6ee045c7da`（1.1.0）** + `patches/v1.1.0-elden` | 官方 v1.1.0 预构建；9008 只写 ESP+`boot_a`（新 Stage 0） |

> 仓库更新很快。这里把“当时用的确切提交”写下来方便复现；复现前请重新核对最新 README / Issue / Release。

### 关键产物哈希（只列哈希，不附文件）

**单系统 v0.17.0**

- `BOOT.BIN`（旧 214406 MiB 盘用）：138,611,256 B — `7c658f880ef98aa3c8ceab89829fe1a696ab312be72cc94cf0355b74402e9dc0`
- `UniXNU.efi`：`9a6f166b7c3ba6436d3b96f0c050048818c6fc48dedad032bcdfd0b889da4f3c`
- `erhai-sensors.pack`：469,228 B，146 files — `db2177edbc9dd8028bcbc95841d5ba99145b1f213ee973d4e54593e45cf98587`
- 签名 `boot_a`：96 MiB GKI v4 — `3ff52ea8373ca18af9415c21c8ed82d4a9c867d697523fe9a8c85ee3661f3d59`
- `esp.fat`：1 GiB — `42d385d4a3e2d4a6209dad33fc0bc0e3f0e6d53a8eb4bbcf9668475cb64fc02a`

**双系统（131067 MiB macOS，重建后）**

- `BOOT.BIN`（seed 131067 MiB）：138,611,256 B — **`ebb675e6bd4eeea5c85ade550a66b317cd3bb15f58766836352613d6ec7810be`**
- `esp.fat`：1 GiB — `959637b8faf5d3f707204aadd5ed71e2f5306cf603ae356bda129f6ae2c9a5b8`
- `boot-elden-multiboot-signed.img`（`boot_a`）：96 MiB — `d9cdec7e31edb52d306de4f89b1474f52a41874d7b2992b49c40d1d6d576a911`
- `disk.sparse`（16 MiB 合并版）：18,011,739,076 B — `fb0bc7b7d3d6f4c155d8e11b06bd7f7e46807abe4f057091cc2d2a1575df40ec`
- `disk-header.sparse`：4,148 B — `53a377ca06af1ab25d36b2baa0a2f278067b520c90459ef9385e0b019f8242b7`
- `gpt0_multiboot_primary.bin` 24 KiB — `9fea9c4523a74136004b03e72ddac1036a0f2653149204dbf3b466e4fb8aceee`
- `gpt0_multiboot_backup.bin` 20 KiB — `51827f06ea7de274d35b48c6f36a1d2b4dbab7c72236a08bf56db0032ccc7bcc`
- `macos_nvram.img` 8 MiB — `2daeb1f36095b44b318410b3f4e8b5d989dcc7bb023d1426c492dab0a3053e74`

**双系统增量升级（131067 MiB 盘，2026-12-29 / 12-31）**

| 版本 | `BOOT.BIN` | `esp.fat` | `boot-elden-multiboot-signed.img`（`boot_a`） |
| --- | --- | --- | --- |
| v1.0.2 | 139,614,644 B — `2100782bb973baf41ef708dee41a13db55491b20e27df4401660c726d393a973` | `38d590b9ae25636bd6981e12f089cd9984c4cced746dc26c699fc1ff6ae36adb`（含 `scan/`） | `d9cdec7e…`（与 v0.17 双系统相同） |
| v1.1.0（Pre-release） | 140,638,620 B — `217a716c659e256e0430a06c3e30cbbe09e9e0c9da8dd349128547935ede6544` | 1 GiB — `24df78a69f08c88f7d5b520a8022954760b3f2189bb2f1089da2af7e03c35225` | 96 MiB — `8a5c6d383f8a99f793b8c97c14eb2f094c3e936128e0fae008a7e1fe61b36bee` |

> 三份 `BOOT.BIN` **不能混用**：单系统 v0.17 seed=224,820,985,856 B；双系统 v0.17/v1.0.2/v1.1.0 seed=137,433,710,592 B（131067 MiB）。旧 `BOOT.BIN` 放到 128 GiB 盘上会 `persistent store refused`。

## 实机截图

> 下面三张是 **v0.15 首次进桌面时**拍的（v0.17 / 双系统后未重拍）；已脱敏/检查。

### macOS 桌面（3040×1904）

![进入 macOS 后的桌面](docs/images/screenshot-02-desktop.png)

### 显示器设置（内建屏缩放、自动亮度、165Hz、旋转；2K 外接输出）

<img src="docs/images/screenshot-01-display-settings.png" width="560" alt="显示器设置页">

### 关于本机（序列号已打码 `[serial redacted]`）

<img src="docs/images/screenshot-03-about-mac-serial-redacted.jpg" width="560" alt="关于本机，序列号已遮盖">

更多说明见 [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md)。

## 文档导航

1. **[Android + macOS 双系统：构建、刷机与踩坑](docs/DUAL-BOOT.md)** — **最新 / 本文重点**：128 GiB 布局、缩容、重跑组装器、store/sparse、bundle、门禁、9008 刷机、首次启动失败与修复
2. **[v0.17.0 双系统 → v1.0.2 → v1.1.0：macOS 侧增量升级实测](docs/UPGRADE-v1.1.md)** — **最新**：只写 `macos_esp`+`boot_a`、seed 同源、`EFI/DARWIN/scan/` 锚点、门禁与回滚
3. [v0.15 → v0.17.0 升级实测](docs/UPGRADE-v0.17.md) — 新工具链组装、只写 ESP、只写 boot_a、读回校验、回滚
4. [实机实施方法](docs/METHOD.md) — v0.15 从 9008 备份到首次进桌面（含持久 store 与传感器包）
5. [问题与根因复盘](docs/TROUBLESHOOTING.md) — 每个实际遇到的失败、定位证据和修复方法
6. [自动旋转与自动亮度：传感器包修复](docs/SENSORS.md) — `erhai-sensors.pack` 的构建、ESP 更新与边界
7. [脱敏实测证据](docs/EVIDENCE.md) — 启动 / store / 自动旋转 / GPU 的关键日志摘录
8. [校验命令与脱敏清单](docs/VERIFICATION.md) — 门禁、只读回读和隐私检查
9. [注意事项与已知限制](docs/NOTES.md) — 禁区、版本限制、外接显示/传感器边界、隐私与许可
10. [参考项目与来源](docs/REFERENCES.md) — 上游仓库、设计来源与许可
11. [工具与软件环境清单](docs/TOOLS.md) — macOS / qdl / mtools / Python 版本与最小流程
12. [实机截图说明](docs/SCREENSHOTS.md)

## 本复盘的实际路线（速览）

### A. 首次安装：手工 9008 → v0.15.0（2026-12-27）

1. **不要碰 LUN0 `sda1..sda15`**；不要解锁 BL；不要降级；不改门禁。
2. 9008 只读备份当前 slot：`boot_a`、`vbmeta_a`、`dtbo_a`、主/备 GPT，以及本机固件来源。
3. 用匹配日期的主库 / 上游树 / 工具包 + **从本机提取的 `.063` 固件**重新组装 `BOOT.BIN`；门禁 PASS（含 GKI v4、AVB、白名单、`sda1..sda15` 红线）。
4. **Stage 2A**：只写 LUN4 `boot_a`；看到 UEFI 文本 **`No macos_esp partition with the EFI system type`** 停留约 30 秒才算通过。
5. **Stage 2B**：写新 GPT（仅 LBA 0..5 与备份）→ `macos_esp` / `macos_nvram` / `macos`（**持久 store 格式**）→ `boot_a`；每一步回读校验。
6. 首次进桌面；补上 `erhai-sensors.pack` 后自动旋转正常。

> 细节与坑见 [docs/METHOD.md](docs/METHOD.md)、[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)。

### B. 升级到 v0.17.0（2026-12-28）

1. 下载并 **校验** toolkit5.5 + v0.17.0 预构建（官方 SHA-256）；上游 `v0.17.0` 打全套 `patches/v0.17.0-elden` 补丁。
2. 用 v0.17 assembler `--existing-disk` 复用当前 214406 MiB 系统盘，只重组 **BOOT.BIN / UniXNU.efi / sensor pack / raw boot**；`verify_release` PASS。
3. `prepare_stage2b.py` 生成新 ESP + 新签名 `boot_a`；**保留原 `IDENTITY.BIN`**。
4. 9008：**只写 `macos_esp`** → 回读一致 → 重启 → 桌面 settled。
5. 9008：**只写 LUN4 `boot_a`**（GKI v4 / rb `1738713600` / flags 0 / loc 0 / AOSP testkey）→ 回读 AVB 通过 → 重启 → `onepluspad-2pro-macos-0.17.0`、`ERHAI-STATE settled`。
6. **没有重写** GPT、`macos_nvram`、`macos` 系统盘；旧 ESP / 旧 `boot_a` 保留可回滚。

详见 [docs/UPGRADE-v0.17.md](docs/UPGRADE-v0.17.md)。

### C. 重划为 Android + macOS 双系统（2026-12-28）

1. 先按 `--preset android-macos --grow-target android` 规划：**Android userdata 82.39 GiB / macOS 128 GiB**。
2. 把 `disk.img` 缩到 131,067 MiB 并重建 store（`pages=33,553,152, present=4,284,397`）、16 MiB 合并 sparse。
3. **用官方组装器按 131,067 MiB 重跑 `BOOT.BIN`**（seed 自动匹配）；`elden_multiboot.py stage` 重新生成 GPT 主/备表、Stage 0 `boot_a`、ESP 菜单、XML。
4. 门禁全过（doctor / verify / GPT-only / `qdl -n`）后 9008 一次会话写入：`flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml`。
5. 首次刷完卡进度条（旧 seed 不匹配）→ 重新组装后第二次刷写 → `Data store state 2 (resumed)` → `ERHAI-STATE settled` 进桌面。
6. 待做：Android 首次启动前 Recovery `Format data / Wipe userdata`；菜单切换验证；**不要接受 Android 系统 OTA**。

详见 [docs/DUAL-BOOT.md](docs/DUAL-BOOT.md)。


### D. 双系统上的 macOS 侧增量升级：v1.0.2 → v1.1.0（2026-12-29 / 12-31）

1. **只更新 macOS，不重划盘**：现有布局 `userdata` 82.39 GiB + `macos` 128 GiB 不动。
2. 取对应版本的主仓库（v1.0.2 = `1e3cf70`；v1.1.0 = `4446a9a8`）+ **该版本 manifest 指定的上游 commit**（v1.1.0 是 `7e6ee045c7da`）+ 各自 `patches/` + **核心布局配置**（12+256、`.063` 哈希、allowed_targets 用 128 GiB 布局 + `required_rollback_index=1738713600`）。
3. `elden-assemble-macos.py --existing-disk <131067 MiB disk.img> --existing-root-inventory <ESP 的 scan/root-inventory.json> --trust-external-root-inventory --disk-size-mib 131067` 重新生成 `BOOT.BIN`（seed 必须 137,433,710,592 = 33,553,152 页）；**不能沿用旧版本 BOOT.BIN**。
4. `elden_multiboot.py stage --preset android-macos --grow-target android --android-gib 64 --boot-bin <新> --touch-fw <本机触控固件> --theme picker`；**把 `EFI/DARWIN/scan/`（disk.json / root-inventory.json / apple.trustcache）放回新 ESP**（机内 OTA 锚点；`disk.json` 的 `size_mib` 必须是 131067）。
5. 门禁：`verify_release --xml flash_upgrade_esp_boota.xml --custom-gpt --allow-boot-a --boot-a …` → PASS；`doctor`（不带 `--require-user-payloads`）→ passed；`qdl -n` → rc=0。
6. 9008：**只写 `macos_esp` + `boot_a`**（1.1 GiB / 30 秒 / exit=0）。v1.0.2 的 `boot_a` 与旧双系统相同；v1.1.0 的 `boot_a` 是新 Stage 0（要一起写，保持配套）。
7. 串口验证：`Data store state 2 (resumed)` + `seed 92b8e8a4 = store seed` + 对应内核版本 `onepluspad-2pro-macos-1.0.0/1.1.0` + `ERHAI-STATE settled`。
8. 回滚：v1.1.0 → v1.0.2 需同时写回 v1.0.2 的 ESP 和其 `boot_a`（`d9cdec7e…`）；v0.17 双系统的 `boot_a` 也是 `d9cdec7e…`。

详见 [docs/UPGRADE-v1.1.md](docs/UPGRADE-v1.1.md)。

## 最关键的教训

> **① macOS 分区不是普通 `disk.img`，是持久 store；seed、store、disk 必须同源。**
>
> `data-persist=2` 的 `NativeRamBlock` 要求 `macos` 分区开头是 **`SHNGDATA` 头块**，接着 bitmap，再数据页。只把普通 APFS 镜像按字节写进去 → 根卷挂不上，界面**进度条一直不动**。并且 **BOOT.BIN 的空 seed 逻辑盘大小、store 页数、`disk.img` 大小必须一致**：
> - 单系统 256 GB 历史值：214,406 MiB（`store_pages=54,887,936`；理论上限 214,415 MiB = 54,892,115 块）
> - 双系统 macOS 128 GiB：`macos_disk_size_mib=131067`，store 33,553,152 页，seed 137,433,710,592 B；`1+1024+33,553,152=33,554,177 <= 33,554,432`
> - **多系统改分区后必须重跑组装器**，否则 `persistent store refused: the macos partition is smaller than the store` → `rootvnode is not set` → 300 秒重启（我们实际踩到）。
> - 详见 [docs/DUAL-BOOT.md](docs/DUAL-BOOT.md) 与 [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)。

> **② 自动旋转不生效 = ESP 缺少 `erhai-sensors.pack`。**
>
> 不是旋转守护进程或显示驱动。补上本机 vendor_a 配置生成的 `SSCPACK1` pack 后：`accel: first sample x=... y=... z=... m/s^2`、`light: first sample lux=...`，用户确认自动旋转与触摸跟随正常。见 [docs/SENSORS.md](docs/SENSORS.md)。

> **③ 多系统升级要分清哪些写入会破坏启动链；v1.0.2+ 的 macOS 机内 OTA 不碰 Android。**
>
> - **macOS 侧 OTA**（`elden-ota` / `ota_push.sh`）只改 ESP 的 `EFI/DARWIN/BOOT.BIN` 与 `BOOT.PREV.BIN`，不动 `boot_a`、不动 `unixnu.toml` → 双系统安全。
> - **整盘重写 ESP**（单系统 `flash_esp.sh` 的 `esp.fat`）会覆盖掉 Android 菜单 → 多系统下不要用；必须 9008 更新时用多系统 `stage` 重新生成的 ESP。
> - **写单系统 `boot_a`** 会覆盖 Stage 0（内嵌 Android 内核）→ 不要用。
> - **Android 系统 OTA（ColorOS/ZUXOS 更新）** 会写 A 槽 `super`，后续更新还可能改写 `boot_a` → **双系统下严禁接受**；也不要升级到 ColorOS 17（可能进不了 fastboot）。这是上游 `docs/INSTALL.md` 的明文警告。
- **v1.0.2+ 的机内 OTA**（`elden-self-update` → `elden-ota apply`）只写 ESP 的 `BOOT.BIN`/`BOOT.PREV.BIN`（`apply-uefi` 只写 `UniXNU.efi`/`BOOTAA64.EFI`/`touch.bin`），**不写 `boot_a`、不改 `unixnu.toml`** → 双系统安全；需要 ESP 里有 `EFI/DARWIN/scan/`（`disk.json`/`root-inventory.json`/`apple.trustcache`）。它还会做 data-seed 校验（`DATA-SEED MISMATCH` 拒绝旧尺寸 seed）。

## 已验证 / 未验证（诚实边界）

**已验证**

- v0.15：首次进桌面；自动旋转生效、触摸正常（用户确认）；环境光有数据（`light: first sample lux=...`）；2K 外接输出可用（2560×1440）。
- v0.17.0 单系统：新内核启动；`ERHAI-STATE settled`；新 sensor pack `ok`（`154 entries, 469228 bytes`）；加速度计有 sample。
- v0.17.0 单系统升级只改了 `macos_esp` 和 `boot_a`；回读一致、门禁 / AVB 通过。
- **双系统**：GPT + ESP + NVRAM + store + Stage 0 `boot_a` 一次写入 `exit=0`；菜单加载 macOS+Android；默认进 macOS 桌面（`ERHAI-STATE settled`）；`Data store state 2 (resumed)` 且 `seed = store seed`。
- **v1.0.2 / v1.1.0 增量升级**：只写 `macos_esp`+`boot_a`（1.1 GiB / 30.1 s / exit=0）；分别启动到 `onepluspad-2pro-macos-1.0.0` / `-1.1.0` 内核并 `ERHAI-STATE settled`；Android 分区未动。

**未验证 / 需注意**

- **Android 首次启动**：尚未实测；`userdata` 尺寸已变，需先在 Recovery 做 `Format data / Wipe userdata`，否则可能卡开机。
- **UniXNU 菜单选 Android / `boot-switch` 切换**：配置和条目已就位（`Menu installed macos android (0x6)`），切换动作未实测。
- **v1.1.0 的 EldenCenter、图形机内 OTA、10-bit 压缩显示 / 线性光夜览、旋转自适应音量键**：上游列出的新特性，本机只验证到默认启动进桌面；未逐项实测（v1.1.0 为 Pre-release）。
- **双系统下的 6K G32P 外接、DSC、1440p144、自动旋转、触控**：未复测（单系统 v0.17 也未测 6K）。
- 自动亮度：只确认数据源恢复（环境光有采样），**未做遮挡→亮度变化闭环测试**。
- 其它：系统在线更新不可用、无 Secure Enclave（FileVault / 高级 iCloud 不可用）、x86 应用不可用、睡眠只能用电源键唤醒——详见 [docs/NOTES.md](docs/NOTES.md)。
- 账户：目前仍是默认 `erhai` / `yzddmr6`（自动登录）；**请尽快改密**。双系统重刷清空了原 macOS 数据（用户已确认不备份）。

## 一起开源的具体内容

| 内容 | 位置 | 说明 |
| --- | --- | --- |
| 双系统构建 / 刷机 / 踩坑 | `docs/DUAL-BOOT.md` | **新增**：128 GiB 布局、缩容、组装器重跑、store/sparse、bundle、门禁、刷机、首次失败根因 |
| 完整方法 / 故障复盘 / 升级实测 | `docs/` | 含首次安装、升级 v0.17、传感器包修复 |
| macOS 工具链本地补丁 | `patches/prepare_stage2b-mformat-darwin.patch` | macOS 上优先 `mformat` 处理普通 FAT32 镜像 |
| 非 root 扫描补丁 | `patches/elden-assemble-macos-noowners.patch` | `mount_apfs` 加 `noowners` 才能扫 `.fseventsd` |
| 固件字节对比 helper | `scripts/compare_firmware_bytes.py` | 只读比较本机提取的固件目录 |
| 传感器包构建 helper | `scripts/build_sensor_pack.py` | 从本机 `vendor_a.ext4.img` 提取 `/etc/sensors` → 调上游生成器 → `SSCPACK1` |
| Android sparse 合并 helper | `scripts/coalesce_sparse.py` | 把 10 万+ 4 KiB RAW 块合并成少数大块（qdl 提速）；`--max-raw-mib 16` 满足新版 ≤64 MiB 校验 |
| 发布前隐私扫描 | `scripts/sanitize_check.py` | 启发式检查（非保证） |
| QDL XML 模板 | `templates/` | 坐标仅适用本机 256 GB 布局，使用前必须核对；多系统 XML 由 `elden_multiboot.py` 生成 |

**为什么不能分享构建二进制**：`BOOT.BIN` / raw boot / 签名 `boot_a` 含 Apple 内核集合与厂商驱动；`disk.img`/`disk.sparse`/`esp.fat` 含 macOS 系统文件；本机固件（`.mbn/.elf/.bin`）、`erhai-sensors.pack`、`persist` 校准受版权或单机隐私限制。上游也不分发这些内容。这里只分享**方法、脚本、补丁和脱敏模板**。

**可以安全分享的数值**：公开 AOSP testkey 公钥 SHA-1、rollback_index 等固定值，以及产物的 SHA-256（不附文件）。

## 本仓库不包含什么

- 不包含 `BOOT.BIN`、`boot-elden-multiboot-signed.img`、`disk.img`、`disk.sparse`、`esp.fat`、固件 `.mbn/.elf/.bin`；
- 不包含 `testkey_rsa4096.pem` 私钥；
- 不包含设备序列号、UUID、MAC、ECID 或任何可识别设备的标识（截图里的「关于本机」序列号已打码）；
- 不包含产物的完整镜像/二进制，只有哈希。

## 许可与致谢

文档以 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布；`scripts/sanitize_check.py` 为 MIT。参考项目与完整致谢见 [docs/REFERENCES.md](docs/REFERENCES.md)；第三方代码、固件与工具受各自许可证约束。

- 设备移植与预构建：[chenyuhao0628/legion-y700-gen4-macos](https://github.com/chenyuhao0628/legion-y700-gen4-macos)
- 上游：[yzddmr6/onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos)（以及其 README 致谢的 UniXNU 等社区项目）
