# 参考项目、来源与引用

> 本仓库只是 **一次 TB322FC / ZUXOS 1.5.10.063 的实机实施复盘**。真正的设备移植、内核驱动和预构建来自下列上游；请以各项目的 README、NOTICE、LICENSE 与当时最新提交为准。这里没有复制它们的源代码或二进制。

## 直接依赖 / 实施依据

| 项目 | 链接 | 本次用到的内容 |
| --- | --- | --- |
| Legion Y700 Gen 4 macOS 移植（chenyuhao0628） | <https://github.com/chenyuhao0628/legion-y700-gen4-macos> | `TB322FC/elden` 板级补丁、`v0.15.0-elden-toolkit4.5` 工具包、预构建包、`.063` 多版本白名单提交 `ea62a2d`、安装/排障文档 |
| 上游 OnePlus Pad 2 Pro 原生 macOS（yzddmr6） | <https://github.com/yzddmr6/onepluspad-2pro-macos> | `onepluspad-2pro-macos` 上游内核/用户态基线；本次本地工作树为 `c5dee36`，再叠加主仓库的 `patches/v0.15.0-elden` |
| 常见固件与说明 | 本仓库文档 | 以项目 README、`NOTICE`、`SECURITY.md`、`docs/BUILD.md`、`docs/FAQ.md` 和工具脚本源码为准 |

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

- `docs/` 的中文说明、复盘、排障记录与脱敏证据：作者自己整理。
- `scripts/build_sensor_pack.py`：调用上游 `make-sensor-pack.py` 的组合脚本（本仓库原创）。
- `scripts/coalesce_sparse.py`、`scripts/compare_firmware_bytes.py`、`scripts/sanitize_check.py`：本仓库原创 helper。
- `patches/*.patch`：对我们拿到的 `v0.15.0-elden-toolkit4.5` 脚本的**两个小本地补丁**（mformat FAT 格式化、noowners 扫描）。它们不是上游的官方补丁，上游更新后行号可能变化。
- `templates/*.xml.example`：本仓库脱敏后的 QDL XML 模板。坐标仅适用于已验证的 256 GB 布局，使用前必须自行核对。

## 如何引用这些上游

- 如果你要从零复现：按本仓库 `docs/METHOD.md` 与上游 README/Issue 逐步核对；不要只照着“成功结果”刷机。
- 如果引用本复盘：建议引用本仓库和在实施日期下的上游提交/工具包（如上所列），并说明“仅在 TB322FC 12+256 / ZUXOS 1.5.10.063 上实测；不同版本请以自己设备验证”。
- 许可：第三方仓库/固件仍受各自许可证约束，见各自仓库的 `LICENSE` / `NOTICE` / `LICENSES/`。
