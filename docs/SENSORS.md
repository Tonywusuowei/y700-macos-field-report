# 自动旋转与自动亮度：传感器包修复方法（TB322FC / ZUXOS 1.5.10.063）

> 实测日期 2026-12-27；只写 LUN0 `macos_esp`（sda17），系统盘/GPT/NVRAM/boot_a 不变。修复后用户确认：**横竖屏自动旋转生效，触摸跟随正常**。

## 1. 根因（有日志证据）

首次进入桌面后，自动旋转不转。DBG1 内核 console 里：

```text
Sm8750Sensors: level 4: als=1 rotate=1 accel-hz=10 accel-batch=0 axes=a-x+y-z; follows sm8750-rotate=2 sm8750-rotate-test=0
Sm8750Sensors: pack: no pack (EFI/DARWIN/erhai-sensors.pack on the ESP)
Sm8750Sensors: file service: not started without a valid pack ...
Sm8750Sensors: accel: no sensor in the list
Sm8750Sensors: sns: lookup answered type=accel found=0
```

也就是说：boot-args 已启用旋转（`sm8750-rotate=2`、`native-gop-display-rotate=90`、`erhai-touch-fixed-rotate=90`），`sm8750-rotated` 守护进程也安装好了；但 ESP 上没有 `erhai-sensors.pack`，Sm8750Sensors 不启动，DSP 不提供加速度计/环境光——所以自动旋转（以及自动亮度的环境光输入）没有数据源。

上游 `docs/BUILD.md` 也写明：“安装时打印 `WARNING No sensor pack was built`，自动亮度和自动旋转是关的”。

## 2. 需要哪些输入

上游传感器服务从 ESP 的 `EFI/DARWIN/erhai-sensors.pack` 读取一个只读“包”（见 `SensorsPack.h`）：

- **`/vendor/etc/sensors/sns_reg_config`**：来自设备自身 `vendor_a` 的 `etc/sensors/sns_reg_config`；
- **`/vendor/etc/sensors/config/`**：来自设备 `vendor_a` 的 `etc/sensors/config/`（含 `json.lst` 与 `pakala_lsm6dso*.json` 等，本机是 139 个文件）；
- 其余可选：`/mnt/vendor/persist/sensors/registry/...`（本机校准）、`/odm/etc/sensor/config/...`、`/sys/devices/soc0/*`。

**不要用 OnePlus 上游仓库自带的 `firmware/vendor/erhai/sensors` 当 TB322FC 的配置**（那是另一机型的配置，内容不完全一致）。要用我们本机的 `vendor_a.ext4.img`（9008 只读备份过的分区镜像）。

## 3. 步骤（可复现）

### 3.1 从本机 vendor_a 提取传感器配置（不改设备）

```bash
# 9008 备份里的 vendor_a 是 ext4 镜像；用 7z 只读解包（brew install p7zip）
7z x -o/tmp/tb322fc-sensors vendor_a.ext4.img 'etc/sensors'
# 得到 /tmp/tb322fc-sensors/etc/sensors/{sns_reg_config,config/json.lst,config/pakala_*.json,...}
```

> 本次的 `vendor_a.ext4.img` 为 1.4 GB，是从本机 `.063` 的 super 动态分区中按 LP metadata 提取并校验的（属本机备份，不公开）。

### 3.2 生成 `erhai-sensors.pack`

本仓库提供了自动化脚本 `scripts/build_sensor_pack.py`（见下），它做三件事：

1. 把 `sns_reg_config` 复制成 `rom/sns_reg.conf`，把设备 `config/*` 复制到 `rom/config/`；生成 `rom/source.json` manifest（每个文件的 `path`、`source`、`sha256`）。
2. 调用上游通用生成器 `drivers/soc/sensors/Sm8750Sensors/tools/make-sensor-pack.py --rom-config <rom>`。
3. 校验 `SSCPACK1` 头并输出 pack。

```bash
python3 scripts/build_sensor_pack.py \
  --vendor-ext4 /path/to/vendor_a.ext4.img \
  --upstream /path/to/onepluspad-2pro-macos \
  --output /path/to/erhai-sensors.pack
```

本次结果：**468,758 B、145 个条目（140 文件 + 目录）、SHA-256 `6162d276…`**。

说明：

- 生成器自己的 `--out` 限制在其仓库忽略的 `out/` 或 `private/` 下；脚本用临时位置再拷出，避免误提交。
- 生成器会打印三条 warning：缺 `/odm/etc/sensor/config/json_list`、缺 persist registry（DSP 回退 stock JSON 默认）、缺 soc0（PD 的 `/sys/devices/soc0` 读取失败）。**这不阻止 pack 生成**。
- 本次采用“仅 ROM 配置”的 pack；未包含 unit 的 persist 校准、soc0、ODM 配置。它在测试机上足以启动传感器并给出加速度计/环境光样本。

### 3.3 写进 ESP（只改 ESP 文件，不写其它分区）

```bash
# 1. 在已有 ESP 镜像副本上加包（不要用设备上正在运行的 esp.fat 原文件直接改）
cp esp.fat esp-with-sensors.fat
mcopy -o -i esp-with-sensors.fat erhai-sensors.pack ::/EFI/DARWIN/erhai-sensors.pack
# 2. 确认新目录内容
mdir -i esp-with-sensors.fat ::/EFI/DARWIN/
# 3. 用 ESP-only XML（只有 macos_esp 一条 program，LUN0 6234536+262144）写设备
qdl -n -s ufs <prog_firehose_ddr.elf> flash_esp_only.xml   # 先空跑
qdl -s ufs -R -S <serial> <prog_firehose_ddr.elf> flash_esp_only.xml   # -R: 保持 Firehose 做回读
# 4. 回读并逐字节比对
qdl -s ufs -R -S <serial> <prog_firehose_ddr.elf> read 0/6234536+262144 esp-readback.fat
cmp esp-with-sensors.fat esp-readback.fat
mcopy -n -i esp-readback.fat ::/EFI/DARWIN/erhai-sensors.pack device-pack.bin
cmp erhai-sensors.pack device-pack.bin
# 5. 重启
qdl -s ufs -S <serial> <prog_firehose_ddr.elf> reset
```

`templates/flash_esp_only.xml.example` 提供了对应的 XML 模板（**坐标必须在你自己的设备上先核对**）。ESP-only XML 的静态门禁与 `qdl -n` 本次都 PASS。

### 3.4 重启后的验证日志（DBG1）

```text
Sm8750Sensors: pack: ok: 145 entries, 468758 bytes; sns_reg_config json.lst NO registry (stock defaults) NO soc0; from ...
Sm8750Sensors: accel: sensor <id>, streaming at 10.000 Hz
Sm8750Sensors: accel: first response: txn=1 action=enable ok=1 error=0
Sm8750Sensors: accel: first sample: x=0.029 y=-0.297 z=9.778 m/s^2 session=1
Sm8750Sensors: light: first sample: lux=110 session=10
Sm8750Sensors: accel: edge right
Sm8750Sensors: accel: edge top
ERHAI-STATE ... WindowServer=1 loginwindow=1 Dock=1 Finder=1 SystemUIServer=1 console_user=501
ERHAI-STATE settled
```

`accel: first sample` 的 z≈9.8 m/s² 就是重力分量，说明加速度计确实有数据；用户实测横竖屏自动旋转生效、触摸正确跟随。

## 4. 自动亮度：目前实际验证到哪一步

**已看到**：`Sm8750Sensors: light: first sample: lux=110 session=1`——环境光传感器通过同一 pack 开始供数；上游架构文档说明环境光作为原生 HID 事件交给 CoreBrightness 自动调亮度（`ErhaiBacklight`）。

**未单独确认**：我们没有做过“遮住屏幕→亮度自动下降/强光→自动升高”的对比测试，也没有客户口头确认；因此这里只诚实记录“环境光输入已恢复，自动亮度链路的上游数据源可用”，**不宣称已完成亮度闭环验收**。如需验收，可在桌面“显示器/自动调节亮度”相关设置下做遮挡测试，并同时看 DBG1 的 `light:` 采样与亮度值变化。

## 5. 想补齐完整校准（可选，未做）

如果之后发现亮度或方向有偏差，或换到别的设备想更完整：

- `persist` 分区（LUN0 `81800..89991`，8,192 个 4 KiB 块，只读）里有本机的 sensor registry 校准；
- `/sys/devices/soc0` 的 6 个属性（`hw_platform`、`platform_subtype`、`platform_subtype_id`、`platform_version`、`soc_id`、`revision`）——soc_id 已从启动日志看到 639；
- ODM 的 `json_list` 在 super 的 `odm_a` 分区。

可以用同一 `make-sensor-pack.py` 加 `--registry-tar`、`--soc0` 和 `--dump`/`--add` 把这些并入 pack。**这些都是单机校准数据，不能上传到公开仓库或用于其他设备。**

## 6. 安全边界

- 本次修复只写 `macos_esp`；未改 GPT、`macos` 系统盘、NVRAM、`boot_a`。
- ESP 文件里 BOOT.BIN、IDENTITY.BIN 未变；只新增 `erhai-sensors.pack`。
- `erhai-sensors.pack` 与 `vendor_a.ext4.img` 都不进公开仓库（含厂商配置/校准）。
- 公开仓库只放方法、脚本与脱敏后的日志摘录。
