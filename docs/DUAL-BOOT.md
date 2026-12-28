# Android + macOS 双系统：构建、刷机与踩坑（TB322FC / 256 GB / v0.17.0）

> 2026-12-28 在已解锁的 v0.17.0 单系统上，用手工 9008 把磁盘重划为 **Android（ZUXOS）+ macOS 27.3 双系统**，并首次成功进入 macOS 桌面。
> 本文只写方法、命令和日志结论，**不包含任何镜像、固件、私钥、序列号或设备标识**。

## 0. 结果速览

| 分区 | LBA（4 KiB 扇区） | 大小 | 说明 |
| --- | --- | --- | --- |
| `sda1..sda15` | 6..5,972,391 | 23.4 GiB | 原厂保护分区，**全程未写** |
| `sda16 userdata`（Android） | 5,972,392..27,570,175 | **82.39 GiB** | 其余空间全部给 Android |
| `sda17 macos_esp` | 27,570,176..27,832,319 | 1 GiB | FAT32，v0.17 `BOOT.BIN` + `UniXNU.efi` + 菜单 |
| `sda18 macos_nvram` | 27,832,320..27,834,367 | 8 MiB | 全零镜像 |
| `sda19 macos` | 27,834,368..61,388,799 | **128.00 GiB** | `macos_disk_size_mib = 131067`，SHNGDATA store |

- 规划参数：`--preset android-macos --grow-target android`（macOS 采用推荐值 128 GiB，剩余全部给 Android）。
- 多系统 `boot_a`（LUN4 start_sector 113318，96 MiB）：Stage 0 内嵌原厂 `.063` Android GKI 内核 + UEFI→macOS 路径；AVB rollback index `1738713600`。
- ESP 菜单：`unixnu.toml` 为 `default = "macos"`、`timeout = 5`，条目有 macOS、Android、Restart、Power off、Fastboot。
- **实机结果**：两次写入均 `qdl exit=0`。第二次（正确 seed）后：
  - `Menu installed macos android (0x6)`
  - `NativeRamBlock: Data store state 2 (resumed), header 0, first LBA 27834368, 33553152 pages, direct 1, seed 92b8e8a4, store seed 92b8e8a4, flags 5, generation 1, present 4284397`
  - `erhai-boot-guard: exec of WindowServer at 43 s (the milestone)`
  - `ERHAI-STATE ... WindowServer=1 loginwindow=1 Dock=1 Finder=1 SystemUIServer=1 ... console_user=501` → `ERHAI-STATE settled`
- 启动约 4–5 分钟后 USB 调试口消失：是 macOS s2idle 的预期行为（`Sm8750Dwc3: system sleep: ... disconnect before freeze`），不是复位或 panic。

> **边界**：以上只验证了「菜单加载 + 默认进 macOS 桌面」。**Android 侧首次启动与来回切换尚未实测**；首次进 Android 前需要在 Android Recovery 做一次 `Format data / Wipe userdata`（`userdata` 尺寸已变，FBE 尾元数据要重新对齐）。详见第 5 节。

## 1. 为什么不能直接照单系统流程

v0.17 上游已经支持多系统，但单系统装机（`prepare_stage2b.py` + `flash_esp.sh`）有两个隐藏前提，双系统必须改：

1. **`BOOT.BIN` 的 seed 按旧盘尺寸生成。** 第一次我们直接复用了 v0.17 单系统构建的 `BOOT.BIN`（它的空 seed 对应 214,406 MiB 系统盘 = 54,887,936 页），而新 `macos` 分区只有 128 GiB（33,554,432 个扇区）。内核报：

   ```
   NativeRamBlock: persistent store refused: the macos partition is smaller than the store
   NativeRamBlock: Data store state 4 (failed), header 9, first LBA 0, 54887936 pages
   rootvnode is not set
   ```

   根卷挂不上 → 进度条卡住 → `erhai-boot-guard` 在 300 秒后复位重启。**必须用新尺寸重新跑一次组装器，让 seed 自动匹配。**

2. **ESP 菜单与 `boot_a` 是单系统的。** 单系统的 `esp.fat` 没有 Android 条目；单系统 `boot_a` 没有 Stage 0。多系统必须用 `elden_multiboot.py stage` 重新生成 ESP、`boot_a`、GPT 与 XML。

## 2. 构建流程（本次实际执行）

以下相对路径均指上游主仓库 `chenyuhao0628/legion-y700-gen4-macos`（`97c4a50`，v0.17.0 工具链）与上游 `yzddmr6/onepluspad-2pro-macos`（`8ba1bac`，v0.17.0 + `patches/v0.17.0-elden`）。命令在 macOS 上执行。

### 2.0 准备

- 10 个本机 `.063` 固件文件（`fw-root`）、v0.17.0 预构建三件套、`apple-cache/26C62`、当前有效的 AOSP testkey 私钥（仅本地用）。
- 原始 GPT 主表（本机 9008 只读备份的 `gpt_main0.bin`）。
- `tools/` 全部可用；Python 3.13 + cryptography；`mtools`、`hdiutil`、`diskutil`。

### 2.1 把 macOS 系统盘缩到 128 GiB 分区能容纳的大小

`macos` 分区 128 GiB = 33,554,432 扇区；扣除 store 的 1 个 header 块 + 1024 个 bitmap 块后，最大 MiB 对齐的系统盘是 **131,067 MiB**（`layout_summary.json` 里的 `macos_disk_size_mib`；实际 store 页数 33,553,152）。做法：

```bash
# 1) 在现有可启动的 disk.img 副本上缩容（不要在唯一副本上做）
cp disk.img disk-131067.img
hdiutil attach -nomount disk-131067.img
# 找到 APFS 容器后面，缩到主分区大小减去 1 GiB ISC：
diskutil apfs resizeContainer /dev/diskN 136357871616   # 131067 MiB - 1024 MiB
hdiutil detach /dev/diskN

# 2) 截断到 131067 MiB，并修正内层 GPT（total_sectors = 131067*2048，备份 GPT 在最后 33 个扇区）
#    这一步是纯结构修正：保护 MBR 的 0xEE 大小字段、主/备 GPT header 的 current/backup/usable LBA、
#    entries 位置与 CRC32；随后 hdiutil attach -readonly + diskutil verifyVolume 两卷均通过。
```

本次验证：`diskutil verifyVolume` 对 System 与 Data 卷均 `Finished file system verification`。

> 不要直接把 `--disk-size-mib` 填成分区整 MiB（131072）：store 的 header+bitmap 放不下（Pitfall #74）。必须用规划输出的 `macos_disk_size_mib`。

### 2.2 用官方组装器按新尺寸重新生成 BOOT.BIN

```bash
python3 scripts/elden-assemble-macos.py \
  --prebuilt <prebuilt-dir> --upstream <patched-upstream-v0.17.0> \
  --fw-dir <fw-root> --sensors-pack <erhai-sensors.pack> \
  --work <work-dir> --out-release <out-dir> \
  --config <elden_config v0.17 .063>.toml \
  --profile gpu_touch_wifi_usb_v017_dpuflip \
  --apple-cache <apple-cache-26C62> \
  --existing-disk <disk-131067.img> \
  --existing-root-inventory <old root-inventory.json> \
  --trust-external-root-inventory \
  --disk-size-mib 131067
```

要点：

- **`--existing-disk`**：不重新造系统盘，但会用 `disk_img.stat().st_size` 重新生成空 seed（`DBRDISK1 logical=137,433,710,592`）。改完盘大小后**必须**重跑这一步。
- **`--existing-root-inventory` + `--trust-external-root-inventory`**：复用已签名的系统卷 Mach-O 清单；先只改盘 stat 绑定并重新扫描 project image / 重算 trust cache。不用 `--trust-external-root-inventory` 时，如果直接让组装器全量重扫 Data 卷，会因不可读的用户文件（例如 `/usr/bin/sudo`）而 `Permission denied` 退出。这是官方 `update` 路径同款做法（保留旧清单、绑定新盘）。
- 结束后确认 `BOOT.BIN` 的 seed：`tools/boot-build-kc.py` 的字段布局是 `1040 + kc + adt` 处开始 `fields[2]`；第一个 `DBRDISK1` 头应为：
  `magic=DBRDISK1, version=1, page=4096, logical=137433710592, extents=0`。
- 本次产物：`BOOT.BIN` 138,611,256 B，SHA-256 `ebb675e6bd4eeea5c85ade550a66b317cd3bb15f58766836352613d6ec7810be`；组装器内置 `verify_release.py` 为 **PASS**。

> 曾试过只改 seed 的 8 字节逻辑长度（3 个字节不同），`verify_release` 也能过，但那只改了 seed 字段，project image / trust cache 仍是旧组装产物。重刷时我们选的是**完整重跑组装器**，不依赖手改字节。

### 2.3 生成 SHNGDATA store

用上游 `image/system_disk.py`（从 patched 上游树导入）：

```python
import system_disk as s
part = (61388799 - 27834368 + 1) * 4096        # 新 macos 分区字节数
pages, present, digest = s.store_image(
    "disk-131067.img", "store/disk.sparse", part)  # 普通 Android sparse，全零头块
s.store_header_image("store/disk-header.sparse", part, pages, present)
```

本次结果：`pages=33553152, present=4284397`，`1 + 1024 + 33553152 = 33554177 <= 33554432`。

### 2.4 以 16 MiB RAW chunk 上限重新合并 sparse

```bash
python3 scripts/prepare_stage2b.py ...        # 上游校验要求用它的规则或等价脚本
# 我们的等价 helper（公开在 scripts/coalesce_sparse.py）：
python3 scripts/coalesce_sparse.py store/disk.sparse store/disk.sparse.coalesced-16m \
  --gap-mib 1 --max-raw-mib 16
```

新版 `verify_release.py`（main `97c4a50`，Pitfall #74）会拒绝 **>64 MiB 的 RAW chunk**（qdl 对超大 RAW 块可能写坏），并要求 sparse 的 target 扇区数与新布局一致。旧的 256 MiB 块会被拦下。

### 2.5 生成多系统 bundle

```bash
python3 scripts/elden_multiboot.py stage --preset android-macos \
  --gpt-main <stock gpt_main0.bin> \
  --grow-target android --android-gib 64 \
  --prebuilt-boot <elden-prebuilt-boot.tar.zst> \
  --android-boot <stock boot_a.img> \
  --avb-key <AOSP testkey_rsa4096.pem> \
  --boot-bin <新 BOOT.BIN> --identity-bin <旧 ESP 的 IDENTITY.BIN> \
  --sensors-pack <erhai-sensors.pack> --lang zh \
  --build-esp-fat --out-dir <bundle>
```

然后放入 `bundle/disk.sparse`（16 MiB 合并版）与 `bundle/disk-header.sparse`。`stage` 输出：GPT 主/备表、`boot-elden-multiboot-signed.img`（Stage 0 + Android 内核）、`esp.fat`（带 Android 菜单）、`macos_nvram.img`、`flash_gpt0_multiboot.xml`、`flash_stage2b_multiboot.xml`、`layout_summary.json`。

### 2.6 把配置里的 allowed_targets 改到新布局

`verify_release.py` 的 XML 检查会用配置文件里的 `[partitions.allowed_targets.*]` 对照新 LBA 与扇区数（本机 4 KiB 扇区）：

```toml
[partitions.allowed_targets.macos_esp]
lun = 0
start_sector = 27570176
num_sectors = 262144

[partitions.allowed_targets.macos_nvram]
lun = 0
start_sector = 27832320
num_sectors = 2048

[partitions.allowed_targets.macos]
lun = 0
start_sector = 27834368
num_sectors = 33554432
```

### 2.7 门禁

```bash
TOOLKIT_MAIN=<主仓库 checkout 97c4a50>   # 注意：工具包 5.5 自带的旧 verify_release 会误报多系统 XML，请用主仓库新版

# 1) doctor（Stage 0 / Android / GPT / ESP 菜单）
python3 $TOOLKIT_MAIN/scripts/elden_multiboot.py doctor --bundle <bundle> --require-user-payloads

# 2) 完整 verify：custom GPT + 多系统 boot_a + 16 MiB sparse 对
python3 $TOOLKIT_MAIN/scripts/verify_release.py \
  --config <新布局 config>.toml --profile gpu_touch_wifi_usb_v017_dpuflip \
  --boot-bin <新 BOOT.BIN> --esp-fat <bundle>/esp.fat \
  --xml <bundle>/flash_stage2b_multiboot.xml \
  --custom-gpt --allow-boot-a --boot-a <bundle>/boot-elden-multiboot-signed.img \
  --disk-sparse <bundle>/disk.sparse --disk-header-sparse <bundle>/disk-header.sparse

# 3) 只含 GPT 的 XML
python3 $TOOLKIT_MAIN/scripts/verify_release.py --config <config>.toml \
  --xml <bundle>/flash_gpt0_multiboot.xml --custom-gpt

# 4) qdl 空跑（两个 XML 一起）
cd <bundle>
qdl -n -s ufs <firehose.melf> flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml
```

本次：doctor 0 errors / 0 warnings；完整 verify PASS；GPT-only PASS；`qdl -n` rc=0。

## 3. 刷机

### 3.1 进入 9008

关机后按住音量加，插长边 USB-C，`qdl list` 看到 `05c6:9008 <serial>`。**不要用 qdl 的 `-R`**（写完默认自动 reset）。

### 3.2 一次会话写完

```bash
cd <bundle>
qdl -s ufs -S <serial> <xbl_s_devprg_ns.melf> \
  flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml
```

- 作用：GPT 主/备表（LBA 0..5 + 备份）→ `macos_esp` 1 GiB → `macos_nvram` 8 MiB → `macos` store sparse（17.9 GiB 写入量）→ LUN4 `boot_a` 96 MiB。
- **不写** `sda1..sda15`，**不写** `super`（Android 系统保留）。
- 本次实测：17.9 GiB / 1093 块 / **9 分 40 秒**，速度约 31.5 MiB/s，`exit=0`，写完自动复位。
- 复位后 `qdl list` 可能短暂出现一次 `failed to read iProduct descriptor: Operation timed out`，属 qdl 复位后的瞬态；随后 USB 枚举为 `erhai macOS debug`。

### 3.3 刷后验证（串口）

主机连上 `ERHAIDBG` 的内核 console（115200 8N1）后，抓启动日志确认：

| 关键行 | 含义 |
| --- | --- |
| `Menu installed macos android (0x6)` | UniXNU 菜单识别到两个系统 |
| `Data store state 2 (resumed)`、`seed ... = store seed ...` | 新 seed 与 store 匹配且已恢复，**不是** `state 4 (failed)` |
| `erhai-boot-guard: exec of WindowServer at 43 s (the milestone)` | 300 秒启动守卫通过 |
| `ERHAI-STATE ... WindowServer=1 loginwindow=1 Dock=1 Finder=1` → `ERHAI-STATE settled` | 已进桌面 |

首次（错误 seed）与第二次（正确 seed）的完整串口日志已归档在本地 bundle 目录，摘要见第 5 节与 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)。

## 4. 首次失败与修复时间线

1. **第一次刷写**（同一命令、同样布局）`qdl exit=0`；菜单能加载并默认进入 macOS 的 BOOT.BIN，但屏幕进度条卡住，约 300 秒后重启。
2. 串口证据：`persistent store refused: the macos partition is smaller than the store`、`Data store state 4 (failed) ... 54887936 pages`、`rootvnode is not set`。
3. **根因**：复用了 v0.17 单系统构建的 `BOOT.BIN`，其空 seed 仍然声明旧 214,406 MiB 盘（54,887,936 页）。内核按 seed 算出 store 需要的窗口：`1 header + ceil(54887936/32768)=1676 bitmap + 54887936 pages = 54,889,613` 块，而新的 `macos` 分区只有 33,554,432 个 4 KiB 扇区——放不下，于是 `native_ufs_store_open()` 返回 `the macos partition is smaller than the store`，根卷挂不上（`rootvnode is not set`），300 秒后 boot-guard 复位。（新 store 只需 `1 + 1024 + 33,553,152 = 33,554,177 <= 33,554,432`，本来放得下，只是 seed 说错了尺寸。）
4. **修复**：按 2.2 用官方组装器对 131,067 MiB 的 `disk.img` 完整重跑，`BOOT.BIN` 由组装器自动生成 131067 MiB 的 seed；重新生成 ESP、GPT XML、bundle，重跑全部门禁。
5. **第二次刷写**：同一条 `qdl` 命令，`exit=0`，9 分 40 秒；重启后 `Data store state 2 (resumed)`、`seed 92b8e8a4`、`exec of WindowServer at 43 s`、`ERHAI-STATE settled`——**进入桌面**。

> 教训：多系统里改过 macOS 分区大小后，**BOOT.BIN 必须按新尺寸重新组装**；只改 `disk.img` / 重做 store 是不够的。`verify_release.py` 当时不会拦住旧的 seed（它只校验 store 头与 sparse），所以这一步只能靠串口日志或按流程重建来保证。

## 5. 诚实边界与重要注意

- **Android 首次启动未实测。** `userdata` 尺寸从原厂（整盘剩余空间）缩到 82.39 GiB，FBE 尾元数据位置会变；按上游 `MULTI_OS_GUIDE`，首次在菜单选 Android 后需进 Recovery 做一次 **Format data / Wipe userdata**，然后才能正常走完 ZUXOS 向导。我们还没做这一步。
- **菜单切换未实测。** 菜单条目和按钮映射来自上游文档：音量键上下选择、电源键确认；5 秒倒计时默认 macOS。进 macOS 后可用 `/usr/local/bin/boot-switch next android|macos|menu`（镜像内工具，未实测）。
- **Android OTA 会破坏双系统。** 上游明文警告：含 Android 的布局装好后，**不要**在原厂 Android 里安装 ColorOS/ZUXOS 系统更新。虚拟 A/B 更新会改写 A 槽动态分区，随后的更新还可能改写 `boot_a`，导致菜单里的 Android 起不来甚至菜单消失；也不要升级到 ColorOS 17（社区反馈进不了 fastboot）。
- **macOS 侧 OTA 安全**：`elden-ota` / `ota_push.sh` 只改 ESP 的 `EFI/DARWIN/BOOT.BIN` 与 `BOOT.PREV.BIN`，不动 `boot_a`，也不改 `unixnu.toml`。但**不要**用单系统的 `flash_esp.sh` 整盘覆盖 ESP（会把 Android 菜单覆盖成单系统菜单），也**不要**写单系统 `boot_a`（会盖掉 Stage 0 与 Android 内核）。
- `userdata` 与 `macos` 都从原厂空间重新划分；**刷机会清空 macOS 数据**，这是用户事先确认过的（未备份）。
- 账户仍是默认 `erhai` / `yzddmr6`；请尽快改密（v0.17 已修复改密问题，见 Issue #13 / Pitfall #79）。
- 双系统下的外接显示（6K G32P）、自动旋转、触控在 v0.17 多系统尚未重复验证；单系统 v0.17 已确认 `ERHAI-STATE settled` 与 sensor pack `ok`。

## 6. 本次产物哈希（不附文件）

| 文件 | 大小 | SHA-256 |
| --- | --- | --- |
| `BOOT.BIN`（新，seed 131067 MiB） | 138,611,256 B | `ebb675e6bd4eeea5c85ade550a66b317cd3bb15f58766836352613d6ec7810be` |
| `esp.fat`（多系统） | 1 GiB | `959637b8faf5d3f707204aadd5ed71e2f5306cf603ae356bda129f6ae2c9a5b8` |
| `boot-elden-multiboot-signed.img`（`boot_a`） | 96 MiB | `d9cdec7e31edb52d306de4f89b1474f52a41874d7b2992b49c40d1d6d576a911` |
| `disk.sparse`（16 MiB 合并版） | 18,011,739,076 B | `fb0bc7b7d3d6f4c155d8e11b06bd7f7e46807abe4f057091cc2d2a1575df40ec` |
| `disk-header.sparse` | 4,148 B | `53a377ca06af1ab25d36b2baa0a2f278067b520c90459ef9385e0b019f8242b7` |
| `gpt0_multiboot_primary.bin` | 24 KiB | `9fea9c4523a74136004b03e72ddac1036a0f2653149204dbf3b466e4fb8aceee` |
| `gpt0_multiboot_backup.bin` | 20 KiB | `51827f06ea7de274d35b48c6f36a1d2b4dbab7c72236a08bf56db0032ccc7bcc` |
| `macos_nvram.img` | 8 MiB | `2daeb1f36095b44b318410b3f4e8b5d989dcc7bb023d1426c492dab0a3053e74` |

旧（单系统 214406 MiB 盘）`BOOT.BIN`：`7c658f88…`。**注意两者不能混用**——这是本次踩坑的根源。

## 7. 相关上游文档与 Issue

- 上游 `docs/MULTI_OS_GUIDE.zh.md`（分区规划、`plan` / `stage` / 菜单 / Format data 要求）
- 上游 `docs/INSTALL.md` 的「不要接收 Android 的系统更新」
- Issue #16 / #17（v0.17.0）：`verify_release.py` 对 custom-GPT 元数据与 Stage 2B sparse/header 对的支持（`97c4a50` 已修）；UniXNU 的 Android 菜单 action 需要 SDAM2 写入与冷复位（v0.17.0 预构建 UniXNU 已通过 `Menu installed macos android (0x6)` 验证）
- 上游 `docs/MULTI_OS_COEXISTENCE_SPEC.md`（macOS 27.3 + Android 共存架构）
