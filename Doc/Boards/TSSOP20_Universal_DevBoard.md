# TSSOP20 通用最小开发板设计（含 CH32X033F8P6）

> 本文是 `20PIN 小药丸` 兼容板系列的统一载体设计：新增 **CH32X033F8P6**，
> 并给出一个“固定骨架 + 选贴外设”的通用最小开发板方案，兼容表格里的
> 8051 小药丸 / STM8 / CH32V002 / HC32 / CX32 / PY32 / HK32 / CH32X033 等
> 20 脚 MCU。

---

## 1. 结论先行

1. **CH32X033F8P6 的 TSSOP20 引脚以 `CH32X035DS0.PDF` 的 `表2-2 CH32X033引脚定义`
   和官方 EVT 原理图 `CH32X033F-R0.SchDoc` 为准**（见第 2 节）。
2. 仓库和知识库里已有的三处 CH32X033 引脚资料是**错的**（见第 3 节）。本系列用
   独立工程落地正确引脚，不修改 N1_Console。
3. 所有 20 脚 MCU 共用的“固定骨架”是：**4 脚 NRST、7 脚 GND、9 脚 VDD、
   18 脚 SWCLK/SWIM**；其余功能用 **0R 电阻/选贴（DNP）** 切换（见第 6、7 节）。
4. 落地方式：**每个型号一个独立工程**（见第 11 节），第一个是 `CH32X033_TSSOP20`。

---

## 2. CH32X033F8P6 官方 TSSOP20 引脚

来源：`Doc/DS/CH32X035DS0.PDF`（V2.1）表 2-2；已用官方评估板原理图
`CH32X035EVT/PUB/SCHPCB/CH32X033F8P6-R0/CH32X033F-R0.SchDoc` 逐一核对。

| 脚  | 名称        | 合封 / 备注                           |
| --- | ----------- | ------------------------------------- |
| 1   | PA6         | SPI1_MISO / T3C1 / ADC6               |
| 2   | PA7 = PB0   | 内部短接合封（注 10）                 |
| 3   | PB1         | USART4_RX / ADC9                      |
| 4   | PB7         | **RST 功能脚**，默认 GPIO，可用作复位 |
| 5   | PC16 = PC11 | USB D−（注 4）                        |
| 6   | PC17 = PC10 | USB D+，**BOOT 检测脚**（注 8）       |
| 7   | GND         | 电源                                  |
| 8   | PC18        | **SWDIO / DIO**，PIOC_IO0             |
| 9   | VDD         | 电源                                  |
| 10  | PA9         | 通用 IO（可重映射 USART4_RX）         |
| 11  | PA11        | I2C1_SDA / C2P1                       |
| 12  | PA10        | I2C1_SCL                              |
| 13  | PC3         | ADC13 / TIM                           |
| 14  | PA0         | ADC0                                  |
| 15  | PA1         | ADC1                                  |
| 16  | PA2         | USART2_TX / ADC2                      |
| 17  | PA3         | USART2_RX / ADC3                      |
| 18  | PC19        | **SWCLK / DCK**，PIOC_IO1             |
| 19  | PA4         | SPI1_CS                               |
| 20  | PA5         | SPI1_SCK                              |

官方数据手册关键脚注：

- **注 8**：`PC17` 是 BOOT 检测脚，上电时 PC17 为高则进入 BOOT（USB ISP）区。
- **注 10**：CH32X033F8P6 的 `PA7` 与 `PB0` 内部短接合封，禁止两个 IO 同时配成输出。
- **注 4**：`PC16` 与 `PC11`、`PC17` 与 `PC10` 内部短接合封，同样禁止同组双输出。
- **注 9**：I2C 若用 PC16 需外加上拉（本设计 I2C 用 PA10/PA11，不涉及）。

CH32X033F8P6 的天然外设分组（方便布线）：

| 外设   | 引脚                                                          |
| ------ | ------------------------------------------------------------- |
| USB FS | PC16(pin5) / PC17(pin6)                                       |
| SWD    | PC18(pin8) / PC19(pin18)                                      |
| USART2 | PA2(pin16) / PA3(pin17)                                       |
| I2C1   | PA10(pin12) / PA11(pin11)                                     |
| SPI1   | CS=PA4(pin19)、SCK=PA5(pin20)、MISO=PA6(pin1)、MOSI=PA7(pin2) |
| ADC    | PA0/PA1/PA2/PA3/PA4/PA5/PA6/PA7、PB1、PC3                     |

> 注意：CH32X033 的 SPI1 位于 pin1/2/19/20（和 LED、TX、KEY 重叠），
> 而“HC32/CX32/PY32 类”的 SPI 在 pin10–15。**SPI 无法在两类芯片间共用同一组脚**，
> 这正是需要选贴的点之一。

---

## 3. 已发现的三处引脚错误（需修正）

| 位置                                                                      | 现状                                   | 问题                                                                                     |
| ------------------------------------------------------------------------- | -------------------------------------- | ---------------------------------------------------------------------------------------- |
| `CH32X035EVT/EXAM/APPLICATION/N1_Console/HARDWARE.md` §6 TSSOP20 表       | 1=PB12, 2=PC14, 3=PC15, 5=PC1, 6=PA0 … | 错用了 `表2-1` 的 TSSOP20 列；该列无第 4 脚，且不是 CH32X033 的真实引脚                  |
| `CH32X035EVT/EXAM/APPLICATION/N1_Console*/User/board_config.h` TSSOP20 宏 | 按键/蜂鸣器/NOR 都按上表分配           | 与真实引脚不符，TSSOP20 固件会全部错位（USB 的 PC16/PC17 除外）                          |
| 知识库 `01-Areas/ESE/MCU/TSSOP20.xlsx` 的 `CH32X033` 表                   | 1–9 脚正确，10–20 脚是 CH32V003 的复制 | 10 脚应为 PA9、11=PA11、12=PA10、14=PA0、15=PA1、16=PA2、17=PA3、18=PC19、19=PA4、20=PA5 |

根因：CH32X035 数据手册里 `表2-1` 的 TSSOP20 列并不等于 CH32X033 的引脚
（CH32X035 本身没有 TSSOP20 封装），CH32X033 的引脚在 `表2-2`。早期笔记误用
`表2-1` 的列，又在 xlsx 里把 CH32V003 的 10–20 脚复制过来。

> 本系列不修改 N1_Console；以上错误仅供核对，正确引脚见第 2 节与各独立工程的
> `board_config.h`。

---

## 4. 通用板的“固定骨架”

所有列入兼容表的 MCU 都满足：

| 脚  | 通用功能   | 说明                                                            |
| --- | ---------- | --------------------------------------------------------------- |
| 4   | NRST       | 10k 上拉 + 100nF 对地 + 复位按键（CH32X033 用 PB7 的 RST 功能） |
| 7   | GND        | 完整地平面，地测试点                                            |
| 9   | VDD        | LDO 3.3V（可选贴旁路 5V）                                       |
| 18  | SWCLK/SWIM | 调试时钟，几乎全部芯片都在 18 脚                                |

调试数据脚（SWDIO）在不同芯片分两组，用 0R 选贴：

- **8 脚**：CH32X033、N76E003/CA51/CIUF003/PY32F002B（8051 小药丸类）
- **17 脚**：CH32V002、HC32/CW32、CX32L003、PY32F003
- 例外：HK32F0301M 的 SWD 在 2 脚(SWDIO)/11 脚(SWCLK)，只能走排针跳线。

---

## 5. 全型号兼容矩阵

以“板型分组”列（同组内各芯片引脚位置一致，名称不同）：

| 脚  | 通用功能   | 8051小药丸¹ | STM8S003  | CH32V002   | HC32/CW32²  | CX32L003   | PY32F003    | HK32F0301M     | CH32X033F8P6  |
| --- | ---------- | ----------- | --------- | ---------- | ----------- | ---------- | ----------- | -------------- | ------------- |
| 1   | LED        | P05         | PD4       | PD4        | PA00        | PD4        | PF1         | PD4            | PA6           |
| 2   | TX         | P06         | PD5       | PD5        | PA01        | PD5        | PA2         | PD5(**SWDIO**) | PA7=PB0       |
| 3   | RX         | P07         | PD6       | PD6        | PA02        | PD6        | PA3         | PD6            | PB1           |
| 4   | NRST       | P20         | NRST      | NRST/PA0   | PB00        | NRST       | PA4         | NRST           | PB7/RST       |
| 5   | IO         | P30         | PA1       | PA1        | PA03        | PA1        | PB0         | PA1            | PC16(DM)      |
| 6   | IO         | P17         | PA2       | PA2        | PA04        | PA2        | PB1         | PA2            | PC17(DP/BOOT) |
| 7   | GND        | VSS         | VSS       | VSS        | VSS         | VSS        | VSS         | VSS            | GND           |
| 8   | SWDIO/VCAP | P16(SWDIO)  | VCAP      | PD0        | VCAP        | VCAP       | PB2         | VCAP           | PC18(SWDIO)   |
| 9   | VDD        | VDD         | VDD       | VDD        | VDD         | VDD        | VDD         | VDD            | VDD           |
| 10  | SPI_CS     | P15         | PA3       | PC0        | PA05        | PA3        | PA9         | PA3            | PA9           |
| 11  | OSC32_IN   | P14         | PB5       | PC1        | PA06        | PB5        | PA10        | PB5(SWCLK)     | PA11          |
| 12  | OSC32_OUT  | P13         | PB4       | PC2        | PA07        | PB4        | PA11        | PB4            | PA10          |
| 13  | MISO       | P12         | PC3       | PC3        | PA08        | PC3        | PA12        | PC3            | PC3           |
| 14  | MOSI       | P11         | PC4       | PC4        | PA09        | PC4        | PA15        | PC4            | PA0           |
| 15  | SCK        | P10         | PC5       | PC5        | PA10        | PC5        | PB3         | PC5            | PA1           |
| 16  | IO         | P00         | PC6       | PC6        | PA11        | PC6        | PB4         | PC6            | PA2(TX2)      |
| 17  | SWDIO      | P01         | PC7       | PC7(SWDIO) | PA13(SWDIO) | PC7(SWDIO) | PA14(SWDIO) | PC7            | PA3(RX2)      |
| 18  | SWCLK      | P02         | PD1(SWIM) | PD1        | PA14(SWCLK) | PD1(SWCLK) | PA13(SWCLK) | PD1            | PC19(SWCLK)   |
| 19  | IO         | P03         | PD2       | PD2        | PA15        | PD2        | PA7         | PD2            | PA4(CS)       |
| 20  | KEY        | P04         | PD3       | PD3        | PA12        | PD3        | PF0         | PD3            | PA5(SCK)      |

¹ `8051小药丸`：N76E003、CA51F005T3、CIUF003、PY32F002B（同名位置，引脚名不同）。
² `HC32/CW32`：HC32L021、CIU32L030、CW32L010。

结论：

- **完全共用**：pin4(NRST)、pin7(GND)、pin9(VDD)、pin18(SWCLK)。
- **共用但需选贴**：pin8（SWDIO 或 VCAP）、pin17（SWDIO 或 IO）、
  pin10–15（SPI 仅 HC32/CX32/PY32 类）、pin5/6（USB 仅 CH32X033）。
- **硬冲突**：CH32X033 的 SPI1 在 pin1/2/19/20，与 LED/TX/KEY 重叠，SPI Flash 对
  CH32X033 不贴；HK32F0301M 的 SWD 在 pin2/pin11，与 TX/OSC32_IN 冲突。

---

## 6. 通用最小开发板原理设计（文本原理图）

### 6.1 电源

```text
USB-C J1
  VBUS ── F1(500mA 自恢复) ──+── 5V ── U2(HT7533-3.3) ── VDD(9脚)
                             |              │              │
                             +── [0R 旁路，选贴] ──────────┘   (5V 直供场景)
  CC1 ── 5.1k ── GND
  CC2 ── 5.1k ── GND
  GND ── GND

VDD ── C1 100nF ── GND   (每 VDD 脚就近)
VDD ── C2 10uF  ── GND
```

- 默认 **3.3V**（官方 EVB 用 HT7533；USB 场景 3.0–5.3V 内均可用）。
- 5V 场景（STM8/N76E003 等 5V 全速）把 LDO 拆掉、焊 0R 旁路；CH32X033 也支持 5V。
- `VDD` 与 `5V` 之间预留电流测量 0R/跳线。

### 6.2 复位

```text
NRST(pin4) ── R2 10k ── VDD
           ├── C3 100nF ── GND
           └── S1(RST 按键) ── GND
```

- CH32X033：PB7 需要使能 RST 功能后才是复位脚；8051/STM8 天然是 NRST。

### 6.3 调试接口（6 脚 2.54 排针）

```text
SWD_HEADER: [VDD] [GND] [NRST] [SWDIO] [SWCLK] [SWIM/RX]
  SWDIO ← R_SWDIO_8(0R, pin8)   ← 8051小药丸 / CH32X033
  SWDIO ← R_SWDIO_17(0R, pin17) ← CH32V002 / HC32 / CX32 / PY32F003
  SWCLK ← pin18（固定）
  NRST  ← pin4
```

- STM8 的 SWIM 用 pin18（单线）；CH32V002 的 SWIM/SWD 也是 pin18。
- HK32F0301M：SWDIO=pin2、SWCLK=pin11，用两根杜邦线从排针接出即可。

### 6.4 USB（选贴，仅 CH32X033 等带 USB 的型号）

```text
pin5(PC16) ── R 22R ──+── D−
pin6(PC17) ── R 22R ──+── D+
USB J1 上 ── U3(CH412K ESD) 对 GND 保护 D+/D−
BOOT: pin6(PC17) ── S4(BOOT 按键) ── GND   (选贴)
```

- 其余 20 脚 MCU 无 USB 时，pin5/6 作为普通 IO 引出，不贴 USB 通路。

### 6.5 LED / 按键

```text
pin1 ── R_LED(1k) ── LED(PWR 可选) ── GND    (低有效，选贴)
VDD  ── R 1k ── LED(POWER) ── GND             (电源指示，固定)
pin20 ── S2(KEY 按键) ── GND                  (选贴，内部上拉)
```

### 6.6 UART 排针

```text
UART_HEADER: [TX(pin2)] [RX(pin3)] [GND] [VDD]
  5V MCU 时串接电平转换（如 2×NMOS 双向电平转换，选贴），3.3V MCU 直连。
```

- CH32X033：TX 用 PA7(USART1_TX 重映射)、RX 用 PB1(USART4_RX)；或直接用
  pin16/17 的 USART2 引到扩展排针。

### 6.7 SPI Flash（选贴，仅 HC32/CX32/PY32 类）

```text
U6 W25Q32(SOP-8): CS=pin10, SCK=pin15, MISO=pin13, MOSI=pin14
pin10 ── R 10k ── VDD   (CS 上拉)
```

- CH32X033 / 8051 小药丸不贴：CH32X033 的 SPI1 在 pin1/2/19/20，8051 类无此 SPI 位置。

### 6.8 32.768kHz 晶振（选贴）

```text
pin11 ── X1(32.768k) ── pin12
pin11 ── C 12pF ── GND
pin12 ── C 12pF ── GND
```

- 默认用内部 RC，不贴；需要 RTC/低功耗时按芯片选贴（CH32X033 无此晶振脚，不贴）。

---

## 7. 选贴（DNP）清单

| 位号                          | 默认   | 说明                                      |
| ----------------------------- | ------ | ----------------------------------------- |
| U2 HT7533                     | 贴     | 3.3V LDO；5V 直供时 DNP 并焊 0R 旁路      |
| R_BYPASS 0R                   | DNP    | 5V 直供时贴                               |
| R_SWDIO_8 0R                  | 按芯片 | 8051 小药丸 / CH32X033 贴                 |
| R_SWDIO_17 0R                 | 按芯片 | CH32V002 / HC32 / CX32 / PY32F003 贴      |
| C_VCAP 1uF(pin8)              | 按芯片 | STM8/HC32/CX32/HK32 贴；CH32X033/8051 DNP |
| USB 通路(22R×2+CH412K+5.1K×2) | DNP    | 仅 CH32X033 贴                            |
| S4 BOOT 按键(pin6)            | DNP    | 仅 CH32X033 贴                            |
| U6 W25Q32 + R10 10k           | DNP    | 仅 HC32/CX32/PY32 类贴                    |
| X1 32.768k + 2×12pF           | DNP    | 需要 RTC 时贴（CH32X033 无此脚，不贴）    |
| UART 电平转换                 | DNP    | 5V MCU 贴，3.3V MCU DNP                   |
| R_LED 1k(pin1)                | 贴     | 所有芯片 pin1 都是 GPIO，可固定贴         |
| RST 电路(R2 10k/C3 100nF/S1)  | 贴     | 固定                                      |

---

## 8. BOM（通用板基准）

| 位号     | 器件   | 规格                | 封装      | 备注                    |
| -------- | ------ | ------------------- | --------- | ----------------------- |
| U1       | MCU    | 各 20 脚型号        | TSSOP20   | 兼容表任选              |
| U2       | LDO    | HT7533-3.3          | SOT-89    | 500mA，选贴             |
| U3       | ESD    | CH412K              | SOT-23-6? | USB 保护，选贴          |
| U6       | NOR    | W25Q32              | SOP-8     | SPI Flash，选贴         |
| F1       | 保险丝 | 500mA 自恢复        | 1206      | 固定                    |
| X1       | 晶振   | 32.768kHz           | 3.2×1.5   | 选贴                    |
| LED×2    | 发光管 | 0805                | 0805      | PWR + 用户              |
| R        | 电阻   | 22R/1k/4.7k/10k/0R  | 0402/0603 | 见选贴表                |
| C        | 电容   | 100nF/10uF/1uF/12pF | 0402/0603 | 去耦/复位/VCAP/晶振     |
| J1       | 连接器 | USB-C 16P           | —         | 供电 + 下载（CH32X033） |
| P1/P2    | 排针   | 8×2 双排            | 2.54      | 两侧引出全部 20 脚      |
| S1/S2/S4 | 按键   | 轻触 6×6            | —         | RST / KEY / BOOT        |

---

## 9. 落地与检查清单

1. 每个独立工程用第 2 节正确引脚（第 3 节三处旧资料不沿用，N1_Console 维持原样）。
2. 画板时 **4/7/9/18 四脚硬连**，其余按第 7 节选贴表做 0R 选择。
3. 每个兼容 MCU 出独立引脚表；烧录前核对 `VDD/GND/NRST/下载脚` 四者完全一致。
4. 下载口不被 LED/按键等外设强拉；量产夹具要 Vref、GND、NRST、模式脚。
5. CH32X033 的 BOOT（PC17 高电平进 USB ISP）要留按键或跳线，作为救砖路径。
6. 丝印标注方向与引脚 1 号，排针防反插。

---

## 10. 与现有笔记的关系

- `01-Areas/ESE/MCU/TSSOP20兼容MCU小板设计.md`：本文是其“参数级”落地版。
- `01-Areas/ESE/MCU/开发板电源复位与量产检查清单.md`、`开发板调试下载与启动配置设计.md`：
  电源/复位/下载的通用规范直接复用。
- 官方 EVT 参考板：`CH32X035EVT/PUB/SCHPCB/CH32X033F8P6-R0/`（HT7533 + CH412K + 500mA 保险丝 + 双 8×2 排针）。
- 第一个落地工程：`CH32X035EVT/EXAM/APPLICATION/CH32X033_TSSOP20/`（见第 11 节）。

---

## 11. 工程落地策略（每个型号一个独立工程）

兼容表里的每个型号各建一个独立工程，**本文件是兼容性总文档，各工程的
`HARDWARE.md` 是单芯片落地版**。

```text
CH32X035EVT/EXAM/APPLICATION/
├── CH32X033_TSSOP20/      ← 第一个，已落地
└── <下一型号>_TSSOP20/    ← 后续按同结构新增
```

### 11.1 WCH RISC-V 芯片（CH32X033 / 后续 CH32V002 等）

复制 `CH32X033_TSSOP20` 工程，改引脚即可：

| 文件                                                               | 作用                                       |
| ------------------------------------------------------------------ | ------------------------------------------ |
| `User/board_config.h`                                              | 该型号引脚映射（以官方数据手册引脚表为准） |
| `User/main.c`                                                      | 最小演示（LED 闪烁 + KEY）                 |
| `User/ch32x035_it.c/.h`、`ch32x035_conf.h`、`system_ch32x035.c/.h` | 公共支撑文件，直接复用                     |
| `Ld/Link.ld`                                                       | 0x0 独立链接脚本                           |
| `tools/build.sh`                                                   | 复用 `EXAM/SRC` 公共库编译                 |
| `HARDWARE.md` / `hardware/pinmap.csv` / `hardware/BOM.csv`         | 单芯片硬件设计                             |

### 11.2 其他厂商芯片（STM8 / N76E003 / HC32 / PY32 等）

固件在其各自工具链仓库（IAR/COSMIC、Keil C51、华大/PY 官方 SDK）里维护；
本仓库只共享**硬件设计文档**（`HARDWARE.md` + `pinmap.csv` + `BOM.csv`），
结构照抄 11.1，固件部分换对应工具链。

### 11.3 新增下一个型号的步骤

1. 从官方数据手册抄该型号 TSSOP20 引脚表，核对 `VDD/GND/NRST/下载脚` 四者位置。
2. 复制 `CH32X033_TSSOP20`，改 `board_config.h`、`main.c`、`HARDWARE.md`、
   `pinmap.csv`、`BOM.csv` 中的引脚与外设分配。
3. 回本文第 5 节兼容矩阵登记新列/新分组，更新第 7 节选贴表。
4. 编译验证（`sh tools/build.sh`），确认 flash/ram 不超。

> 从 CH32X033 开始的原因：它是这批 20 脚 MCU 里唯一带 USB + PIOC + SWD、
> 且引脚骨架（4/7/9/18）与通用板一致的，先跑通它，再逐个复制到其它型号。
