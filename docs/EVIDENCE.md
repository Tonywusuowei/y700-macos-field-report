# 脱敏后的实测证据摘录

> 下面只摘录日志中的结论性行（去掉了设备序列号、MAC、UUID、时间戳与无关噪声）。完整日志保存在构建机，不公开。

## 1. 持久 store 修复前（进度条卡住）

```text
NativeRamBlock: persistent store refused: the macos partition is smaller than the store
NativeRamBlock: Data is volatile this boot (state 4, data-persist=2)
Sm8750Sensors: pack: no pack (EFI/DARWIN/erhai-sensors.pack on the ESP)
Sm8750Sensors: accel: no sensor in the list
```

（第一行只说明 `macos` 分区大小容不下旧 seed 的 store；更根本的原因是此时 `macos` 分区仍是原始 `disk.img` 格式而不是 store 格式。）

## 2. 写入正确 store 后的日志

```text
NativeRamBlock: self-contained store (made with seed 26351dd0, 4284220 pages written by the installer; this seed 26351dd0): the seed is not read
NativeRamBlock: Data store state 2 (1 blank, 2 resumed, 3 fresh, 4 failed, 7 kept), header 0, first LBA 6498728, 54887936 pages, direct 1, seed 26351dd0, store seed 26351dd0, flags 5, generation 1, present 4284220
apfs_vfsop_mountroot:3156: apfs: mountroot called!
ERHAI-STATE uptime_s=60 WindowServer=1 loginwindow=1 Dock=1 Finder=1 SystemUIServer=1 opendirectoryd=1 fskitd=1 logd=1 cryptexd=1 apsd=1 console_user=501
ERHAI-STATE settled
```

（`seed 26351dd0` 是系统盘 seed hash 的前 4 字节，属于通用格式值，不是设备序列号。）

## 3. 自动旋转修复后的日志

```text
Sm8750Sensors: accel: sensor 0x58442ede47acd316, streaming at 10.000 Hz
Sm8750Sensors: accel: first response: txn=1 action=enable ok=1 error=0
Sm8750Sensors: accel: first sample: x=0.029 y=-0.297 z=9.778 m/s^2 session=1
Sm8750Sensors: light: first sample: lux=110 session=1
Sm8750Sensors: accel: edge right
Sm8750Sensors: accel: edge top
```

用户确认：**自动旋转生效，触摸位置正常跟手。**

（上述 sensor id 是运行时随机生成的传感器 SUID，不是设备序列号。）

## 4. 显示 / GPU / Wi‑Fi（首次进入桌面的启动日志）

```text
NativeGopDisplay: at most 148 frames in a second
NativeGopDisplay: flip mode: 5300 swaps flipped (no copy, no refresh copies), 0 copied ...
NativeGopDisplay: 5302 swaps submitted, 5298 shown, 0 dropped, 0 ticks stalled ...
Sm8750Gpu: gpu idle last 60 s: slumbers 7, wakes 7, longest wake 7.810 ms
Sm8750Gpu: gpu wake after 928 ms asleep (#7): the wake took 5.294 ms (what the first submission waited)
```

Wi‑Fi 日志有扫描、关联、power save 与收发统计（未在此摘录）。

## 5. 写入耗时（脱敏）

```text
flashed "macos" successfully (256.0 MiB, 39.8 MiB/s)   # merged RAW blocks
flashed 81 partitions (17.9 GiB written in 7 min 43 s, 39.5 MiB/s)
```

（第一次用官方 `store_image()` 原始稀疏块方式会慢很多：约 10 分钟只写了 1 GiB 多；合并短间隙后 81 个块，7 分 43 秒写完。两种方式写出的 store 语义等价，合并前后都用 `StoreImage` 抽样验证。）

## 6. 校验摘要（仅哈希，无对应文件）

- 最终 Stage 2B `BOOT.BIN`：`466a4cb3c6effa6eead8106a6cdb9fe711eadd1933aa2fe3e607033d539584eb`
- 签名 `boot_a`（96 MiB）：`66a4be57f7da12d449cacbd9a6d3bb638f988af1de287c95a8bceca2102453a9`
- 修复前的失效候选 `BOOT.BIN`：`f1ab38c0…` —— 不要使用
- 最终 ESP 含 `erhai-sensors.pack`（468,758 B），`esp.fat` 回读与写入镜像逐字节一致
- `macos` 分区第 0 块回读为 `SHNGDATA`，与生成的 store 头逐字节一致
