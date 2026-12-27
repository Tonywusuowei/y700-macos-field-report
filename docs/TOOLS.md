# 工具与软件环境清单

> 本次实际使用的环境（2026-12-26/27）。版本是当时的记录；上游/Homebrew 更新后可能不同。需要**必选**还是**可选**见列。

## 1. 主机与系统

| 工具/环境 | 版本 | 用途 | 必选？ |
| --- | --- | --- | --- |
| macOS 主机 | 27.3.1（26C91），arm64 | 所有构建、验证、截图 | 是（`elden-assemble-macos.py` 只支持 macOS） |
| Python | 3.13.14（`/opt/homebrew/bin/python3.13`；本次用 `08-prebuilt/venv`） | 运行上游/工具包脚本、本项目脚本 | 是 |
| qdl | 2.9.1（Homebrew） | 9008 EDL 读取/写入/重置/空跑 | 是 |
| libusb | 1.0.30（qdl 依赖） | 同上 | 是 |
| Homebrew `mtools` | 4.0.50（mformat/mdir/mcopy/mmd） | FAT32 ESP 镜像打包（macOS 上 `newfs_msdos` 处理普通文件失败） | 是 |
| `hdiutil` / `diskutil` | macOS 自带 | 挂载 APFS 镜像、`apfs resizeContainer`、`verifyVolume`、attach/detach | 是 |
| `/usr/bin/timeout` | macOS 自带 | 限制 EDL/reset 等命令等待时间 | 是（可选） |
| `shasum` | macOS 自带 | SHA-256 校验 | 是 |
| `plutil`、`ioreg`、`sysctl`、`log` | macOS 自带 | 运行时只读诊断 | 可选 |
| `mformat` 4.0.50 配套 `mdir`/`mcopy` | mtools | ESP 内容检查/回读 | 是 |

## 2. 上游仓库/资产（不是“安装工具”，但必须按版本取）

| 资产 | 链接 | 用途 |
| --- | --- | --- |
| `chenyuhao0628/legion-y700-gen4-macos` `main`（本次 `ea62a2d`） | <https://github.com/chenyuhao0628/legion-y700-gen4-macos> | TB322FC/elden 补丁、工具包、预构建、文档 |
| `v0.15.0-elden-toolkit4.5` release 工具包 | 同上 releases | `elden-assemble-macos.py`、`verify_release.py`、`prepare_stage2b.py`、`elden-sign-boot.py`、`elden_gpt_carve.py`、`elden_identity.py`、`tablet_selfcheck.py` 等 |
| `yzddmr6/onepluspad-2pro-macos`（本次 `c5dee36`） | <https://github.com/yzddmr6/onepluspad-2pro-macos> | 上游内核/用户态基线 |
| `elden-prebuilt-kernel.tar.zst`、`elden-prebuilt-boot.tar.zst`、`elden-prebuilt-userland.tar.zst` + `PREBUILT-SHA256SUMS` | 主仓库 release | 需要 `shasum -c` 核验；预构建被实测白名单检查 |
| `prog_firehose_ddr.elf`（本次 `xbl_s_devprg_ns.melf`，1,697,740 B） | 原厂本机备份/高版本包 | qdl 与设备通信的 Firehose programmer；**不要用别的机型的** |
| 原厂 `boot_a.img`、`vbmeta_a.img`、`vbmeta_system_a.img`、`dtbo_a.img`、GPT 主/备、`vendor_a.ext4.img` | 本机 9008 只读备份 | 签名 reference/差异对比/传感器配置/恢复；**不上传** |

## 3. 上游工具包主要脚本（本次实际调用）

| 脚本 | 作用 | 何时用 |
| --- | --- | --- |
| `scripts/elden-assemble-macos.py` | 校验预构建/固件、准备 Apple 输入、建 recipe/APFS/项目盘、组 KC 与 `BOOT.BIN`/raw boot、末端 gate | 组装阶段（两次：214422 与 214406 MiB） |
| `scripts/verify_release.py` | 刷前硬门禁：固件白名单/偏移、GKI v4、AVB、GPT 红线、XML 目标等 | 组装后、打包后、ESP-only XML 时 |
| `scripts/prepare_stage2b.py` | 建 `esp.fat`（含 BOOT.BIN/UniXNU/IDENTITY）、`macos_nvram.img`、sparse、签名 boot_a、门禁 | Stage 2B 打包（本次 `disk.sparse` 改用上游 `system_disk.store_image()` 生成，不用脚本默认的 raw sparse） |
| `scripts/elden-sign-boot.py` | AVB 签名/验证 96 MiB `boot_a` | 签 raw boot；verify 回读 |
| `scripts/elden_gpt_carve.py` | 从原厂 GPT 规划/生成 256 GB GPT（主/备）与 QDL XML | 规划 + 生成 XML |
| `scripts/elden_identity.py` | ESP 每设备身份 `IDENTITY.BIN` 生成/校验 | `prepare_stage2b.py` 内部调用；复刷时可复用原文件 |
| `scripts/tablet_selfcheck.py` | 经 DBG3 的实时自检（桌面起来后可用） | 可选诊断；本次桌面起来前 DBG3 没有用户态 shell |
| `drivers/soc/sensors/Sm8750Sensors/tools/make-sensor-pack.py` | 打包 `erhai-sensors.pack`（SSCPACK1） | 自动旋转/亮度修复 |
| `image/system_disk.py`（`store_image` / `store_header_image` / `StoreImage`） | 生成/验证持久 store sparse 与 header；内存中解析 store | 第一次进桌面卡进度条后的修复、抽样验证 |
| `tools/build-support/collection.py --persistent-data` | 链接带持久数据支持的 kernel collection | 由 `elden-assemble-macos.py` 第 6 步调用 |
| `tools/boot-build-kc.py` | 把 KC/DTB/trust cache/data seed 组成 raw boot | 由 assembler 调用 |
| `tools/installer/sensors.py` | 上游安装器的 sensor pack 构建（需要 RAM 安装器报告） | 未走这条（我们手工 9008 路线）；仅作参考 |
| `tools/install` / `tools/installer/main.py` | 上游电脑路线完整安装（fastboot/安装环境） | 未使用；我们走手工 9008 Stage 2A/2B |

> 上游工具不是 pip/npm 安装的包；推荐按上游 README 的方式取得 release 工具包并解压，或者克隆上游树 + 打补丁。本文**不**提供可刷镜像。

## 4. 本仓库原创脚本

| 脚本 | 依赖 | 说明 |
| --- | --- | --- |
| `scripts/build_sensor_pack.py` | Python 3.11+、`7z`（或 `bsdtar`）、上游 checkout | 从本机 `vendor_a.ext4.img` 提取 `/etc/sensors` → 生成 manifest → 调上游 `make-sensor-pack.py` → 校验 `SSCPACK1` |
| `scripts/coalesce_sparse.py` | Python 3.11+ | 合并 Android sparse `RAW` 短间隙大块（qdl 提速）；会把 DONT_CARE 变零写入，注意语义 |
| `scripts/compare_firmware_bytes.py` | Python 3.11+ | 只读对比两个固件目录，ELF 差异按 PT_LOAD 内外分类 |
| `scripts/sanitize_check.py` | Python 3.11+ | 提交前启发式隐私/二进制扫描（非保证） |

## 5. 其他可选工具（只在文档/诊断阶段用过）

| 工具 | 版本 | 用途 |
| --- | --- | --- |
| 7-Zip（brew `p7zip`/`7z`） | 17.05 | 从 `vendor_a.ext4.img` 只读提取 `etc/sensors` |
| `tesseract` | 5.5.2（含 `chi_sim` 语言包） | 发布截图前的 OCR 隐私检查 |
| Pillow（PIL） | 11.3.0（系统 Python 3.9） | 截图序列号打码（白块） |
| `git`、SSH（`git@github.com`） | macOS 自带/Homebrew | 推送 GitHub（无 `gh` CLI；本次用 SSH key） |
| `curl`、GitHub REST API | macOS 自带 | 查 release/issues/核对远端文件 |
| `ioreg` / `sysctl` / `log` / `pgrep` | macOS 自带 | 设备侧只读诊断（用户态/内核状态） |
| `screen`/`picocom`/自写 Python（termios+select） | 系统/自写 | 读取 DBG1 内核 console（115200 8N1，USB CDC-ACM）；注意不要发 `reset`/`poke`/`panic` |

## 6. 最小可用流程（工具顺序）

1. `brew install qdl mtools p7zip` → `qdl list` 能见 9008 设备；`mformat/mdir/mcopy` 可用。
2. 下载并 `shasum -a` 核对上游工具包、预构建包和 kernel；本地解压到工作目录。
3. 用 `elden-assemble-macos.py` 组装 `BOOT.BIN` + raw boot；`verify_release.py` PASS。
4. `elden-sign-boot.py` 签名 boot_a；`prepare_stage2b.py` 生成 ESP/NVRAM/签名 boot（`disk.sparse` 用 `system_disk.store_image()`、`store_header_image()`）。
5. `elden_gpt_carve.py` 生成 GPT/XML；`verify_release.py --xml ... --allow-boot-a` + `qdl -n` 空跑。
6. `qdl -s ufs -R ...` 写；read 回读；`qdl reset`。
7. 进桌面后若自动旋转/亮度不工作：`build_sensor_pack.py` + ESP-only `flash_esp_only.xml`（仅 `macos_esp`）。
8. 发布前 `python3 scripts/sanitize_check.py .` 并人工复核。

> 详细命令和参数见 `docs/METHOD.md`、`docs/SENSORS.md`、`docs/VERIFICATION.md`。注意：上游工具版本/行号会变（例如 `prepare_stage2b.py` 的 mformat/`noowners` 补丁是对特定版本脚本的 diff）。
