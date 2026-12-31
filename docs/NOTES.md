# 注意事项与已知限制（TB322FC / v0.15.0 → v0.17.0 → 双系统）

> 从本次实机过程和上游文档整理出的“别再踩的坑”。部分内容来自上游 `FAQ.md` / `ARCHITECTURE.md` / 工具包文档；属于当时版本（v0.15.0 系列）的记录，更新后以新文档为准。
>
> **2026-12-31 更新**：设备已从 v0.17.0 双系统通过 9008 依次升级到 **v1.0.2（12-29）** 与 **v1.1.0-elden（Pre-release，12-31）**，仍为 **Android（82.39 GiB）+ macOS（128 GiB）双系统**；升级只写 `macos_esp`+`boot_a`。v1.0.2+ 的 macOS 机内 OTA 只写 ESP（不碰 `boot_a`），但需 ESP 里有 `EFI/DARWIN/scan/`。
>
> **2026-12-28 更新**：设备随后升级到 v0.17.0，并重划为 **Android（82.39 GiB userdata）+ macOS（128 GiB）双系统**。双系统的构建、刷机与注意点以 [DUAL-BOOT.md](DUAL-BOOT.md) 与根目录 README 为准；本页第 4/5 节中“纯 macOS / 单系统”的描述是 v0.15 当时状态。

## 1. 型号、版本与范围

- 本次只验证 **Lenovo Legion Y700 Gen 4 / TB322FC / elden，12 GB + 256 GB，ZUXOS 1.5.10.063（Android 16）**。
- 上游支持矩阵里没有 8 GB 版本；别的 SM8750 设备不是改几个参数就能用。
- 其他 ZUXOS/其他批次（例如 `.096 ST_260201`）的固件指纹、分区布局、锁状态可能不同；不要照抄固件或 GPT。
- 工具包和预构建 release 资产会被刷新（同一个 tag 也可能变）；`shasum -c` 和重新核对提交号/时间很重要。

## 2. 禁区与写入边界（最重要）

- **绝不写 LUN0 的 `sda1..sda15`**（LBA 6..5,972,391，含 proinfo、lenovolock、super、modem 元数据等）。Stage 2B 的 GPT 只写 LBA 0..5 和备份 GPT。
- 不修改/解锁 `abl_a`、不绕 AVB、不手改 `verify_release.py` 或白名单门禁。门禁失败就停。
- 不要在 Stage 2A 的 UEFI 文本 `No macos_esp partition with the EFI system type` 出现前进入 Stage 2B。
- 每步写入都用 `-R` 留在 Firehose 做回读；**回读一致**才重启。
- 原厂备份是救命稻草：至少保留 GPT 主表、当前 slot `boot_a`、`vbmeta_a`、`dtbo_a` 的完整备份；本次备份放在本机、不上传公开仓库。
- EDL 读不出电量，先确保电量充足并接电。

## 3. 构建相关的注意点

- 本机 `vendor_a`/`modem_a` 提取的固件必须用；`.063` 和 `.073` 只有 GPU/VPU/触控不同（见 `scripts/firmware-byte-diff-063-vs-073.txt` 的方法：比较字节，不宣称签名）。
- 旧预构建曾混入 OnePlus `erhai` 的 ramoops 地址（Pitfall #71）；只用修复后的预构建，raw boot 必须 GKI v4、无内置 DTB，DTB/shim 不含 `0xAFFFA0000`。
- 两个本地工具链补丁（非 root `noowners` 挂载、macOS 上优先 `mformat`）是本机 workaround；不要改上游门禁。
- 比较/替换分区镜像前一定核对字节大小、哈希和 GPT 坐标；`disk.img` 是 214406 MiB（不是 214422 MiB）才是本次可工作配置。`BOOT.BIN` 的 empty seed 大小、store header 的 pages、disk.img 大小必须一致。
- `diskutil apfs resizeContainer` 对 7-8 MiB 小缩容会报 `-69742 ... too small`；本次成功用 16.98 MiB 缩到 214406 MiB。修改 GPT 的 `first/last usable`、`current/alternate LBA` 字段位置不能写错（否则 macOS 不识别分区）。修正后必须 `diskutil verifyVolume` / `fsck_apfs` 检查全部卷。

## 4. 运行与升级限制（上游 v0.15.0 记录）

- **系统在线更新不可用**；换 macOS 版本需用上游的 `tools/install update`，不能直接点系统更新。
- 无 Apple 安全芯片：依赖 Secure Enclave 的 iCloud 高级数据保护、FileVault、带生物识别的密钥创建不可用；App Store/基础 iCloud 可用。
- x86 应用不可用（只有 arm64）。
- 睡眠只能用电源键唤醒；定时唤醒还不支持。
- 部分 USB-C 扩展坞或有线键鼠可能触发硬件复位（上游 issue #13）；调试/供电时连接长边口。
- Time Machine 未见完整恢复验证记录：重要数据先备份。
- 安装/设置后不要急着升级 macOS 或更换内核；先确认现有版本可复现的稳定状态。

## 5. 自动旋转 / 自动亮度 / 外接显示的边界

- **自动旋转**：ESP 的 `EFI/DARWIN/erhai-sensors.pack` 必须存在；我们只用本机 `.063` 的 `vendor_a` ROM 配置生成 pack（468,758 B），不含 persist 校准 / soc0 / ODM。若后续想补全，需从 9008 读取本机 `persist`（LUN0 81800..89991）与 `soc0` 再生成完整包；这些是单机校准数据，不能公开或给其它设备用。
- **自动亮度**：本次只验证到 `light: first sample lux=...` 有环境光数据（自动亮度的上游数据源恢复），**未做**遮挡/强光→亮度闭环实测；不要把它当作已全面验收。
- **外接显示器**：本机 v0.15.0-elden 的 DP 驱动（`elden-dp=1`, `elden-dp-mode=6`）实测 **2K（2560×1440@60）可用**；6K 显示器 Kuycon G32P（6144×3456@60，需要 DSC）**不能输出**——当前驱动模式筛选上限为 2560×2160、RGB8，无 DSC；HDMI 1.4 TMDS 转接器还要求像素时钟 ≤297 MHz。外接屏仅长边 USB-C 口支持 DP Alt‑Mode，短边口只有 USB 2.0。上游 FAQ 将完整外接显示列为未支持/计划中。
- 这些 DP/传感器/显示修复都不改变 GPT 或 macos 系统盘（ESP-only 写入只写 sda17）。

## 5.1 双系统补充（2026-12-28）

- **磁盘布局**：`sda16 userdata` 82.39 GiB、`sda17 macos_esp` 1 GiB、`sda18 macos_nvram` 8 MiB、`sda19 macos` 128.00 GiB（`macos_disk_size_mib=131067`）；`sda1..sda15` 仍不动。
- **`BOOT.BIN` 必须与 macOS 分区尺寸匹配**：双系统下 macOS 缩到 128 GiB 后，必须用官方组装器按 `--disk-size-mib 131067` 重新生成（seed=`137,433,710,592` B = 33,553,152 页）。沿用单系统的 `BOOT.BIN`（seed 按 214,406 MiB）会导致 `persistent store refused: the macos partition is smaller than the store` → 卡进度条 → 300 秒重启。
- **不要接受 Android 系统 OTA**（ColorOS/ZUXOS 更新）：会写 A 槽 `super`、后续更新还可能改写 `boot_a`，Android 菜单会坏或消失；不要升级到 ColorOS 17（可能进不了 fastboot）。
- **macOS 侧 OTA 安全**（`elden-ota` 只改 ESP 的 `BOOT.BIN`/`BOOT.PREV.BIN`，不碰 `boot_a`、不动 `unixnu.toml`）；但不要用单系统 `flash_esp.sh` 整盘覆盖 ESP，也不要写单系统 `boot_a`。
- **首次进 Android 前**需在 Android Recovery 做一次 `Format data / Wipe userdata`（`userdata` 尺寸变了，FBE 尾元数据要重新对齐）。
- **v1.1.0 是 Pre-release**：内核/预构建已装并进桌面，但上游声明未完成全量真机回归；EldenCenter、图形机内 OTA 等新特性未在本机逐项验证。
- **v1.0.2+ 的 macOS 机内 OTA**（`elden-self-update`/`elden-ota apply`）只写 ESP 的 `BOOT.BIN`/`BOOT.PREV.BIN`（`apply-uefi` 只写 UniXNU/touch/BOOTAA64），不碰 `boot_a`/`unixnu.toml`，并有 data-seed 校验；需 ESP 的 `EFI/DARWIN/scan/` 锚点（已放入）。
- 双系统下 **Android 首次启动、菜单选 Android、`boot-switch` 切换、6K 外接/自动旋转复测** 尚未实测；macOS 默认进桌面已验证（`ERHAI-STATE settled`）。
- 启动后约 4–5 分钟 USB 调试口断开是 macOS s2idle 的正常行为，不是复位。

## 6. 默认账户与网路/调试

- 未传 `--recipe` 时默认账户 `erhai` / 密码 `yzddmr6`，自动登录；上线后应 `passwd` 改掉。不要把这个默认密码沿用。
- DBG1 是内核 console（115200 8N1）；DBG3 需要用户态 shell（默认不运行）。不要用 DBG1 的 `reset`/`poke`/`panic` 做普通诊断。
- 主机与平板的 USB NCM 接口是链路本地 `169.254.x.x`（对端 MAC 固定 locally-administered）；SSH/VNC 默认未开。不要把这些链路绑定信息写进公开仓库。
- 用户态 `sm8750-usb-shell` 等 debug 功能需要 `--development` 镜像，生产/常规镜像默认关闭。

## 7. 开源与隐私

- **不要上传**：BOOT.BIN、签名 boot_a、boot-elden-esp-raw.img、disk.img/disk.sparse/disk-header.sparse、esp.fat、macos_nvram.img、project.img、固件 .mbn/.elf/.bin、原始 vendor_a.ext4、erhai-sensors.pack（含本机校准）、persist 镜像、vbmeta/vbmeta_system、AVB 私钥、任何 `api_key`/token、设备序列号/UUID/MAC/ECID。
- 发布的截图需遮挡“关于本机”的序列号（本次已用白块标注 `[serial redacted]`），并人工检查是否还有 Apple ID、用户名、Wi‑Fi SSID 等。
- 使用 `scripts/sanitize_check.py` 做提交前扫描；它只是启发式检查，不保证零泄漏。
- 第三方代码/固件受各自许可证约束；上游 FAQ 也明确：含 Apple 文件的组装结果、链接了 GPL/APSL 的内核集合 **不能再分发**。本仓库只放方法和我们自己的脚本，不放可刷镜像。
- Git 仓库历史里一旦提交敏感内容就难以撤回；发布前清点 `git ls-files`，检查 `.gitignore`（本仓库 `.gitignore` 已屏蔽镜像/固件/私钥扩展名）。
