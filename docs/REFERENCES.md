# 参考项目、来源与引用

> 本仓库只是 **一次 TB322FC / ZUXOS 1.5.10.063 的实机实施复盘**。真正的设备移植、内核驱动和预构建来自下列上游；请以各项目的 README、NOTICE、LICENSE 与当时最新提交为准。这里没有复制它们的源代码或二进制。

## 直接依赖 / 实施依据

| 项目 | 链接 | 本次用到的内容 |
| --- | --- | --- |
| Legion Y700 Gen 4 macOS 移植（chenyuhao0628） | <https://github.com/chenyuhao0628/legion-y700-gen4-macos> | `TB322FC/elden` 板级补丁、`v0.15.0-elden-toolkit4.5` 工具包、预构建包、`.063` 多版本白名单提交 `ea62a2d`、安装/排障文档 |
| 上游 OnePlus Pad 2 Pro 原生 macOS（yzddmr6） | <https://github.com/yzddmr6/onepluspad-2pro-macos> | `onepluspad-2pro-macos` 上游内核/用户态基线；本次本地工作树为 `c5dee36`，再叠加主仓库的 `patches/v0.15.0-elden` |
| 常见固件与说明 | 本仓库文档 | 以项目 README、`NOTICE`、`SECURITY.md`、`docs/BUILD.md`、`docs/FAQ.md` 和工具脚本源码为准 |
| 多系统指南（v0.17.0） | 主仓库 `docs/MULTI_OS_GUIDE.zh.md`、`docs/MULTI_OS_COEXISTENCE_SPEC.md`、`docs/INSTALL.md` | 双系统的分区规划（`plan`）、`elden_multiboot.py stage`、启动菜单、`Format data` 要求与「不要接收 Android 系统更新」警告 |
| 多系统工具链 / Issue | 主仓库 `97c4a50`（Issue #16/#17） | `verify_release.py` 对 custom-GPT 元数据与 Stage 2B sparse/header 对的支持；UniXNU 菜单 Android action 的 SDAM2 写入与冷复位 |
| v1.0.2 / v1.1.0 升级（2026-12-29/31） | 主仓库 `v1.0.2-elden`（`1e3cf70`）、`v1.1.0-elden`（`4446a9a8`） | v1.0.2：机内自更新 `elden-self-update`、seed 实时校验、`EFI/DARWIN/scan/` 锚点、`elden-ota apply/apply-uefi`；v1.1.0：Pre-release、EldenCenter、纯图形机内 OTA、v1.1.0 系统底层 |
| v1.1.0 上游基线 | `yzddmr6/onepluspad-2pro-macos` `7e6ee045c7da`（1.1.0） | 配 `patches/v1.1.0-elden/`（16 个补丁）；v1.0.2 用 `4c19514f` + `patches/v1.0.0-elden/` |

> 参考上游时注意版本对不上会踩坑：本次上游主仓库 2026-12-27 00:46 UTC 的 `ea62a2d` 才加入 `.063` 的 GPU ZAP / VPU35 多版本白名单；同一个 tag `v0.15.0-elden-toolkit4.5` 的 release 资产也会被刷新，复现前务必重新核对提交与文件 SHA-256。

## 上游提到的设计来源（来自其 README 致谢）

上游 `yzddmr6/onepluspad-2pro-macos` README 列出的来源包括（原文）：

- UniXNU
- Leo Zhang 的 UniXNU-xiaomipad8pro（<https://github.com/lenzhang/UniXNU-xiaomipad8pro>）
- Droid-VM
- Mesa（Turnip）、Shad0w23333 的 Adreno830、Snapintosh、SunUEFI
- 多个 SM8750 社区移植、主线 Linux SM8750 移植 `yzddmr6/linux-sm8750`
- 完整来源与许可见上游的 `NOTICE` / `LICENSES/`；不同文件的 SPDX 标识不同（BSD-2-Clause-Patent、APSL-2.0、GPL-2.0-only、MIT 等）。

## 本仓库自身的内容

- `docs/` 的中文说明、复盘、排障记录与脱敏证据：作者自己整理；`docs/DUAL-BOOT.md` 为 Android + macOS 双系统专篇（2026-12-28，v0.17.0）。
- `scripts/build_sensor_pack.py`：调用上游 `make-sensor-pack.py` 的组合脚本（本仓库原创）。
- `scripts/coalesce_sparse.py`、`scripts/compare_firmware_bytes.py`、`scripts/sanitize_check.py`：本仓库原创 helper。
- `patches/*.patch`：对我们拿到的 `v0.15.0-elden-toolkit4.5` 脚本的**两个小本地补丁**（mformat FAT 格式化、noowners 扫描）。它们不是上游的官方补丁，上游更新后行号可能变化。
- `templates/*.xml.example`：本仓库脱敏后的 QDL XML 模板。坐标仅适用于已验证的 256 GB 布局，使用前必须自行核对；多系统 XML 由上游 `elden_multiboot.py stage` 生成，坐标必须用 `layout_summary.json` 核对。

## 如何引用这些上游

- 如果你要从零复现：按本仓库 `docs/METHOD.md` 与上游 README/Issue 逐步核对；不要只照着“成功结果”刷机。
- 如果引用本复盘：建议引用本仓库和在实施日期下的上游提交/工具包（如上所列），并说明“仅在 TB322FC 12+256 / ZUXOS 1.5.10.063 上实测；不同版本请以自己设备验证”。
- 许可：第三方仓库/固件仍受各自许可证约束，见各自仓库的 `LICENSE` / `NOTICE` / `LICENSES/`。


## 双系统专篇引用的上游源码（v0.17.0 / `97c4a50`）

- `scripts/elden_multiboot.py` 与 `scripts/multiboot/`（`gpt_planner.py`、`esp_packager.py`、`os_catalog.py`）：分区规划、GPT 生成、ESP/菜单打包、Stage 0 `boot_a` 与 XML。
- `scripts/verify_release.py`：v0.17 门禁（Pitfall #74 store sparse、Issue #17 custom-GPT sparse/header 对、`--allow-boot-a`）。
- `upstream` 的 `image/system_disk.py`（`store_image` / `store_header_image` / `empty_seed`）与 `drivers/common/ramblock/NativeRamBlock.cpp`、`drivers/soc/ufs/NativeUfs.cpp`（store 窗口与 seed 校验，`the macos partition is smaller than the store`）。
- `docs/MULTI_OS_GUIDE.zh.md`、`docs/INSTALL.md`（「不要接收 Android 的系统更新」）、`docs/MULTI_OS_COEXISTENCE_SPEC.md`。
