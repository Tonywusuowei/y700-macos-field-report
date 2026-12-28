# Legion Y700 Gen 4（TB322FC）原生 macOS 实机实施复盘

> 锁定的 bootloader、ZUXOS 1.5.10.063（Android 16）实机，从 UEFI 引导到进入 macOS 桌面 —— 方法、踩坑与验证记录。
>
> **本项目只包含方法文档与隐私检查脚本，不包含任何 Apple、Lenovo、Qualcomm 专有二进制，也不包含任何私钥、序列号或设备镜像。**

## 结果一览

| 项目 | 结果 |
| --- | --- |
| 机型 | Lenovo Legion Y700 Gen 4，TB322FC / `elden`，12 GB + 256 GB |
| 起始系统 | ZUXOS 1.5.10.063（Android 16），`.063` 混合 OTA 槽；BL 锁定，green 状态 |
| 构建路线 | 上游 `v0.15.0` 预构建路线 A（`gpu_touch_wifi_usb_s4b6b_dpuflip` profile） |
| 首次成功进入桌面 | 2026-12-27 |
| 自动旋转 / 自动亮度 | 已修复并实测生效（详见 [docs/METHOD.md](docs/METHOD.md) 第 8 节） |
| 写入范围 | LUN4 `boot_a`；LUN0 新 GPT 的主/备表，以及 `macos_esp` / `macos_nvram` / `macos`（sda17–sda19） |
| 禁止写入区 | LUN0 `sda1..sda15`（LBA 6..5,972,391）从未写入 |
| 证明 | 内核日志 `self-contained store ... seed is not read`、`Data store state 2 ... direct 1`、`WindowServer=1 loginwindow=1 Dock=1 Finder=1`、`ERHAI-STATE settled` |

> **免责声明**：这是一次特定机型/版本/布局的实机记录，不是万能刷机教程。刷机有变砖与丢数据风险；照着做前请自行完整备份并核对每个分区坐标。作者不对任何设备损坏负责。

## 复现这个结果需要的两个仓库

- 设备移植与预构建：<https://github.com/chenyuhao0628/legion-y700-gen4-macos>
  - `.063` GPU ZAP / VPU35 多版本白名单提交：`ea62a2d9c91004cac8e08b8443a148c7dd7c91f6`
  - 工具包 tag：`v0.15.0-elden-toolkit4.5`
- 上游内核/用户态来源：`yzddmr6/onepluspad-2pro-macos`（本地工作树版本 `c5dee36`，再叠加主仓库 `patches/v0.15.0-elden`）

本复盘基于上述日期时的仓库状态；上游更新很快，复现前请重新核对 README、Issue 与 release 资产。

## 实机截图

### macOS 桌面（3040×1904）

![进入 macOS 后的桌面](docs/images/screenshot-02-desktop.png)

### 显示器设置（内建屏缩放、自动亮度、165Hz、旋转；2K 外接输出）

<img src="docs/images/screenshot-01-display-settings.png" width="560" alt="显示器设置页">

### 关于本机（序列号已打码 `[serial redacted]`）

<img src="docs/images/screenshot-03-about-mac-serial-redacted.jpg" width="560" alt="关于本机，序列号已遮盖">

更多说明见 [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md)。

## 文档导航

1. [实机实施方法](docs/METHOD.md) — 从备份、准备、Stage 2A、Stage 2B 到进桌面的完整顺序
2. [问题与根因复盘](docs/TROUBLESHOOTING.md) — 每个实际遇到的失败、定位证据和修复方法
3. [校验命令与脱敏清单](docs/VERIFICATION.md) — 关键门禁、只读回读和隐私检查
4. [脱敏实测证据](docs/EVIDENCE.md) — 启动/store/自动旋转/GPU 的关键日志摘录
5. [自动旋转与自动亮度：传感器包修复方法](docs/SENSORS.md) — 单独成篇：输入、生成脚本、ESP 更新、验证与边界
6. [参考项目与来源](docs/REFERENCES.md) — 本复盘依赖的上游、设计来源与许可说明
7. [注意事项与已知限制](docs/NOTES.md) — 禁区、版本限制、外接显示/传感器边界、隐私与许可
8. [工具与软件环境清单](docs/TOOLS.md) — macOS/qdl/mtools/Python 版本、上游脚本和本仓库脚本、最小工具顺序
9. [v0.17.0 升级实测](docs/UPGRADE-v0.17.md) — 从手工 v0.15 升级：只写 ESP、只写 boot_a、读回一致、进入桌面与回滚

## 流程速览（只给方向，刷机前务必读上面的方法文档）

1. **不要碰 LUN0 `sda1..sda15`**。不要写 `LUN0` 保护分区、不要试图解锁 BL、不要降级。
2. 先做 9008 只读备份：当前 slot 的 `boot_a`、`vbmeta_a`、`dtbo_a`、主/备 GPT，至少要有主 GPT 和 `boot_a`。
3. 用与应用日期匹配的工具包 + 上游树 + **从本机 `vendor_a`/`modem_a` 提取的固件**，生成并校验新的 `BOOT.BIN`（内嵌 `.063` 与 `.096` 白名单）。
4. **Stage 2A**：只写 LUN4 `boot_a`，开机应看到 UEFI 文本 `No macos_esp partition with the EFI system type` 并停留约 30 秒。
5. **Stage 2B**：写新的 GPT 主/备表，再写 `macos_esp`、`macos_nvram`、`macos`（**必须是持久 store 格式**）和 `boot_a`。
6. 进桌面后先验证，不要立刻做 macOS 系统更新。
7. 若自动旋转/自动亮度不工作，通常是 ESP 缺少 `erhai-sensors.pack`：见 [docs/METHOD.md](docs/METHOD.md) 第 8 节。

## 最关键的教训

> **新版内核的 `macos` 分区不是普通的 APFS `disk.img`。**
>
> `data-persist=2` 的 `NativeRamBlock` 要求 `macos` 分区是 **NativeUfs / PersistOverlay 的持久 store**：开头是 `SHNGDATA` 头块，接着是 bitmap，再是数据页。把普通 `disk.img` 按原始字节写进 `macos` 分区，内核会挂不到根卷，图形界面表现为**进度条一直不动**。
>
> 并且 **BOOT.BIN 的空 seed 逻辑盘大小必须和 store 页数完全一致**。256 GB 布局里：
> - 最大能放进 `macos` 分区（54,892,115 个 4 KiB 块）的系统盘 = **214,415 MiB**（`store_pages()` 向上取整后）
> - macOS 的 `diskutil apfs resizeContainer` 对 7–8 MiB 的缩容报 `-69742 ... too small`；我们实际成功使用了 **214,406 MiB**（16.98 MiB 缩容），store 仍完全放得下（`window = 54,889,613 <= 54,892,115`）
>
> 修复要点见 [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) 的 “进度条卡住”。
>
> 另一个独立的坑：**自动旋转不生效是 ESP 缺少 `erhai-sensors.pack`**，不是旋转守护进程或显示驱动问题；补上本机 ROM 配置生成的 pack 后，加速度计数据恢复、旋转和触摸跟随正常。


## 一起开源的具体内容（已放入本仓库）

| 内容 | 位置 | 说明 |
| --- | --- | --- |
| 完整方法 / 故障复盘 | `docs/` | 含首次进入 macOS 与自动旋转修复的实测步骤 |
| macOS 工具链本地补丁 | `patches/prepare_stage2b-mformat-darwin.patch` | 只用 `mformat` 处理普通 FAT32 镜像；上游原包未改 |
| 非 root 扫描补丁 | `patches/elden-assemble-macos-noowners.patch` | `mount_apfs` 加 `noowners`，可扫描 root-owned `.fseventsd` |
| 固件字节对比 helper | `scripts/compare_firmware_bytes.py` | 只读比较两份本机提取的固件；不含任何固件 |
| 传感器包构建 helper | `scripts/build_sensor_pack.py` | 从本机 vendor_a 提取配置并调用上游生成器；输出产物不入库 |
| Android sparse 合并 helper | `scripts/coalesce_sparse.py` | 把 10 万+ 个 4 KiB RAW 块合并为 86 个大块；已用 StoreImage 抽页验证，并清理临时大文件 |
| 发布前隐私扫描 | `scripts/sanitize_check.py` | 启发式检查；不能替代人工复核 |
| QDL XML 模板 | `templates/` | 坐标只适用本机已核验的 256GB 布局，使用前必须自己核对 |

**为什么不能分享构建二进制**

`BOOT.BIN` / raw boot / 签名 `boot_a` 含 Apple 内核集合与厂商驱动代码；`disk.img`/`disk.sparse`/`esp.fat` 含 macOS 系统文件；本机固件（`.mbn/.elf/.bin`）、`erhai-sensors.pack` 与 `persist` 校准也受版权或设备隐私限制。上游仓库也明确不分发这些内容。因此这里只分享**方法、脚本、补丁和脱敏模板**，不提供可直接刷机的镜像包。想复现请按 `docs/METHOD.md` 用你自己的原厂备份和各仓库公开资产重新生成。

**可以安全分享的数值**：上面 docs 里的公开 AOSP testkey 公钥 SHA-1、rollback_index 等固定值，以及最终构建产物的 SHA-256（不附文件）。

## 本仓库不包含什么

- 不包含 `BOOT.BIN`、`boot_a` 签名镜像、`disk.img`、`disk.sparse`、`esp.fat`、固件 `.mbn/.elf/.bin`；
- 不包含 `testkey_rsa4096.pem` 私钥；
- 不包含设备序列号、UUID、MAC、ECID 或任何可识别设备的标识；
- 不包含正在被验证的二进制哈希清单（这类清单属于构建现场证据，随固件/版本变化，不放进公开源码）。

## License

文档内容以 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布；`scripts/sanitize_check.py` 为 MIT。第三方仓库、固件与工具仍受其各自许可证约束。
