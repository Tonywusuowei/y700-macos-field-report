# v0.17.0 双系统 → v1.0.2 → v1.1.0：macOS 侧增量升级实测

> 2026-12-29 与 2026-12-31，在已装好的 **Android（82.39 GiB）+ macOS（128.00 GiB）双系统**上，只用 9008 写入 `macos_esp` + LUN4 `boot_a`，先后升到 **v1.0.2-elden**（正式版）与 **v1.1.0-elden**（Pre-release）。
>
> **Android 的 `sda16 userdata`、`super`、`sda1..sda15`、GPT、`macos_nvram`、macOS store 全程未写。** 本文只记录方法、命令与已验证结果，不含任何镜像/固件/私钥/序列号。

## 0. 结果

| 日期 | 版本 | BOOT.BIN（SHA-256） | boot_a（SHA-256） | 启动结果 |
| --- | --- | --- | --- | --- |
| 2026-12-29 | **v1.0.2-elden** | 139,614,644 B — `2100782bb973baf41ef708dee41a13db55491b20e27df4401660c726d393a973` | `d9cdec7e31edb52d306de4f89b1474f52a41874d7b2992b49c40d1d6d576a911`（与升级前相同） | 内核 `onepluspad-2pro-macos-1.0.0/…`，`ERHAI-STATE settled` |
| 2026-12-31 | **v1.1.0-elden**（Pre-release） | 140,638,620 B — `217a716c659e256e0430a06c3e30cbbe09e9e0c9da8dd349128547935ede6544` | `8a5c6d383f8a99f793b8c97c14eb2f094c3e936128e0fae008a7e1fe61b36bee` | 内核 `onepluspad-2pro-macos-1.1.0/…`，`ERHAI-STATE settled` |

两次写入都只有两个 program：`macos_esp`（1 GiB）与 `boot_a`（96 MiB），共 1.1 GiB，约 30 秒，`qdl exit=0`。两次启动都通过串口确认：

- `Menu installed macos android (0x6)` → 5 秒默认进 macOS
- `Data store state 2 (resumed), first LBA 27834368, 33553152 pages, seed 92b8e8a4, store seed 92b8e8a4`
- `erhai-boot-guard: exec of WindowServer at 42–43 s (the milestone)` → `ERHAI-STATE settled`（WindowServer/Dock/Finder=1）

> **v1.1.0 是 Pre-release**（上游说明尚未完成全量真机回归）。若求稳，可停在 v1.0.2 或升到 v1.0.6；本文按用户要求升了 v1.1.0。

## 1. 上游这段时间做了什么

| 版本 | 发布时间（本地） | 与双系统/升级相关的要点 |
| --- | --- | --- |
| v1.0.2-elden | 12-29 | 一键三系统/自定义分区、机内 3K 触控安装器；**仍保留 Android + macOS 双系统选项（不含 Linux）**；机内 `elden-self-update` / `elden-ota apply` 只写 ESP |
| v1.0.3-elden | 12-29 21:07 | 工具箱一键对齐；启动菜单 Android 点选无反应的修复入口；Wi-Fi 自动重连；更多触控批次 |
| v1.0.4-elden | 12-30 09:05 | 刷前安全强校验；脏分区表清理；九宫格拼音软键盘；离线语音 |
| v1.0.5-elden | 12-30 13:05 | Windows 向导修复；按分区/槽位独立清理；共享分区识别修复；多镜像更新 |
| v1.0.6-elden | 12-30 17:08 | 单槽平板安卓内核内嵌；**锁屏按电源键息屏黑屏修复**；**启动菜单丢失一键救援 + 自动回滚备份** |
| **v1.1.0-elden（Pre-release）** | 12-31 16:09 | **EldenCenter 统一控制中心**；**纯图形机内 OTA（不弹终端）**；v1.1.0 系统底层（10-bit 压缩显示、线性光夜览、旋转自适应音量键、Wi-Fi/蓝牙/电源改进）；重打 3K 触控安装器 |

main 分支在 v1.1.0 之后仍在前进（12-31 当天）：启动菜单 **记住上次系统 / 10 秒多系统倒计时 / 统一 UI 设置**；**分体双手软键盘**（split thumb typing）；DRID v2 `IDENTITY.BIN` 机内生成/保留；零命令行新手文档。

**对我们重要的一条总线**：`elden-ota apply` 只写 ESP 的 `EFI/DARWIN/BOOT.BIN` / `BOOT.PREV.BIN`，`apply-uefi` 只写 `UniXNU.efi` / `BOOTAA64.EFI` / `touch.bin`——**不碰 `boot_a`、不改 `unixnu.toml`**。所以双系统下 macOS 侧 OTA 是安全的；但 **Android 系统 OTA 仍禁止**（会写 `super`、可能重写 `boot_a`）。

## 2. 做法（以 v1.1.0 为例）

前提：现有双系统布局不变（`userdata` 5,972,392..27,570,175 / `macos_esp` 27,570,176..27,832,319 / `macos_nvram` 27,832,320..27,834,367 / `macos` 27,834,368..61,388,799，`macos_disk_size_mib=131067`）。App 的组装输入：本机 `.063` 固件、`00`/`08-prebuilt` 里的 Apple 缓存、当前 131067 MiB 的 `disk.img` 副本。

### 2.1 取出上游代码与预构建

- 主仓库按 tag 取（v1.1.0：`v1.1.0-elden`，commit `4446a9a8`）；v1.0.2：`1e3cf70`。
- 预构建 `elden-prebuilt-{boot,kernel,userland}.tar.zst` + `PREBUILT-SHA256SUMS`，用 `shasum -a 256 -c` 全过。
- v1.1.0 manifest 指定的上游 commit 是 **`7e6ee045c7da`（onepluspad-2pro-macos 1.1.0）**；打 `patches/v1.1.0-elden/` 全套 16 个补丁，再复制 `boards/elden/`。
- 直连下载极易卡住（实测 kernel 包 8 MB 十几分钟没下完）。可用国内镜像前缀（例如 `https://gh-proxy.com/` + GitHub 原始 URL）下载 Release 资产与 codeload tarball，**下载后仍按 `PREBUILT-SHA256SUMS` 校验**。

### 2.2 配置：把上游默认配置改回本机布局

上游 `config/elden_config.toml` 默认是 16+512、512GB 布局、`required_rollback_index=0`。复制一份改为：

- `device.ram_gb=12`、`storage_gb=256`
- `avb_redlines.required_rollback_index=1738713600`
- `stock_boot_sha256` / `stock_vbmeta_sha256` / `firehose_sha256` 用本机 `.063` 那组（来自我们 v0.17 的本地配置）
- `allowed_targets`：`macos_esp 27570176+262144`、`macos_nvram 27832320+2048`、`macos 27834368+33554432`

其余 profile（`gpu_touch_wifi_usb_v017_dpuflip`）沿用上游；v1.1.0 的 profile boot-args 多了 `elden-sdhc=2`、`bt_pcie_srs=2`、`bt-transport-override=3` 等。

### 2.3 生成新的 BOOT.BIN（关键）

```bash
python3 scripts/elden-assemble-macos.py \
  --prebuilt <v1.1.0 预构建目录> --upstream <patched upstream 7e6ee045> \
  --fw-dir <本机 .063 固件目录> --sensors-pack <erhai-sensors.pack> \
  --work <work> --out-release <release> \
  --config <12+256 + 128GiB 布局的 config>.toml \
  --profile gpu_touch_wifi_usb_v017_dpuflip \
  --apple-cache <apple-cache/26C62> \
  --existing-disk <131067 MiB 的 disk.img> \
  --existing-root-inventory <root-inventory.json> --trust-external-root-inventory \
  --disk-size-mib 131067
```

- **`--existing-root-inventory` 的来源**：如果之前的组装工作目录还在，用它里面的 `root-inventory.json`；**如果被清理了**，就用当前 ESP 的 `EFI/DARWIN/scan/root-inventory.json`。注意 `--existing-disk` 路径的 stat 与旧清单不一致时，组装器会报 `Root image … stat differs from …`，要加 `--trust-external-root-inventory` 才继续（本轮 v1.1.0 就遇到了）。
- 产物自检：组装器内置 `verify_release.py` → **PASS**；`BOOT.BIN` 的 `fields[2]` 第一个 `DBRDISK1` 必须是 `logical=137,433,710,592`（131067 MiB = 33,553,152 页，与 store 头一致）。**绝不能沿用旧盘尺寸的 seed。**
- 本次 v1.1.0：`BOOT.BIN` 140,638,620 B，`217a716c…`；`seed` 字段 `logical=137,433,710,592`；`UniXNU.efi` 359,936 B、`touch.bin` 253,952 B。

### 2.4 生成多系统 bundle，但只取 ESP 与 boot_a

```bash
python3 scripts/elden_multiboot.py stage --preset android-macos \
  --gpt-main <gpt_main0.bin> --grow-target android --android-gib 64 \
  --prebuilt-boot <v1.1.0 的 elden-prebuilt-boot.tar.zst> \
  --android-boot <原厂 boot_a.img> --avb-key <AOSP testkey pem> \
  --boot-bin <新 BOOT.BIN> --identity-bin <现有 ESP 的 IDENTITY.BIN> \
  --sensors-pack <erhai-sensors.pack> --touch-fw <本机触控固件> \
  --lang zh --theme picker --build-esp-fat --out-dir <bundle>
```

- 生成的 `layout_summary.json` 必须与现有布局一致。
- v1.0.2 起 `--touch-fw` 会把触控固件放进 `EFI/UniXNU/touch.bin`，`--theme picker` 使用新的 3K 选择菜单。
- **再把 `EFI/DARWIN/scan/`（`disk.json`、`root-inventory.json`、`apple.trustcache`）放回新 ESP**：v1.0.2 的机内 OTA（`elden-self-update` / `elden-ota export-scan`）要从 ESP 的 `EFI/DARWIN/scan/` 读取磁盘锚点；我们手工搭的 ESP 原来没有这三个文件。`disk.json` 必须是 `size_mib=131067` 的当前盘版本（旧的 `214406` 不行）。
- 目录里还会有 `flash_gpt0_multiboot.xml`、`flash_stage2b_multiboot.xml`、`disk.sparse`（**不要**用它们刷——那会写 GPT/NVRAM/store；也不需要）以及 `flash_multiboot_esp_boot.xml`（ESP+NVRAM+boot_a，仍含 NVRAM，也**不用**）。

### 2.5 只写两个分区的升级 XML

```xml
<?xml version="1.0" ?>
<data>
  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="esp.fat"
           label="macos_esp" num_partition_sectors="262144" physical_partition_number="0"
           sparse="false" start_sector="27570176"/>
  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="boot-elden-multiboot-signed.img"
           label="boot_a" num_partition_sectors="24576" physical_partition_number="4"
           sparse="false" start_sector="113318"/>
</data>
```

（v1.1.0 的 `boot_a` 是新 Stage 0，与 v1.0.2 的不同，所以升级时需要写入；v1.0.2 升级时 `boot_a` 恰好与 v0.17 双系统的相同。）

### 2.6 门禁与刷写

```bash
python3 scripts/verify_release.py --config <config> --profile gpu_touch_wifi_usb_v017_dpuflip \
  --boot-bin <新 BOOT.BIN> --esp-fat <bundle>/esp.fat \
  --xml <bundle>/flash_upgrade_esp_boota.xml --custom-gpt --allow-boot-a \
  --boot-a <bundle>/boot-elden-multiboot-signed.img
python3 scripts/elden_multiboot.py doctor --bundle <bundle>       # 不带 --require-user-payloads
qdl -n -s ufs <firehose> flash_upgrade_esp_boota.xml
qdl -s ufs -S <serial> <firehose> flash_upgrade_esp_boota.xml
```

- `doctor` 不带 `--require-user-payloads` 时为 `passed`（只提示缺 `disk.sparse`/`disk-header.sparse`）；带它会报 2 个错误——因为本轮 bundle 故意**没有** store sparse，不需要。
- 实测：`qdl -n` rc=0；写入 1.1 GiB / 30.1 秒 / exit=0。复位后约 16–20 秒 USB 枚举为 `erhai macOS debug`；串口见第 0 节。

## 3. 验证要点（刷后串口）

| 关键行 | v1.0.2 实测 | v1.1.0 实测 |
| --- | --- | --- |
| 内核版本 | `onepluspad-2pro-macos-1.0.0/xnu-12377.121.6` | `onepluspad-2pro-macos-1.1.0/xnu-12377.121.6` |
| store | `state 2 (resumed), 33553152 pages, seed 92b8e8a4 = store seed` | 同左 |
| 启动守卫 | `exec of WindowServer at 42 s` → `ERHAI-STATE settled` | `exec of WindowServer at 42 s` → `ERHAI-STATE settled` |
| 菜单 | `Menu installed macos android (0x6)` | 同左 |

`boot_a` 里的 Stage 0 带 AVB（`rb=1738713600`、`flags=0`、`loc=0`、`pk=2597c218aae4…`、`have_android=True`），`verify_release --boot-a` 通过。

## 4. 回滚

- v1.1.0 → v1.0.2：**同时**写回 v1.0.2 的 `esp.fat` 和 `boot-elden-multiboot-signed.img`（`d9cdec7e…`）——Stage 0 与 `BOOT.BIN` 要配套。
- 更早的 v0.17 双系统包（`BOOT.BIN` `ebb675e6…`，`boot_a` 同 `d9cdec7e…`）也保留；那种情况下只写 ESP 即可（`boot_a` 相同）。
- 不建议把 v0.15/v0.17 单系统（214406/214415 MiB seed）的 `BOOT.BIN` 用到 128 GiB 双系统——会重现 `persistent store refused: the macos partition is smaller than the store`。

## 5. 注意与边界

- **v1.1.0 是 Pre-release**：上游明确说“尚未完成全量真机回归”。本次只验证到 macOS 默认启动进桌面、双系统菜单识别和 store resumed；**Android 首次启动、菜单选 Android、`boot-switch`、6K 外接、自动旋转复测等仍未验证**。
- 升级只改 macOS 侧；Android 的数据/系统分区未动，但 **Android 系统 OTA 仍禁止**（会写 `super`、可能重写 `boot_a`）。
- macOS 之后可直接机内更新（ESP 已有 `EFI/DARWIN/scan/` 锚点）；`elden-ota` 会做 data-seed 实时校验（`DATA-SEED MISMATCH` 拒绝）。
- 不要把 `flash_stage2b_multiboot.xml` 与缺失的 store sparse 一起使用；归档时如果删了 `disk.sparse`，那个 XML 也不能再用。
- 本文哈希只列数值，不附文件。
