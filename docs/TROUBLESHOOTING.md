# 遇到的问题、定位与修复（按时间线）

> 所有结论来自本次 2026-12-26/27 在 TB322FC（12 GB + 256 GB，ZUXOS 1.5.10.063）上的实际输出。上游持续更新，行号/哈希/版本以你复现时的仓库为准。

## 1. 初始困难：`.063` 的 GPU ZAP / VPU35 哈希不在预构建白名单

**现象**
- 用旧预构建 `BOOT.BIN` 时，门禁报本机固件哈希不在允许列表；`c5dee36` 版本的 GPU/VPU 只内嵌 `.096` 的哈希。
- 本机 `.063` 的 GPU ZAP（`gen80000_zap.mbn`）与 VPU35（`vpu35_4v.mbn`）SHA-256 和 `.073` 不同，不能拿 `.073` 的固件配置冒充。

**定位**
- 对比 `.063` 与 `.073` 固件字节：只有 GPU、VPU、触控有差异；GPU/VPU 差异落在 ELF 的非 PT_LOAD 部分。
- 从本机 `vendor_a`/`modem_a` 提取 13 个固件，用 `sha256` 对照配置/门禁。

**解决**
- 上游主仓库 2026-12-27 00:46 UTC 的 `ea62a2d9c91004cac8e08b8443a148c7dd7c91f6` 把 `.096 + .063` 双版本 SHA-256 加入 TB322FC GPU ZAP / VPU35 白名单。
- 同时，同一个 tag `v0.15.0-elden-toolkit4.5` 的预构建被刷新（kernel、工具包、manifest 变了）；用新资产重新组装后，旧门禁 PASS。
- 注意：上游 Issue #9 的回复明确说没有 `.063` 真机冷启验收；真实验证就是本次工作（结果见 README）。

**教训**
- 不要手改门禁或绕过白名单。
- 用从本机提取的固件；版本目录要带日期/指纹（例如 `fw-root-063-recheck`）。

## 2. 预构建混合源引入了 OnePlus `erhai` 的 ramoops 地址（旧版 Pitfall #71）

**背景**
- 旧发布预构建的 `esp-shim.bin` / `UniXNU.efi` / `erhai-hw.dtb` 中曾混入上游 OnePlus 的 `0xAFFFA0000` ramoops 地址，导致 Stage 2A 无 UEFI 文本、循环重启。
- 主仓库已修复并更新 boot（我们使用修复后的 `boot`，摘要 `0a44a450...`）。

**做法**
- 选择修复后的预构建；
- 检查新 raw boot 是 GKI v4（`header_version=4, header_size=1584, ramdisk_size=0`）；
- 确认 DTB/shim 不包含 OnePlus 的旧地址（门禁也会检查 `erhai_shim_ramoops_contamination`）。

## 3. 工具脚本在 macOS 上无法格式化 FAT32

**现象**
- `prepare_stage2b.py` 调 `/sbin/newfs_msdos` 失败（退出 1，且脚本隐藏了 stdout/stderr）。
- 直接运行也返回 1，无诊断输出。

**定位**
- `newfs_msdos` 需要块设备，普通镜像文件不适用。
- 脚本本身有 `mformat` 备用分支，但被 `elif newfs_msdos` 抢先命中。

**解决**
- `brew install mtools`（提供 `mformat`/`mmd`/`mcopy`），在本地副本中让 macOS 优先走 `mformat`：
  ```python
  elif mformat and sys.platform == "darwin":
      tot_4k = size_bytes // 4096
      subprocess.run([mformat, "-i", str(esp_path), "-F", "-M", "4096",
                      "-T", str(tot_4k), "-v", "MACOS_ESP", "::"], check=True)
  ```
- 这只是打包机的兼容修复，不涉及设备或门禁。

## 4. 第一版 `disk.sparse` 写入慢（10 万+ 个 4 KiB 块）

**现象**
- 官方 `prepare_stage2b.py` 的 sparse 编码器逐 4 KiB 块比较/写出，生成的 `disk.sparse` 有约 10.5 万个 RAW 块。
- 实际通过 `qdl` 写盘约 10 分钟只写了 1 GiB 多，照此速度要数小时。

**解决**
- 不改逻辑内容，只做等价的稀疏合并：保留最前面的 64 KiB 清零块（清除旧 APFS 超块）和所有必要 `DONT_CARE` 大洞，把间隙 ≤1 MiB 的相邻 RAW 块合并，用零字节补齐间隙，单个 RAW 上限 256 MiB。
- 块数降到 78（约 17.9 GiB），实测 7 分 42 秒写完（~39.6 MiB/s）。
- 回读校验：GPT 主/备、`boot_a`、ESP、NVRAM 与生成镜像逐字节一致；macOS 数据按“实际写入范围”抽样与 `disk.img` 一致。

**教训**
- 第一次抽样比较要落在实际写入范围内；`DONT_CARE` 洞不保证为 0（设备旧内容），未写入区的旧 userdata 残留不是错误。
- 后来发现：即便这样写，第一版依然卡在进度条 —— 根因不是速度，而是格式（见第 6 节）。

## 5. `.063` 第一轮实机：Stage 2A 与 Stage 2B 门禁/写入都正常

- 第一次用匹配白名单的新预构建，`BOOT.BIN` 与签名 `boot_a` 都通过了 `verify_release.py`。
- Stage 2A 只写 LUN4 `boot_a` 后，屏幕出现 **`No macos_esp partition with the EFI system type`**，停留约 30 秒 —— 这是官方成功判据。
- 之后写新的 GPT（LBA 0..5 与备份 GPT），再写 `macos_esp`、`macos_nvram`、`macos`、`boot_a`；回读都一致。
- GPT-only XML 的静态门禁因为 `PrimaryGPT`/`BackupGPT` 标签不在 `allowed_targets` 报错；我们用独立检查验证了 GPT CRC、保护分区 `sda1..sda15` 的描述符与原厂 GPT 逐字节一致，且 `qdl -n` 通过。

## 6. **核心问题：首次启动卡在进度条**（macOS 没有进入桌面）

**现象**
- Stage 2B 全部完成、回读一致、设备重启后，屏幕出现开机进度条但停在半途；USB 上能看到 `UniXNU` 的 `erhai macOS debug`（VID/PID 1209:0001）设备。
- 主机有 `/dev/cu.usbmodemERHAIDBG1`、`...DBG3` 两个 CDC-ACM 串口，以及一个 USB NCM 接口（对端 IP 169.254.x.x）。
- DBG3（用户态 shell 通道）不能用来执行命令：系统还没起来；DBG1（内核 console）可以持续读日志。

**定位过程（重要）**
1. 读 DBG1 日志，看到 `rootvnode is not set`、`NativeRamBlock: persistent store refused: the macos partition is smaller than the store`、`Data store state 4 ... present 0`。
2. 用 DBG1 的内核 monitor（`uptime`、`args`、`ioreg`）确认内核在跑，`NativeUfs` 已读到新 GPT 的 `macos` 分区（LBA 6498728..61390842），但 `ioreg` 下没有 `AppleAPFSContainerScheme`/根卷，只有 `NativeProjectDisk` 的 Project 卷和 `macos_esp` 的 OTA 媒体。
3. 对照驱动源码：
   - `NativeRamBlock` 用 kernel boot-arg 的 data seed（DBRDISK1，逻辑大小 214422 MiB=54892032 页）调用 `persist::windowBlocks(pages) = 1 + bitmapBlocks(pages) + pages` 计算 store 所需块数；
   - 54,892,032 页需要 54,893,709 个 4 KiB 块，而 `macos` 分区只有 54,892,115 块 —— 少了 **1,594 块（约 6.23 MiB）**，所以 `native_ufs_store_open` 直接拒绝。
   - 更本质的是：老 `disk.img` 开头是 APFS/NXSB 格式，即使容量对了也不是 store 格式。
4. 对照上游新版 `image/system_disk.py` 的 `store_pages()`：按 `macos` 分区容量算出的最大 MiB 对齐系统盘 = **214,415 MiB**（54,890,240 页，store 窗口 54,891,917 块，剩 198 块）。
5. 尝试 `diskutil apfs resizeContainer` 缩 7–8 MiB：报 **`Error: -69742: The requested size change for the target disk or a related disk is too small`**；缩 16 MiB 成功，但会出现非 MiB 对齐的大小而不合要求。最终成功目标：**214,406 MiB**（54,887,936 页，store 窗口 54,889,613 块，剩 2,502 块）。

**修复（源码级细节见 METHOD.md 第 5 节）**
1. CoW 克隆 `disk.img`，缩 APFS 容器到 223,745,146,880 B（`diskutil` 16.98 MiB 缩容），`verifyVolume` System/Data 均 OK。
2. 把克隆文件截到 214406 MiB = 224,820,985,856 B；重写内层 GPT 的主/备头、entries CRC、last usable；确认 macOS 能把分区识别为 `Apple_APFS`，四卷都在且可校验。
3. 用这个新盘跑 `elden-assemble-macos.py --existing-disk`（并 `--trust-external-root-inventory` 复用原 root-inventory，因为它只记录 Mach-O 记录与 root_stat 绑定）；生成的 `BOOT.BIN` 内 empty seed 逻辑大小变成 224,820,985,856 B —— 这一步必须做，否则 seed 页数仍对不上 store。
4. 用上游 `system_disk.store_image(disk, dst, partition_bytes)` 生成正确的 store sparse，`system_disk.store_header_image(...)` 生成单独的 header sparse（头块最后写）。
5. 因为 `store_image` 输出块很多，按前面相同的“合并短间隙 RAW 块”办法，从 214,345 块降到 87 块，并用 `StoreImage` 抽页验证；重新生成 ESP/XML/签名（boot_a 的 raw 镜像没变，所以签名 hash 可以相同），重跑门禁 + `qdl -n`。

**验证修复**
- 重刷新 stage2b：7 分 43 秒完成（81 个块，17.9 GiB，~39.5 MiB/s），`-R` 留在 Firehose。
- 回读：`boot_a`、ESP、NVRAM 与镜像逐字节一致；`macos` 分区第 0 块读出 **`SHNGDATA` 头**（pages=54887936，与生成头逐字节一致）。
- `qdl reset` 重启后 DBG1 日志：
  - `NativeRamBlock: self-contained store (made with seed 26351dd0, 4284220 pages written by the installer; this seed 26351dd0): the seed is not read`
  - `Data store state 2 ... direct 1, present 4284220`
  - `apfs_vfsop_mountroot` 根卷 `Macintosh HD` 挂载
  - `ERHAI-STATE uptime_s=59 WindowServer=1 loginwindow=1 Dock=0 ...` → `uptime_s=74 ... Dock=1 Finder=1 SystemUIServer=1 console_user=501` → `ERHAI-STATE settled`
- 用户确认已进入 macOS 桌面。

**为什么一开始没想到**
- 旧理解是 `macos` 分区放普通 APFS 系统盘；新版内核的 `data-persist=2` 改成 store 模型。发布工具包的 `prepare_stage2b.py` 仍按“原始 `disk.img` → sparse”打包，恰好与新版内核脱节。
- 记录下这个坑，是这份开源复盘最大的价值。

## 7. 其他排查与观察（非故障）

- **DBG3 串口**：`tablet_selfcheck.py --live` 在桌面没起来前会 `Device not configured`；进入桌面后仍只是一个普通 console，因为用户态 USB shell 没运行。
- **USB NCM**：主机侧接口是 `en13`（对端 MAC 是固定的 locally-administered MAC 地址，链路本地 `169.254.x.x`）；ping 通 0.4–0.8 ms；SSH/屏幕共享端口关闭（默认）。
- **GPU/显示**：DBG1 日志：GPU 多次 idle→slumber / wake，最长唤醒 7.81 ms；显示 5,302 swaps 提交、5,298 shown、0 dropped、0 stalled；flip 模式零拷贝。
- **Wi‑Fi**：日志有扫描、关联、power save、收发统计；`en0` 工作。
- **Launch/Root 校验告警**：`apfs_extract_root_hash_arm ... system-volume-auth-blob`、`Image4 magazine ... nonce slot` 等 `fail/error` 出现在正常启动中，不是本次卡住的原因；要以最终能否挂载/进桌面为准。
- **旧草稿 `release/BOOT.BIN`**：was 失效产物（旧预构建/旧白名单），不要刷。最终可用的是按新流程重建的 `release-214406` 版本。
- **首次启动时钟**：`ERHAI-STATE clock raised to the floor 2026-12-26T17:39:20Z`，随后正常推进。

## 8. 安全提醒（再次强调）

- 只往 Stage 2A 的 `boot_a`、Stage 2B 的 GPT 主/备表和 `sda17..sda19` + `boot_a` 写；**绝不碰 `sda1..sda15`**。
- 不绕门禁、不刷旧/未签名镜像、不把其他机器的分区表或密钥拿来用。
- 完整备份 + 回读校验 + 至少两次可见性确认（Stage 2A 的 UEFI 文本；进入桌面后 DBG1 的 `ERHAI-STATE settled`）。
- 新版本上游可能修复这些细节；复现前以 README/Issue 和工具源码为准。

## 9. 自动旋转不生效（缺少 `erhai-sensors.pack`）

**现象**：系统进桌面正常，但平板横过来屏幕不转；手动旋转设置也不一定触发自动。DBG1 日志明确：

```
Sm8750Sensors: pack: no pack (EFI/DARWIN/erhai-sensors.pack on the ESP)
Sm8750Sensors: file service: not started without a valid pack
Sm8750Sensors: accel: no sensor in the list
```

**定位**

- 启动参数 `sm8750-rotate=2`、`native-gop-display-rotate=90`、`erhai-touch-fixed-rotate=90` 都已生效；
- `sm8750-rotated` 已在 Project 卷安装；
- 无 pack → 传感器服务（Sm8750Sensors）不启动 → 没有加速度计/环境光 → 自动旋转、自动亮度都不会工作。

**根因**：我们的手工 9008 Stage 2B 打包流程没有执行上游 RAM 安装器的“读取设备 persist/soc0 → 生成 per-unit 传感器包”这一步，ESP 里只有 BOOT.BIN、IDENTITY.BIN、unixnu.toml。

**修复（已实测）**：从本机 `vendor_a.ext4.img` 的 `/etc/sensors` 提取出厂配置 → 用上游 `make-sensor-pack.py --rom-config` 生成 468,758 B 的 pack → 写进 ESP 的 `EFI/DARWIN/erhai-sensors.pack`（仅 `macos_esp` 分区）→ 回读确认 → 重启。启动日志出现 `accel: first sample x=...`、`light: first sample ...`；**用户确认自动旋转生效、触摸正常**。

**教训**

- 只看“能进桌面”不够，要逐项验证传感器、旋转、触摸跟随。
- pack 格式要求 `SSCPACK1`，生成器只允许输出到仓库忽略目录；不要把它提交到公开仓库（含校准数据）。
- 这次 pack 只含 ROM 配置，不含 persist registry/soc0/ODM 配置，属于可用但“非完整校准”的方案；若后续发现差异，需要 9008 只读读取 persist 与 soc0 后再生成。


---

## 10. 双系统：macOS 卡进度条并在约 300 秒后重启（seed 与分区尺寸不匹配）

**现象**（2026-12-28，Android + macOS 双系统首次刷写后）：`qdl exit=0`、GPT/ESP/NVRAM/store/`boot_a` 写入成功；UniXNU 菜单加载（`Menu installed macos android (0x6)`）并默认进 macOS 的 `BOOT.BIN`，屏幕出现进度条但卡住，约 300 秒后自动重启。

**串口证据**：

```
NativeRamBlock: persistent store refused: the macos partition is smaller than the store
NativeRamBlock: Data store state 4 (failed), header 9, first LBA 0, 54887936 pages
rootvnode is not set
erhai-boot-guard: armed ... health at 300 s: the exec of WindowServer, else a PSCI reset into normal
```

**根因**：重划分区后仍沿用 v0.17 单系统构建的 `BOOT.BIN`。它内嵌的空 seed 是旧 214,406 MiB 系统盘的（`DBRDISK1 logical=224,820,985,856` = 54,887,936 页）；新 `macos` 分区只有 128 GiB（33,554,432 个 4 KiB 扇区）。内核按 seed 算出的 store 窗口 `1 + 1676 + 54,887,936 = 54,889,613` 块 > 33,554,432，`native_ufs_store_open()` 返回 `the macos partition is smaller than the store`；根卷挂不上，`erhai-boot-guard` 在 300 秒后复位。新的 store 本身是好的（`pages=33,553,152, present=4,284,397, 1+1024+33,553,152=33,554,177 ≤ 33,554,432`）。

**修复（已实测）**：

1. 用官方 `scripts/elden-assemble-macos.py` 对缩容后的 131,067 MiB `disk.img` 完整重跑：`--existing-disk disk-131067.img --existing-root-inventory <旧 root-inventory> --trust-external-root-inventory --disk-size-mib 131067`。组装器用新盘大小自动生成空 seed（`logical=137,433,710,592`），新 `BOOT.BIN` SHA-256 `ebb675e6…`。
   - 只改 seed 的 8 字节逻辑长度也能过 `verify_release`，但我们选了完整重跑组装器（project image / trust cache 也随同一次构建）。
   - 直接全量重扫 Data 卷会遇到不可读用户文件（如 `/usr/bin/sudo` 的 `Permission denied`）；官方 `update` 路径同样是复用已签名 root-inventory 再绑定新盘 stat。
2. `elden_multiboot.py stage` 重新生成 GPT 主/备表、Stage 0 `boot_a`、带 Android 菜单的 ESP、XML；放入新 store sparse（16 MiB merge）与 header。
3. 门禁重跑（doctor / verify / GPT-only / `qdl -n`）→ 9008 同一条 `qdl flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml` 重刷（9 分 40 秒，exit=0）。
4. 重启后串口：`Data store state 2 (resumed), first LBA 27834368, 33553152 pages, seed 92b8e8a4, store seed 92b8e8a4`；`erhai-boot-guard: exec of WindowServer at 43 s`；`ERHAI-STATE settled`（`WindowServer=1 loginwindow=1 Dock=1 Finder=1 console_user=501`）。

**教训**：

- 多系统改过 macOS 分区尺寸后，**`BOOT.BIN`（seed）、store、`disk.img` 三者尺寸必须同源**；`verify_release.py` 不检查 seed 与目标分区是否匹配，这一步只能靠按顺序重跑组装器或串口日志发现。
- 旧/新 `BOOT.BIN` 不能混用：旧 `7c658f88…`（214406 MiB seed），新 `ebb675e6…`（131067 MiB seed）。
- 详细的构建与刷机步骤见 [DUAL-BOOT.md](DUAL-BOOT.md)。


---

## 11. 升级到 v1.0.2 / v1.1.0 过程中又踩到的坑（2026-12-29 / 12-31）

**① 旧 `root-inventory.json` 被清理，组装器报 `FileNotFoundError: … root-inventory.json`**
- 临时工作目录（`work-v017`）被清掉后，重新组装 `BOOT.BIN` 找不到清单。后来改用 **当前 ESP 里的 `EFI/DARWIN/scan/root-inventory.json`**（v1.0.2 包已含这三个锚点）作为 `--existing-root-inventory`，并加 `--trust-external-root-inventory`（因为 `--existing-disk` 的 stat 和旧清单不一致）。v1.1.0 升级就是这么做成的。

**② 旧 `scan/` 缺失：机内 OTA 不能用**
- v1.0.2 的 `elden-self-update` 要从 `macos_esp:/EFI/DARWIN/scan/` 读 `disk.json`、`root-inventory.json`、`apple.trustcache`；我们手工搭的 ESP 之前没有。**做法**：把当前 131067 MiB 组装的 `volumes/disk.json`、`root-inventory.json`、`apple.trustcache` 用 `mcopy` 放进 ESP 的 `EFI/DARWIN/scan/`（`disk.json` 的 `size_mib` 必须是 `131067`，旧的 `214406` 不行）。

**③ `--require-user-payloads` 下 `doctor` 对“只写 ESP+boot_a”的升级包报 2 个错误**
- 因为 bundle 故意**没有** `disk.sparse`/`disk-header.sparse`（本轮不写 store）。不带 `--require-user-payloads` 时 `doctor` 为 `passed`，仅提示缺 store sparse。完整安装才需要带这个参数并放 store sparse。

**④ 直连 GitHub 下载极慢/中断**
- v1.1.0 的 kernel 包 8 MB 直连下了十几分钟只到 2 MB，git clone 也 `fetch-pack: unexpected disconnect`。后来改用国内镜像前缀（如 `gh-proxy.com` + GitHub release/codeload URL）几分钟下完；**下完仍照 `PREBUILT-SHA256SUMS` 校验**（全部 OK）。

**⑤ Stage 0 `boot_a` 随版本变**
- v1.0.2 的 `boot-elden-multiboot-signed.img` 与 v0.17 双系统相同（`d9cdec7e…`）；但 **v1.1.0 的 Stage 0 变了（`8a5c6d38…`）**，所以 v1.1.0 升级要 ESP + `boot_a` 一起写；回滚到 v1.0.2 时也要一起写回。

**⑥ v1.1.0 新内核/预构建验证**
- 用 `--existing-disk shrink-131067/disk.img --disk-size-mib 131067` 重新组装，`BOOT.BIN` 140,638,620 B（`217a716c…`，seed 137,433,710,592）；`UniXNU.efi` 359,936 B、`touch.bin` 253,952 B；`verify_release` PASS。
- 启动：`onepluspad-2pro-macos-1.1.0/xnu-12377.121.6`、`Data store state 2 (resumed)`、`seed 92b8e8a4 = store seed`、`exec of WindowServer at 42 s`、`ERHAI-STATE settled`；写入 1.1 GiB/30.1 秒/exit=0。
- 详细步骤见 [UPGRADE-v1.1.md](UPGRADE-v1.1.md)。
