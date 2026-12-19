# USB2P 硬件测试文档

本文档面向 CH32X035C8T6（48-pin）USB2P 桥接固件的真机测试，覆盖测试环境、烧录、引脚分配、外设用例、当前实测记录和已知边界。

- 文档日期：2026-12-19
- 目标芯片：`CH32X035C8T6`
- 参考文档：`README.md`、`Pinmux.md`、`FUNCTIONAL_REVIEW.md`、`LCEDA_AI_DEPLOYMENT.md`
- 当前固件构建产物：`obj/USB2P.elf`、`obj/USB2P.hex`、`obj/USB2P.bin`
- 最近一次构建尺寸：`text=30376`、`data=256`、`bss=5540`

---

## 1. 测试环境

### 1.1 软件环境

| 项目           | 路径 / 版本                                                                                                                      |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| 交叉编译工具链 | `D:/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Toolchain/RISC-V Embedded GCC12/bin/riscv-wch-elf-` |
| 编译器版本     | `riscv-wch-elf-gcc` 12.2.0                                                                                                       |
| OpenOCD        | `D:/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/OpenOCD/OpenOCD/bin/openocd.exe`                    |
| 调试配置       | `OpenOCD/OpenOCD/bin/wch-riscv.cfg`                                                                                              |
| 上位机脚本     | `host/usb2p.py`（Python 3.12，pyserial 3.5）                                                                                     |
| 主机端单测     | `python -m unittest discover -s host/tests -v`（当前 10/10 通过）                                                                |

### 1.2 烧录与编译

编译：

```bash
cd CH32X035EVT/EXAM/USB2P
make clean
make -j4
```

烧录（WCH-LinkE，RV 模式）：

```bash
OCD="/d/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/OpenOCD/OpenOCD"
"$OCD/bin/openocd.exe" -s "$OCD/scripts" -f "$OCD/bin/wch-riscv.cfg" \
    -c "program obj/USB2P.hex 0x00000000 verify reset exit"
```

烧录成功后应看到：

```text
Info : WCH-LinkE  mode:RV version 2.23
Info : flash size = 62kbytes
** Programming Finished **
** Verify Started **
** Verified OK **
** Resetting Target **
```

### 1.3 设备识别

- WCH-LinkE：`USB VID:PID=1A86:8010`（`WCH-LinkRV` + `WCH-Link SERIAL`）
- USB2P 固件枚举：`USB VID:PID=1A86:2035`，产品名 `USB2P Bridge`，序列号 `CH32X035`
- 串口列表检查：

```bash
python host/usb2p.py list
```

典型输出应包含类似：

```text
COM70	USB 串行设备 (COM70)	USB VID:PID=1A86:2035 SER=CH32X035 ...
```

> 注意：`1A86:2035` 是固件设备描述符中的 VID/PID，Windows 使用系统 `usbser` 驱动；若端口号变化，后续命令中的 `COM70` 需替换为实际端口。

---

## 2. 被测外设与可用硬件

当前用于分配验证的器件：

| 设备                       | 数量 | 说明                                                                                    |
| -------------------------- | ---- | --------------------------------------------------------------------------------------- |
| 直插/贴片 LED + 限流电阻   | 8 颗 | 接 GPIO 输出                                                                            |
| 轻触按键（浮空，按下接地） | 8 个 | 接 GPIO 输入，启用内部上拉                                                              |
| SSD1306 I2C OLED           | 1 块 | 128×64，典型 7-bit 地址 `0x3C`（部分模块 `0x3D`）                                       |
| AT24C02 EEPROM             | 1 片 | 典型 7-bit 地址 `0x50`，1 字节地址，页大小 8 字节（用户描述 `AT2402`，按 AT24C02 处理） |
| W25Q128 SPI Flash          | 1 片 | 16 MB，JEDEC ID 期望 `EF4018`                                                           |
| WS2812                     | 若干 | 800 kHz 单线归零码，GRB 顺序                                                            |
| USB-C / USB 线             | 1 套 | 用于 USBFS 枚举；当前仅 USB 已接入                                                      |

---

## 3. 引脚分配与接线方案

### 3.1 固件固定引脚

| 功能                        | 引脚                             | 说明                                    |
| --------------------------- | -------------------------------- | --------------------------------------- |
| USBFS DM / DP               | `PC16` / `PC17`                  | 固件枚举为 CDC ACM                      |
| USB-PD CC1 / CC2            | `PC14` / `PC15`                  | 当前固件初始化 SNK，需外部 5.1 kΩ Rd    |
| SPI1 MISO / MOSI / SCK / CS | `PA9` / `PA10` / `PA11` / `PA12` | `GPIO_PartialRemap2_SPI1`，CS 软件控制  |
| I2C1 SCL / SDA              | `PA13` / `PA14`                  | `GPIO_PartialRemap1_I2C1`，必须外部上拉 |
| 通用 GPIO IO0～IO7          | `PA16`～`PA23`                   | `GPIO CFG/READ/WRITE` 唯一开放范围      |
| PWM TIM2_CH1                | `PA0`                            | 1 Hz～1 MHz，0～1000‰                   |
| ADC A1～A4                  | `PA1`～`PA4`                     | 单通道/扫描，VREF 默认 3300 mV          |
| USART3 TX / RX              | `PB3` / `PB4`                    | NORMAL / RS485 / ISO7816                |
| USART3 CK / RS-485 DE       | `PB5`                            | 与 ISO7816 CK 互斥                      |
| USART3 CTS / RTS            | `PB6` / `PB7`                    | 仅 NORMAL 模式流控                      |
| SWD                         | `PC18` / `PC19`                  | WCH-Link 调试/烧录                      |

### 3.2 外设分配建议

| 设备           | 分配引脚 / 总线                                               | 建议接线                                                                                         | 备注                                                          |
| -------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------- |
| 8 路 LED       | `PA16`～`PA23`                                                | LED 阳极经限流电阻接 `PAx`，阴极接 GND（高电平点亮）；若为共阳接法，改为低电平点亮并相应调整判定 | 与 8 路按键分时复用                                           |
| 8 路按键       | `PA16`～`PA23`                                                | 一端接 `PAx`，另一端接 GND；配置 `IN UP`                                                         | 松开读 1，按下读 0；输出高电平时不要按下按键                  |
| SSD1306 OLED   | I2C1：`PA13=SCL`，`PA14=SDA`                                  | 3.3 V 供电，SCL/SDA 外部 4.7 kΩ 上拉至 3.3 V                                                     | 地址 `0x3C`（或 `0x3D`）                                      |
| AT24C02        | 同一 I2C1：`PA13/PA14`                                        | 3.3 V 供电，可与 OLED 共总线；A0～A2 接地时地址 `0x50`                                           | 页大小 8，地址宽度 1 字节                                     |
| W25Q128        | SPI1：`PA9=MISO`，`PA10=MOSI`，`PA11=SCK`，`PA12=CS`          | 3.3 V 供电，CS 由 `PA12` 控制                                                                    | JEDEC ID 期望 `EF4018`                                        |
| WS2812         | 方案 A：`PA10`（复用 SPI1 MOSI）<br>方案 B：`PA0`（TIM2_CH1） | DIN 接 `PA10` 或 `PA0`，GND 共地；3.3 V 供电，或 5 V 供电加电平转换                              | 方案 A 无需改固件，单次最多 7 颗；方案 B 需新增 `WS2812` 命令 |
| PWM 指示 LED   | `PA0`（TIM2_CH1）                                             | LED + 限流电阻接 GND                                                                             | 与 WS2812 方案 B 互斥                                         |
| ADC 输入       | `PA1`～`PA4`                                                  | 接 GND / 3.3 V / 电阻分压                                                                        | 禁止超过 MCU 允许电压                                         |
| UART 回环      | `PB3=TX`，`PB4=RX`                                            | 杜邦线短接 PB3 与 PB4                                                                            | 用于验证发送/接收                                             |
| RS-485 DE 观察 | `PB5`                                                         | 可接 LED+电阻或示波器观察脉冲                                                                    | 当前无 RS-485 收发器                                          |
| USB-PD         | `PC14=CC1`，`PC15=CC2`                                        | 需要 USB-C Source + 合规 5.1 kΩ Rd/保护                                                          | 当前器件列表无法覆盖                                          |

### 3.3 冲突与分时规则

1. `PA16`～`PA23` 同时承载 8 路 LED 与 8 路按键：
   - 推荐先接 8 路 LED 完成输出测试，再拆下接 8 路按键完成输入测试；
   - 或先做 4 LED（`PA16`～`PA19`）+ 4 按键（`PA20`～`PA23`），验证通过后交换覆盖全部 8 路；
   - 不要在引脚配置为 `OUT` 且输出高电平时按下接地按键，避免短路。
2. OLED 与 AT24C02 共用 I2C1，地址不同，可以同时连接；确认总线上有上拉电阻。
3. W25Q128 与 WS2812 方案 A 共用 `PA10(MOSI)`：可以共存，但测试时分别操作；W25Q128 在 CS 高电平时忽略 MOSI，WS2812 可能在 Flash 通信期间闪烁，不影响功能。
4. `PA0` 的 PWM 输出与 WS2812 方案 B 互斥。
5. `PB5` 的 RS-485 DE 与 ISO7816 CK 互斥。
6. `PC14/PC15` 的 PD 检测不能与 USB-DP/DM 混淆；当前仅验证 USB CDC 接口。

---

## 4. 测试用例

### 4.1 T0 — USB 枚举、命令系统与构建验证

| 编号  | 测试项            | 操作                                        | 期望结果                                                  | 当前状态       |
| ----- | ----------------- | ------------------------------------------- | --------------------------------------------------------- | -------------- |
| T0-01 | 编译              | `make clean && make -j4`                    | 生成 `elf/hex/bin`，无错误                                | 通过           |
| T0-02 | WCH-Link 烧录校验 | 使用第 1.2 节 OpenOCD 命令                  | `Programming Finished`、`Verified OK`、`Resetting Target` | 通过           |
| T0-03 | USB 枚举          | 插入目标板 USB；`python host/usb2p.py list` | 出现 `VID:PID=1A86:2035` 的 CDC 端口                      | 通过（COM70）  |
| T0-04 | INFO              | `raw "INFO"`                                | `OK USB2P CH32X035C8T6 CDC ACM MAX=64 CHIP=...`           | 通过           |
| T0-05 | HELP              | `help` 或 `raw "HELP"`                      | 多行帮助，最后一行 `OK END`，不截断                       | 通过（修复后） |
| T0-06 | 能力查询          | `gpio-caps`、`adc-caps`、`pd-status`        | GPIO 仅 `A16-A23`；ADC 1-4；PD 返回结构正确               | 通过           |
| T0-07 | 非法参数/命令     | `GPIO CFG B 0 OUT NONE`；`BOGUS`            | `ERR ARG` / `ERR COMMAND`                                 | 通过           |
| T0-08 | 大小写无关        | `raw "info"`、`raw "GpIo CaPs"`             | 返回正常响应                                              | 待补测         |
| T0-09 | 多命令队列        | 单次写入 `INFO\r\nGPIO CAPS\r\n`            | 按顺序返回两条响应                                        | 待补测         |
| T0-10 | 队列溢出          | 单次写入 10 条 `INFO\r\n`（60 字节）        | 8 条正常响应后追加 `ERR QUEUE_FULL`                       | 待补测         |
| T0-11 | 超长行            | 发送 200 个字符后 CR/LF                     | 返回 `ERR LINE_TOO_LONG`                                  | 待补测         |
| T0-12 | 反复插拔/复位     | 多次 USB 重新枚举并执行 `INFO`              | 每次重新出现 CDC 且命令可用                               | 待补测         |

> 测试记录：首次实测发现 `HELP` 响应长度约 913 字节，而 `User/command.c` 原 `RESPONSE_SIZE=512` 导致响应在 511 字节截断、`OK END` 丢失，上位机报 `Incomplete response`。已将 `RESPONSE_SIZE` 改为 `1024`，重新编译烧录后 `HELP` 正常。

### 4.2 T1 — 8 路 LED（GPIO 输出）

接线：8 颗 LED 阳极经电阻接 `PA16`～`PA23`，阴极接 GND；或按实际模块公共端调整。

| 编号  | 测试项       | 操作                                                | 期望结果                              |
| ----- | ------------ | --------------------------------------------------- | ------------------------------------- |
| T1-01 | 配置输出     | `GPIO CFG A 16 OUT NONE` … `GPIO CFG A 23 OUT NONE` | 全部 `OK`                             |
| T1-02 | 单路翻转     | `GPIO WRITE A 16 1` / `0`，观察 LED；重复至 PA23    | 对应 LED 点亮/熄灭，其它 LED 不受影响 |
| T1-03 | 回读输出状态 | `GPIO WRITE A 16 1` 后 `GPIO READ A 16`             | `OK 1`；写 0 后读 `OK 0`              |
| T1-04 | 流水灯       | 依次点亮 PA16→PA23 再反向                           | 无错位、无相邻串亮                    |
| T1-05 | 全亮/全灭    | 同时写 8 路 1/0                                     | 8 颗 LED 全部响应                     |

示例（Python，避免逐条手工输入）：

```python
import time
from host.usb2p import USB2P

dev = USB2P("COM70")
for pin in range(16, 24):
    dev.require_ok(f"GPIO CFG A {pin} OUT NONE")
    dev.require_ok(f"GPIO WRITE A {pin} 0")

for pin in range(16, 24):
    dev.require_ok(f"GPIO WRITE A {pin} 1")
    time.sleep(0.2)
    dev.require_ok(f"GPIO WRITE A {pin} 0")
dev.close()
```

### 4.3 T2 — 8 路按键（GPIO 输入上拉）

接线：每个按键一端接 `PAx`，另一端接 GND；测试前拆除 LED 或确认引脚不会输出高电平。

| 编号  | 测试项       | 操作                                          | 期望结果                                                   |
| ----- | ------------ | --------------------------------------------- | ---------------------------------------------------------- |
| T2-01 | 配置输入上拉 | `GPIO CFG A 16 IN UP` … `GPIO CFG A 23 IN UP` | 全部 `OK`                                                  |
| T2-02 | 松开状态     | `GPIO READ A 16` … `23`                       | 全部 `OK 1`                                                |
| T2-03 | 单键按下     | 按住对应按键，读取该引脚                      | 按下为 `OK 0`，松开恢复 `OK 1`                             |
| T2-04 | 全键扫描     | 依次按下 8 个按键                             | 每次只有对应引脚为 0，其余为 1                             |
| T2-05 | 下拉配置     | `GPIO CFG A 16 IN DOWN`（浮空）               | `GPIO READ A 16` 为 `OK 0`；`IN NONE` 浮空可读但不保证稳定 |

示例：

```python
from host.usb2p import USB2P

dev = USB2P("COM70")
for pin in range(16, 24):
    dev.require_ok(f"GPIO CFG A {pin} IN UP")
    print(pin, dev.require_ok(f"GPIO READ A {pin}"))
dev.close()
```

### 4.4 T3 — PWM（PA0 / TIM2_CH1）

接线：`PA0` 经限流电阻接 LED 到 GND（或用示波器/逻辑分析仪测 PA0）。

| 编号  | 测试项        | 操作                                                                      | 期望结果                                                      |
| ----- | ------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------- |
| T3-01 | 启动 PWM      | `PWM CFG 1 1000 500`                                                      | `OK`；LED 约 50% 亮度                                         |
| T3-02 | 改占空比      | `PWM DUTY 1 250`、`PWM DUTY 1 750`、`PWM DUTY 1 1000`、`PWM DUTY 1 0`     | `OK`；亮度相应变化，1000 全亮、0 全灭                         |
| T3-03 | 停止          | `PWM STOP 1`                                                              | `OK`；PA0 拉低，LED 熄灭                                      |
| T3-04 | 非法通道/频率 | `PWM CFG 2 1000 500`；`PWM CFG 1 1000001 500`                             | `ERR ARG`                                                     |
| T3-05 | 频率边界      | 示波器测 `PWM CFG 1 1 500`、`PWM CFG 1 1000 500`、`PWM CFG 1 1000000 500` | 频率分别为 1 Hz、1 kHz、1 MHz（周期误差需结合定时器分频计算） |

> 说明：`PWM DUTY` 只允许在 PWM 已启动且通道为 1 时使用，否则返回 `ERR ARG`。

### 4.5 T4 — ADC（PA1～PA4）

接线：`PA1`～`PA4` 分别接 GND、3.3 V 或电阻分压，测试前确认输入电压不超过芯片供电范围。

| 编号  | 测试项     | 操作                                                     | 期望结果                                                    |
| ----- | ---------- | -------------------------------------------------------- | ----------------------------------------------------------- |
| T4-01 | 默认配置   | `adc-caps`                                               | `OK CHANNELS=1-4 RESERVED=NONE VREF=3300mV SAMPLE=11 AVG=1` |
| T4-02 | 配置参数   | `ADC CFG 11 4 3300`                                      | `OK`；`adc-caps` 显示 `SAMPLE=11 AVG=4`                     |
| T4-03 | 接地读取   | `PA1` 接 GND，`ADC READ 1`                               | `RAW` 接近 0，`MV` 接近 0                                   |
| T4-04 | 满量程读取 | `PA1` 接 3.3 V，`ADC READ 1`                             | `RAW` 接近 4095，`MV` 接近 3300                             |
| T4-05 | 多通道扫描 | `ADC SCAN 1 4`                                           | 返回 4 组 `通道:RAW/MV`                                     |
| T4-06 | 非法参数   | `ADC CFG 11 3 3300`；`ADC READ 5`                        | `ERR ARG` / `ERR COMMAND`                                   |
| T4-07 | 平均次数   | `ADC CFG 11 1 3300` 与 `ADC CFG 11 16 3300` 对比稳定读数 | 两者读数一致，平均 16 更稳定                                |

### 4.6 T5 — I2C：SSD1306 OLED + AT24C02

接线：

- `PA13(SCL)`、`PA14(SDA)` 接 OLED 与 AT24C02 的 SCL/SDA；
- SCL/SDA 通过 4.7 kΩ 上拉到 3.3 V（若模块自带强上拉，确认总阻值不过低）；
- `PA13/PA14` 为 `GPIO_PartialRemap1_I2C1`，真机 ACK/读数即验证 remap。

| 编号  | 测试项           | 操作                                                                          | 期望结果                                               |
| ----- | ---------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------ |
| T5-01 | 配置总线         | `I2C CFG 100000`；`I2C CFG 400000`                                            | `OK`                                                   |
| T5-02 | 总线恢复         | `I2C RECOVER`（接好上拉/设备）                                                | `OK`；若总线被拉低可恢复                               |
| T5-03 | OLED 探测        | `I2C XFER 0x3C - 1`                                                           | 返回 OLED 状态/数据字节；无 NACK                       |
| T5-04 | OLED 初始化      | 发送初始化命令流（控制字节 `0x00`，见附录 B）                                 | 屏幕进入显示状态，无 `ERR TIMEOUT`                     |
| T5-05 | OLED 清屏/点阵   | 发送 `0x40` 数据控制字节 + 显存数据写入                                       | 屏幕显示预期全黑/图案                                  |
| T5-06 | EEPROM 探测      | `I2C XFER 0x50 - 1`                                                           | 返回 `OK xx`，无 NACK                                  |
| T5-07 | EEPROM 配置      | `EEPROM CFG 8 20`                                                             | `OK`                                                   |
| T5-08 | EEPROM 写读      | `EEPROM WRITE 0x50 0x00 1 A55A010203040506`，然后 `EEPROM READ 0x50 0x00 1 8` | 返回 `OK A55A010203040506`                             |
| T5-09 | 页边界跨页       | `EEPROM WRITE 0x50 0x0C 1 0102030405060708`，再读 8 字节                      | 写入被拆成 `0x0C..0x0F` 和 `0x10..0x13` 两页，读回一致 |
| T5-10 | 越界保护         | `EEPROM READ 0x50 0xFF 1 2`；`EEPROM WRITE 0x50 0xFF 1 0102`                  | `ERR ARG`                                              |
| T5-11 | 未知地址 NACK    | `I2C XFER 0x33 - 1`（无设备地址）                                             | 返回 `ERR NACK` 或总线错误信息，不应死机               |
| T5-12 | 外部上拉缺失对比 | 拆除上拉后执行 `I2C XFER 0x3C - 1`                                            | 预期 `ERR TIMEOUT`（说明上拉必要）                     |

> 注意：当前固件命令的 I2C 传输单次 TX 最多 64 字节，OLED 显存需分段发送；控制字节 `0x00` 表示命令流，`0x40` 表示数据流。

### 4.7 T6 — SPI / W25Q128

接线：`PA9=MISO`、`PA10=MOSI`、`PA11=SCK`、`PA12=CS` 接 W25Q128 对应引脚，3.3 V 供电，共地。

| 编号  | 测试项        | 操作                                                                | 期望结果                                                                    |
| ----- | ------------- | ------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| T6-01 | 配置 SPI      | `SPI CFG 0 3000000 MSB`                                             | `OK`（实际 48 MHz / 16 = 3 MHz）                                            |
| T6-02 | JEDEC ID      | `FLASH ID`                                                          | `OK EF4018`（W25Q128）                                                      |
| T6-03 | 擦除扇区      | `FLASH ERASE4K 0x001000 CONFIRM`                                    | `OK`（等待内部 ready）                                                      |
| T6-04 | 擦后读取      | `FLASH READ 0x001000 16`                                            | 16 字节全为 `FF`                                                            |
| T6-05 | 页编程        | `FLASH WRITE 0x001000 0102030405060708`，再 `FLASH READ 0x001000 8` | 读回 `0102030405060708`                                                     |
| T6-06 | 跨页保护      | `FLASH WRITE 0x0010FC 0102030405060708`                             | `ERR ARG`（0xFC+8 越过 256 字节页边界）                                     |
| T6-07 | 再次擦除      | `FLASH ERASE4K 0x001000 CONFIRM`，再读                              | 恢复全 `FF`                                                                 |
| T6-08 | 地址边界      | `FLASH READ 0x1000000 1`                                            | 参数超 24-bit 范围，返回错误                                                |
| T6-09 | 无 Flash 基线 | 移除 W25Q128 后 `FLASH ID`                                          | 当前固件可能返回 `OK 000000`（MISO 浮空），仅作基线参考，不建议作为缺失检测 |
| T6-10 | 模式/位序切换 | `SPI CFG 1 1000000 LSB` 后再恢复 `SPI CFG 0 3000000 MSB`            | 命令均 `OK`；W25Q128 仅在 mode 0/3 + MSB 下正常工作，用于检验配置生效       |

### 4.8 T7 — WS2812

当前固件没有专用 WS2812 命令，提供两种验证方式：

#### 方案 A：复用 SPI1 MOSI（无需改固件，单次最多 7 颗）

- 接线：WS2812 `DIN` 接 `PA10(MOSI)`，`VCC` 建议 3.3 V（5 V 供电需电平转换），`GND` 共地；`PA12(CS)` 不需要接 WS2812。
- 原理：SPI 3 MHz（每位 0.333 µs），每个 WS2812 位用 3 个 SPI 位表示：
  - WS 位 `0` → SPI 位 `100`
  - WS 位 `1` → SPI 位 `110`
  - 每个 LED 24 位 GRB，每 LED 占 9 字节；`SPI XFER` 上限 64 字节，即最多 7 颗（63 字节）。
- 操作：
  1. 断开 W25Q128 或确认其 CS 为高（固件空闲时 PA12 为高）。
  2. `SPI CFG 0 3000000 MSB`
  3. 用附录 C 的 `ws2812_spi_bytes()` 生成 GRB 编码字节，执行 `SPI XFER <HEX>`。
  4. 观察 LED 颜色；等待 >50 µs（自然命令间隔已满足）后保持颜色。

| 编号  | 测试项   | 操作                                        | 期望结果                                       |
| ----- | -------- | ------------------------------------------- | ---------------------------------------------- |
| T7-01 | 单颗红色 | 发送 1 颗 GRB=`00 10 00`（亮度 0x10）的编码 | 第 1 颗显示红色                                |
| T7-02 | 单颗绿色 | 发送 GRB=`10 00 00`                         | 第 1 颗显示绿色                                |
| T7-03 | 单颗蓝色 | 发送 GRB=`00 00 10`                         | 第 1 颗显示蓝色                                |
| T7-04 | 7 颗链式 | 发送 7 颗不同颜色                           | 颜色顺序与数据一致，无错位                     |
| T7-05 | 8 颗限制 | 尝试发送 8 颗（72 字节）                    | 当前协议超 64 字节限制，需改固件或增加专用命令 |

#### 方案 B：PA0/TIM2_CH1 专用 WS2812 命令（待实现）

- 接线：WS2812 `DIN` 接 `PA0`。
- 需要新增固件命令（建议 `WS2812 WRITE <GRB_HEX>`），使用 TIM2_CH1 800 kHz PWM 逐位输出并生成 >50 µs 低电平复位；与 `PWM CFG 1` 互斥。
- 在实现前，PA0 仅用于 T3 的普通 PWM 测试。

### 4.9 T8 — USART3 / RS-485 / ISO7816 原型

接线：`PB3(TX)` 与 `PB4(RX)` 短接做回环；`PB5(DE)` 可接 LED+电阻或示波器；PB6/PB7 仅 NORMAL 流控使用。

| 编号  | 测试项         | 操作                                                                   | 期望结果                                                                          |
| ----- | -------------- | ---------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| T8-01 | 默认状态       | `UART STATUS`                                                          | `MODE=NORMAL BAUD=115200 DATA=8 PARITY=0 STOP=1 FLOW=NONE DE=0 RS485=AUTO CK=OFF` |
| T8-02 | 8N1 回环       | `UART CFG 115200 8 N 1`；`UART WRITE 55AA0102`；`UART READ 4`          | 返回 `OK 55AA0102`                                                                |
| T8-03 | 校验位格式     | `UART CFG 115200 8 E 1`、`8 O 1`，分别回环                             | 命令均 `OK`，回环数据一致                                                         |
| T8-04 | 停止位         | `UART CFG 115200 8 N 2`，回环                                          | 数据一致                                                                          |
| T8-05 | 错误状态       | `UART ERRORS`；`UART ERRORS CLEAR`                                     | 返回 `OK PE=.. FE=.. NE=.. ORE=..`                                                |
| T8-06 | RS-485 手动 DE | `UART MODE RS485`；`UART RS485 MANUAL`；`UART DE 1`/`0`；`UART STATUS` | `DE=1/0` 状态变化，PB5 电平变化                                                   |
| T8-07 | RS-485 自动 DE | `UART RS485 AUTO`；`UART WRITE 55AA`                                   | PB5 在发送期间拉高、发送完成释放；`UART STATUS` 中 `CK=DE`                        |
| T8-08 | 模式互斥       | `UART MODE NORMAL` 后 `UART DE 1`；`UART FLOW RTSCTS` 在 RS485 下执行  | 返回 `ERR UNSUPPORTED` 等预期错误                                                 |
| T8-09 | ISO 配置       | `ISO CFG 9600 DIRECT`；`ISO CFG 9600 INVERSE`                          | 前一命令 `OK`，`INVERSE` 返回 `ERR UNSUPPORTED`                                   |
| T8-10 | ISO APDU 原型  | `ISO CFG 9600 DIRECT` 后 `ISO APDU 00A4040000`（无卡）                 | 预期超时/无响应；仅验证命令入口，不作为完整智能卡测试                             |

> 当前固件不支持真正的 9-bit 数据帧；`ISO7816` 仅为 direct-convention T=0 字节传输原型，不含 ATR、procedure byte、卡电源/复位等。

### 4.10 T9 — USB-PD（阻塞项）

| 编号  | 测试项         | 操作                                                        | 期望结果                                                                                                      |
| ----- | -------------- | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| T9-01 | 空载状态       | 不接 PD 源，`PD STATUS`                                     | 当前基线返回 `CONNECTED=1 STATE=0 CC=1 PDO_COUNT=0 CONTRACT=0`；这是 SDK 例程浮空 CC 的行为，不能判定为已连接 |
| T9-02 | 接入 PD Source | 按硬件要求接 CC1/CC2 与 5.1 kΩ Rd、保护电路后接入 PD 充电器 | `CONNECTED=1`、`PDO_COUNT` 增加、`PD PDO` 返回电压/电流列表                                                   |
| T9-03 | 请求 5 V       | 接入后观察状态机                                            | 固件只请求第一个 PDO（通常 5 V），`CONTRACT=1`                                                                |
| T9-04 | 拔出检测       | 拔掉 PD 源                                                  | 当前 SDK 例程未实现可靠 VBUS 拔出检测，记录行为并作为硬件改进项                                               |

> 当前可用器件中没有 USB-C PD 源/CC 保护电路，T9-02～T9-04 需要额外硬件，暂标记阻塞。

### 4.11 T10 — 异常与边界

| 编号   | 测试项         | 操作                                      | 期望结果                      |
| ------ | -------------- | ----------------------------------------- | ----------------------------- |
| T10-01 | 保留 GPIO      | `GPIO CFG B 0 OUT NONE`；`GPIO READ A 15` | `ERR ARG`                     |
| T10-02 | 非法 GPIO 引脚 | `GPIO CFG A 24 OUT NONE`                  | `ERR COMMAND`（参数解析失败） |
| T10-03 | 非法 ADC 通道  | `ADC READ 5`                              | `ERR COMMAND`                 |
| T10-04 | 非法 PWM       | `PWM CFG 2 1000 500`                      | `ERR ARG`                     |
| T10-05 | 非法十六进制   | `UART WRITE ABC`（奇数位）                | `ERR COMMAND`                 |
| T10-06 | 非法 I2C 地址  | `I2C XFER 0x80 - 1`                       | `ERR COMMAND`（地址超 7-bit） |
| T10-07 | 长数据截断     | 发送超过 64 字节 HEX 的 `UART WRITE`      | `ERR COMMAND`，不得越界       |
| T10-08 | 空命令/仅换行  | 发送 `\r\n`                               | 无响应/忽略，不进入异常       |

---

## 5. 推荐执行顺序

1. **T0**：确认编译、烧录、USB 枚举和命令系统（已完成）。
2. **T1 / T2**：PA16～PA23 先 LED 输出，后按键输入；确认 GPIO AF 和方向配置。
3. **T3**：PA0 PWM 用 LED 亮度验证；有条件用示波器测频率。
4. **T5**：接好 I2C 上拉，先探测 `0x3C`/`0x50`，再测 OLED 和 AT24C02 页边界。
5. **T6**：接 W25Q128，确认 `FLASH ID=EF4018` 后做擦/写/读。
6. **T7**：先用方案 A 通过 `PA10` 验证 WS2812 颜色；确认需要 8 颗时再决定是否实现 PA0 专用命令。
7. **T4**：ADC 用 GND/3.3 V/分压做端点及中间值验证。
8. **T8**：PB3-PB4 回环验证 UART；有条件再测 PB5 DE 波形。
9. **T9**：等待 USB-C PD 源及 CC/Rd 硬件后执行；当前标记阻塞。
10. **T10**：补充边界和异常用例，形成回归记录。

### 5.1 快速测试脚本

只需指定 COM 口即可按 T0～T10 顺序执行自动检查，未接外设的项会标记为 `SKIP`：

```bash
python host/hw_quick_test.py COM70
```

只运行指定测试编号（可为单个或多个，逗号分隔）：

```bash
python host/hw_quick_test.py COM70 --tests T1
python host/hw_quick_test.py COM70 --tests T0,T3,T6
python host/hw_quick_test.py COM70 --list-tests
```

需要自动确认 EEPROM/Flash 写入及 WS2812 发送步骤时可加 `--yes`：

```bash
python host/hw_quick_test.py COM70 --yes
```

LED、按键、OLED、WS2812 等需要人工观察的项目会在输出中提示，并由操作者确认结果。

---

## 6. 当前实测记录（2026-12-19）

### 6.1 已通过

| 项目             | 结果                                                                                               |
| ---------------- | -------------------------------------------------------------------------------------------------- |
| 编译             | `text=30376`、`data=256`、`bss=5540`，无编译错误                                                   |
| 主机单元测试     | `Ran 10 tests ... OK`                                                                              |
| OpenOCD 烧录     | `WCH-LinkE mode:RV version 2.23`、`device id = 0x8c80abcd`、`flash size = 62kbytes`、`Verified OK` |
| USB 枚举         | `COM70`，`USB VID:PID=1A86:2035 SER=CH32X035`                                                      |
| INFO             | `OK USB2P CH32X035C8T6 CDC ACM MAX=64 CHIP=0x03510611`                                             |
| GPIO CAPS        | `OK PORTS=A AVAILABLE=A16-A23 RESERVED=ALL_EXCEPT_A16-A23`                                         |
| ADC CAPS         | `OK CHANNELS=1-4 RESERVED=NONE VREF=3300mV SAMPLE=11 AVG=1`                                        |
| GPIO 输入上拉    | `GPIO CFG A 16 IN UP` 后 `GPIO READ A 16` = `OK 1`                                                 |
| GPIO 输出回读    | 写 1 读 `OK 1`，写 0 读 `OK 0`                                                                     |
| ADC 扫描（浮空） | `OK 1:15/12 2:4/3 3:3/2 4:338/272`（浮空基线，接线后按预期值判定）                                 |
| PWM              | `PWM CFG 1 1000 500`、`PWM DUTY 1 250`、`PWM STOP 1` 均 `OK`                                       |
| UART             | `STATUS`/`CFG`/`ERRORS`/`MODE RS485`/`RS485 MANUAL`/`DE` 均正常响应                                |
| SPI 配置         | `SPI CFG 0 1000000 MSB` = `OK`；无 Flash 时 `FLASH ID` = `OK 000000`（基线）                       |
| 非法命令/参数    | 返回 `ERR ARG` / `ERR COMMAND`                                                                     |
| HELP             | 修复 `RESPONSE_SIZE` 后完整返回并以 `OK END` 结束                                                  |

### 6.2 发现并修复的问题

| 问题          | 现象                                                                            | 根因                                                             | 修复                                                     |
| ------------- | ------------------------------------------------------------------------------- | ---------------------------------------------------------------- | -------------------------------------------------------- |
| HELP 响应截断 | `host/usb2p.py help` 报 `Incomplete response`；裸读只收到 511 字节，无 `OK END` | `User/command.c` 中 `RESPONSE_SIZE=512`，而 HELP 全文约 913 字节 | 将 `RESPONSE_SIZE` 改为 `1024`，重新编译、烧录并验证通过 |

### 6.3 待接线后测试

- T1 8 路 LED 实际亮灭
- T2 8 路按键实际按下/松开
- T3 PWM 实测频率/占空比（示波器）
- T4 ADC 接 GND/3.3 V/分压
- T5 OLED 与 AT24C02 实际 ACK、读写、页边界
- T6 W25Q128 `FLASH ID=EF4018` 及擦写读
- T7 WS2812 颜色/链路，以及是否新增 PA0 专用命令
- T8 UART 回环和 RS-485 DE 波形
- T9 USB-PD（需额外硬件）
- T0-08～T0-12 队列/超长行/反复插拔

---

## 7. 已知边界与阻塞项

1. **USB-PD**：当前 SDK sink 示例没有可靠 VBUS 拔出检测；`PD STATUS` 在 CC 浮空时会显示 `CONNECTED=1`。完整 PD 验证需要外部 CC/Rd/保护电路和 PD 源。
2. **WS2812**：当前协议没有专用 WS2812 命令；方案 A 受 `USB2P_MAX_TRANSFER=64` 限制最多 7 颗，方案 B 需要新增 PA0/TIM2_CH1 命令。
3. **PA16～PA23**：LED 与按键不能同时作为输出/输入安全共存，必须分时或分组验证。
4. **I2C**：必须有外部上拉；无上拉时 `I2C RECOVER` 返回 `ERR TIMEOUT`。`GPIO_PartialRemap1_I2C1` 映射以实际 OLED/EEPROM ACK 为准。
5. **SPI1 remap**：`FLASH ID=EF4018` 是 `GPIO_PartialRemap2_SPI1` 真机有效的判据。
6. **UART/ISO**：HEX 协议只支持 8 数据位；ISO-7816 仅为 direct T=0 字节原型，缺少卡电源、RST、ATR、procedure byte 等。
7. **Flash 缺失检测**：MISO 浮空时 `FLASH ID` 可能返回 `OK 000000`，不能仅凭返回值判定芯片存在；应结合 `EF4018` 或全 `FF` 擦除特征判断。
8. **EEPROM 型号**：按 AT24C02 配置页大小 8、地址宽度 1；若实际为其他容量/页大小，需修改 `EEPROM CFG`。

---

## 8. 附录

### 附录 A：常用上位机命令

```bash
python host/usb2p.py --port COM70 info
python host/usb2p.py --port COM70 raw "HELP"
python host/usb2p.py --port COM70 gpio-caps
python host/usb2p.py --port COM70 gpio-cfg A 16 OUT NONE
python host/usb2p.py --port COM70 gpio-write A 16 1
python host/usb2p.py --port COM70 gpio-read A 16
python host/usb2p.py --port COM70 adc-config 11 4 3300
python host/usb2p.py --port COM70 adc-scan 1 4
python host/usb2p.py --port COM70 pwm-config 1 1000 500
python host/usb2p.py --port COM70 pwm-duty 1 250
python host/usb2p.py --port COM70 pwm-stop 1
python host/usb2p.py --port COM70 uart-config 115200 8 N 1
python host/usb2p.py --port COM70 uart-write 55AA0102
python host/usb2p.py --port COM70 uart-read 4
python host/usb2p.py --port COM70 i2c-config 100000
python host/usb2p.py --port COM70 i2c-xfer 0x3c - 1
python host/usb2p.py --port COM70 eeprom-config 8 20
python host/usb2p.py --port COM70 eeprom-write 0x50 0x00 1 A55A010203040506
python host/usb2p.py --port COM70 eeprom-read 0x50 0x00 1 8
python host/usb2p.py --port COM70 spi-config 0 3000000 MSB
python host/usb2p.py --port COM70 flash-id
python host/usb2p.py --port COM70 flash-erase4k 0x001000
python host/usb2p.py --port COM70 flash-write 0x001000 0102030405060708
python host/usb2p.py --port COM70 flash-read 0x001000 8
python host/usb2p.py --port COM70 pd-status
python host/usb2p.py --port COM70 pd-pdo
```

### 附录 B：SSD1306 初始化参考序列

通过 `I2C XFER 0x3C 00<命令HEX> 0` 发送命令流（控制字节 `0x00`）。常见 128×64 初始化序列：

```text
AE
D5 80
A8 3F
D3 00
40
8D 14
20 00
A1
C8
DA 12
81 CF
D9 F1
DB 40
A4
A6
AF
```

合并为一条命令（不超过 64 字节）：

```text
I2C XFER 0x3C 00AED580A83FD300408D142000A1C8DA1281CFD9F1DB40A4A6AF 0
```

清屏（水平寻址模式，写入 128×64 全 0）：

```text
I2C XFER 0x3C 0021007F220007 0
```

随后分多次发送数据流，每次 `0x40` + 最多 63 字节 `00`，直到 1024 字节写完。示例：

```python
from host.usb2p import USB2P

dev = USB2P("COM70")
dev.require_ok("I2C CFG 100000")
dev.require_ok("I2C XFER 0x3C 0021007F220007 0")
remaining = 1024
while remaining:
    chunk = min(remaining, 63)
    payload = "40" + "00" * chunk
    dev.require_ok(f"I2C XFER 0x3C {payload} 0")
    remaining -= chunk
dev.close()
```

> 若模块地址为 `0x3D`，将上述 `0x3C` 替换为 `0x3D`。若屏幕无显示，检查上拉、供电、地址（SA0）及初始化序列。

### 附录 C：WS2812 SPI 编码示例

```python
from host.usb2p import USB2P

def ws2812_spi_bytes(grb: bytes) -> bytes:
    """将 WS2812 GRB 字节扩展为 3 MHz SPI 位流：0->100, 1->110。"""
    out = bytearray()
    acc = 0
    bits = 0
    for byte in grb:
        for i in range(7, -1, -1):
            pattern = 0b110 if ((byte >> i) & 1) else 0b100
            acc = (acc << 3) | pattern
            bits += 3
            while bits >= 8:
                bits -= 8
                out.append((acc >> bits) & 0xFF)
                acc &= (1 << bits) - 1
    if bits:
        out.append((acc << (8 - bits)) & 0xFF)
    return bytes(out)

dev = USB2P("COM70")
dev.require_ok("SPI CFG 0 3000000 MSB")
# 7 颗以内：GRB 顺序，每颗 3 字节
grb = bytes([0x10, 0x00, 0x00,  0x00, 0x10, 0x00,  0x00, 0x00, 0x10])
dev.require_ok("SPI XFER " + ws2812_spi_bytes(grb).hex().upper())
dev.close()
```

### 附录 D：按键扫描示例

```python
import time

from host.usb2p import USB2P

dev = USB2P("COM70")
for pin in range(16, 24):
    dev.require_ok(f"GPIO CFG A {pin} IN UP")
for _ in range(20):
    states = [dev.require_ok(f"GPIO READ A {pin}") for pin in range(16, 24)]
    print(" ".join(s.replace("OK ", "") for s in states))
    time.sleep(0.1)
dev.close()
```
