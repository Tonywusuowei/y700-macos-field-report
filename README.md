# Lenovo Legion Y700 Gen 4（TB322FC）原生 macOS 实机复盘

> **ZUXOS 1.5.10.063（Android 16）→ macOS 27.3（v0.15.0）→ 升级 v0.17.0** 的实机记录：方法、踩到的坑、修复与验证。
>
> **本项目只包含方法文档、我们自己的脚本/补丁、脱敏截图，不包含任何 Apple / Lenovo / Qualcomm 专有二进制，也不包含私钥、序列号或设备镜像。**

## 当前状态（2026-12-28）

| 项目 | 当前值 |
| --- | --- |
| 机型 | Lenovo Legion Y700 Gen 4，**TB322FC / `elden`，12 GB + 256 GB** |
| 起始系统 | **ZUXOS 1.5.10.063**（Android 16，`BQ2A.250610` / `ST_260111`），bootloader **锁定 / green** |
| 当前版本 | **v0.17.0**（内核 `onepluspad-2pro-macos-0.17.0/xnu-12377.121.6`；profile `gpu_touch_wifi_usb_v017_dpuflip`，工具包 `v0.17.0-elden-toolkit5.5`） |
| 升级日期 | 2026-12-28 |
| 首次进桌面 | 2026-12-27（v0.15.0，手工 9008 安装） |
| 当前升级方式 | **只写 `macos_esp` → 重启确认 → 只写 LUN4 `boot_a`**；**未重写 GPT / NVRAM / macOS 系统盘**，数据保留 |
| 全流程写入范围 | v0.15 首次：LUN4 `boot_a` → LUN0 GPT 主/备表 → `macos_esp` / `macos_nvram` / `macos`；升级：`macos_esp` + `boot_a` |
| 禁止写入区 | LUN0 `sda1..sda15`（LBA 6..5,972,391）**从未写入** |
| 验证日志 | `onepluspad-2pro-macos-0.17.0/xnu-12377.121.6`、`ERHAI-STATE ... WindowServer=1 loginwindow=1 Dock=1 Finder=1`、`ERHAI-STATE settled`、`Sm8750Sensors: accel: first sample ... m/s^2` |

> **免责声明**：这是一次特定机型 / 版本 / 布局的实机记录，不是万能刷机教程。刷机会变砖、丢数据；照着做前请自行完整备份并核对每个分区坐标。作者不对任何设备损坏负责。

## 版本与来源（本次实际使用）

| 阶段 | 主仓库 `chenyuhao0628/legion-y700-gen4-macos` | 上游 `yzddmr6/onepluspad-2pro-macos` | 工具包 |
| --- | --- | --- | --- |
| 首次 v0.15 安装（2026-12-27） | `ea62a2d`（`.063` ZAP/VPU 白名单） | `c5dee36`（v0.15.0） + `patches/v0.15.0-elden` | `v0.15.0-elden-toolkit4.5` |
| 升级 v0.17.0（2026-12-28） | `97c4a50`（main） | `8ba1bac`（v0.17.0） + `patches/v0.17.0-elden` | `v0.17.0-elden-toolkit5.5`（`0cf106a`） |

> 仓库更新很快。这里把“当时用的确切提交”写下来方便复现；复现前请重新核对最新 README / Issue / Release。

### 关键产物哈希（只列哈希，不附文件）

- v0.17.0 `BOOT.BIN`：138,611,256 B — `7c658f880ef98aa3c8ceab89829fe1a696ab312be72cc94cf0355b74402e9dc0`
- v0.17.0 `UniXNU.efi`：`9a6f166b7c3ba6436d3b96f0c050048818c6fc48dedad032bcdfd0b889da4f3c`
- v0.17.0 `erhai-sensors.pack`：469,228 B，146 files — `db2177edbc9dd8028bcbc95841d5ba99145b1f213ee973d4e54593e45cf98587`
- v0.17.0 签名 `boot_a`：96 MiB GKI v4 — `3ff52ea8373ca18af9415c21c8ed82d4a9c867d697523fe9a8c85ee3661f3d59`
- v0.17.0 `esp.fat`：1 GiB — `42d385d4a3e2d4a6209dad33fc0bc0e3f0e6d53a8eb4bbcf9668475cb64fc02a`
- v0.15 最终 `BOOT.BIN`：`466a4cb3c6effa6eead8106a6cdb9fe711eadd1933aa2fe3e607033d539584eb`
- v0.15 签名 `boot_a`：`66a4be57f7da12d449cacbd9a6d3bb638f988af1de287c95a8bceca2102453a9`

## 实机截图

> 下面三张是 **v0.15 首次进桌面时**拍的（v0.17 升级后未重拍）；已脱敏/检查。

### macOS 桌面（3040×1904）

![进入 macOS 后的桌面](docs/images/screenshot-02-desktop.png)

### 显示器设置（内建屏缩放、自动亮度、165Hz、旋转；2K 外接输出）

<img src="docs/images/screenshot-01-display-settings.png" width="560" alt="显示器设置页">

### 关于本机（序列号已打码 `[serial redacted]`）

<img src="docs/images/screenshot-03-about-mac-serial-redacted.jpg" width="560" alt="关于本机，序列号已遮盖">

更多说明见 [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md)。

## 文档导航

1. **[v0.15 → v0.17.0 升级实测](docs/UPGRADE-v0.17.md)** — **最新**：新工具链组装、只写 ESP、只写 boot_a、读回校验、回滚
2. [实机实施方法](docs/METHOD.md) — v0.15 从 9008 备份到首次进桌面（含持久 store 与传感器包）
3. [问题与根因复盘](docs/TROUBLESHOOTING.md) — 每个实际遇到的失败、定位证据和修复方法
4. [自动旋转与自动亮度：传感器包修复](docs/SENSORS.md) — `erhai-sensors.pack` 的构建、ESP 更新与边界
5. [脱敏实测证据](docs/EVIDENCE.md) — 启动 / store / 自动旋转 / GPU 的关键日志摘录
6. [校验命令与脱敏清单](docs/VERIFICATION.md) — 门禁、只读回读和隐私检查
7. [注意事项与已知限制](docs/NOTES.md) — 禁区、版本限制、外接显示/传感器边界、隐私与许可
8. [参考项目与来源](docs/REFERENCES.md) — 上游仓库、设计来源与许可
9. [工具与软件环境清单](docs/TOOLS.md) — macOS / qdl / mtools / Python 版本与最小流程
10. [实机截图说明](docs/SCREENSHOTS.md)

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
4. 9008：**只写 `macos_esp`**（v0.17 门禁 `--custom-gpt` PASS、`qdl -n` PASS）→ 回读一致 → 重启 → 桌面 settled。
5. 9008：**只写 LUN4 `boot_a`**（GKI v4 / rb `1738713600` / flags 0 / loc 0 / AOSP testkey）→ 回读 AVB 通过 → 重启 → `onepluspad-2pro-macos-0.17.0`、`ERHAI-STATE settled`。
6. **没有重写** GPT、`macos_nvram`、`macos` 系统盘；旧 ESP / 旧 `boot_a` 保留可回滚。

详见 [docs/UPGRADE-v0.17.md](docs/UPGRADE-v0.17.md)。

## 最关键的教训

> **① `macos` 分区不是普通 `disk.img`，是持久 store。**
>
> `data-persist=2` 的 `NativeRamBlock` 要求 `macos` 分区开头是 **`SHNGDATA` 头块**，接着 bitmap，再数据页。直接把普通 APFS 镜像按字节写进去 → 根卷挂不上，图形界面**进度条一直不动**。
>
> 并且 **BOOT.BIN 的空 seed 逻辑盘大小、store 页数、`disk.img` 大小必须一致**。256 GB 布局里：
> - 最大能放进 `macos`（54,892,115 个 4 KiB 块）的 MiB 对齐系统盘 = **214,415 MiB**（`store_pages()`）
> - macOS `diskutil apfs resizeContainer` 对 7–8 MiB 的小缩容报 `-69742 ... too small`；我们实际成功用了 **214,406 MiB**（16.98 MiB 缩容，`window = 54,889,613 <= 54,892,115`）
> - **修复**：缩小 `disk.img`、改内层 GPT、重做 BOOT.BIN seed、用上游 `system_disk.store_image()` 生成 store sparse；见 [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) 与 [docs/METHOD.md](docs/METHOD.md) 第 5 节。

> **② 自动旋转不生效 = ESP 缺少 `erhai-sensors.pack`。**
>
> 不是旋转守护进程或显示驱动。补上本机 vendor_a 配置生成的 `SSCPACK1` pack 后：`accel: first sample x=... y=... z=... m/s^2`、`light: first sample lux=...`，用户确认自动旋转与触摸跟随正常。见 [docs/SENSORS.md](docs/SENSORS.md)。

> **③ 升级可以只写 ESP 和 boot_a，不必重装。**
>
> v0.17.0 工具链可以复用现有 store 盘只重组启动产物；正式写入只有 2 个分区。新 `boot_a`（新版 UEFI 固件）+ 新 ESP（`BOOT.BIN` + `UniXNU.efi`）配套。见 [docs/UPGRADE-v0.17.md](docs/UPGRADE-v0.17.md)。

## 已验证 / 未验证（诚实边界）

**已验证**

- v0.15：首次进桌面；自动旋转生效、触摸正常（用户确认）；环境光有数据（`light: first sample lux=...`）；2K 外接输出可用（2560×1440）。
- v0.17.0：新内核启动（`onepluspad-2pro-macos-0.17.0`）；`ERHAI-STATE settled`；新 sensor pack `ok`（`154 entries, 469228 bytes; ... soc0`）；加速度计有 sample。
- v0.17.0 升级过程中 **只改了 `macos_esp` 和 `boot_a`**；两者回读逐字节一致、门禁 / AVB 通过。

**未验证 / 需注意**

- 自动亮度：只确认数据源恢复（环境光有采样），**未做遮挡→亮度变化闭环测试**。
- v0.17 下 **6K G32P（需 DSC）外接**尚未复测；v0.15 上它不输出，2K 屏正常。上游 v0.17 宣称支持 DSC / 5K60 / 4K120 / 1440p144，值得试。
- 多系统（Android + macOS）：上游工具链已就绪、文档注明实机验证有限；我们当前是**纯 macOS** 布局、没有完整 Android 镜像备份，**未做**。
- 其它：系统在线更新不可用、无 Secure Enclave（FileVault / 高级 iCloud 不可用）、x86 应用不可用、睡眠只能用电源键唤醒——详见 [docs/NOTES.md](docs/NOTES.md)。
- 账户：目前仍是默认 `erhai` / `yzddmr6`（自动登录）；**请尽快改密**。自定义账号可在「系统设置 → 用户与群组」新建/修改；或在从零重装时用 v0.17 的 `--user/--password/--recipe`（会重建系统盘）。

## 一起开源的具体内容

| 内容 | 位置 | 说明 |
| --- | --- | --- |
| 完整方法 / 故障复盘 / 升级实测 | `docs/` | 含首次安装、升级 v0.17、传感器包修复 |
| macOS 工具链本地补丁 | `patches/prepare_stage2b-mformat-darwin.patch` | macOS 上优先 `mformat` 处理普通 FAT32 镜像 |
| 非 root 扫描补丁 | `patches/elden-assemble-macos-noowners.patch` | `mount_apfs` 加 `noowners` 才能扫 `.fseventsd` |
| 固件字节对比 helper | `scripts/compare_firmware_bytes.py` | 只读比较本机提取的固件目录 |
| 传感器包构建 helper | `scripts/build_sensor_pack.py` | 从本机 `vendor_a.ext4.img` 提取 `/etc/sensors` → 调上游生成器 → `SSCPACK1` |
| Android sparse 合并 helper | `scripts/coalesce_sparse.py` | 把 10 万+ 4 KiB RAW 块合并成少数大块（qdl 提速） |
| 发布前隐私扫描 | `scripts/sanitize_check.py` | 启发式检查（非保证） |
| QDL XML 模板 | `templates/` | 坐标仅适用本机 256 GB 布局，使用前必须核对 |

**为什么不能分享构建二进制**：`BOOT.BIN` / raw boot / 签名 `boot_a` 含 Apple 内核集合与厂商驱动；`disk.img`/`disk.sparse`/`esp.fat` 含 macOS 系统文件；本机固件（`.mbn/.elf/.bin`）、`erhai-sensors.pack`、`persist` 校准受版权或单机隐私限制。上游也不分发这些内容。这里只分享**方法、脚本、补丁和脱敏模板**。

**可以安全分享的数值**：公开 AOSP testkey 公钥 SHA-1、rollback_index 等固定值，以及产物的 SHA-256（不附文件）。

## 本仓库不包含什么

- 不包含 `BOOT.BIN`、`boot_a` 签名镜像、`disk.img`、`disk.sparse`、`esp.fat`、固件 `.mbn/.elf/.bin`；
- 不包含 `testkey_rsa4096.pem` 私钥；
- 不包含设备序列号、UUID、MAC、ECID 或任何可识别设备的标识（截图里的「关于本机」序列号已打码）；
- 不包含产物的完整镜像/二进制，只有哈希。

## 许可与致谢

文档以 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布；`scripts/sanitize_check.py` 为 MIT。参考项目与完整致谢见 [docs/REFERENCES.md](docs/REFERENCES.md)；第三方代码、固件与工具受各自许可证约束。

- 设备移植与预构建：[chenyuhao0628/legion-y700-gen4-macos](https://github.com/chenyuhao0628/legion-y700-gen4-macos)
- 上游：[yzddmr6/onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos)（以及其 README 致谢的 UniXNU 等社区项目）
