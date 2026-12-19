# USB2P — 立创 EDA AI 部署描述文档

> **文档用途**：作为在立创 EDA（LCEDA Pro）上完成 USB2P 硬件建库、原理图绘制、PCB 布局布线与投板验证的**结构化上下文与执行依据**。
> **上游依据**：`Pinmux.md`（48-pin 引脚分配基准）、`FUNCTIONAL_REVIEW.md`（功能完整性审核）、`README.md`（协议与构建）、`User/board_config.h`（固件侧引脚真值）。
> **目标器件**：CH32X035C8T6（48-pin），RISC-V 内核，48 MHz，Flash 62 KB / RAM 20 KB（见 `Ld/Link.ld`）。
> **文档版本**：v1.0　|　**生成日期**：2026-11-14

---

## 0. 使用说明

本文件分为两个受众，请按需取用：

| 章节 | 受众 | 用途 |
|---|---|---|
| 第 1～4 章 | 硬件设计 / AI 助手 | 器件选型、电源树、引脚与网络表 —— **建库与画图依据** |
| 第 5～7 章 | 硬件设计 / AI 助手 | 原理图分页、PCB 约束 —— **布板依据** |
| 第 8～9 章 | 嵌入式 / 工具链 | 固件构建烧录、上位机部署 —— **软件侧依据** |
| 第 10 章 | 测试 / 质量 | 验证测试计划 —— **退出条件** |
| 第 11 章 | 项目管理 | 已知边界与阻塞项 —— **风险台账** |
| 第 12 章 | AI 助手 | 任务拆解与执行指引 —— **可委派工作项** |

> ⚠️ **强制性提示**：第 11.2 节列出的"硬件阻塞项"在官方 CH32X035C8T6 数据手册 AF 表到手前，**不得视为已确认**。文档中出现的电气方案（阻值、器件型号、保护电路）均为**建议值**，需经原理图评审与真机验证后冻结。

---

## 1. 项目概述

### 1.1 产品定位

USB2P 是一台基于 CH32X035 的 **USB 外设桥兼检测工具**：

- 上位机通过 **USB CDC ACM**（虚拟串口）下发 ASCII 命令；
- 固件把命令翻译成对 **GPIO / ADC / PWM / USART3 / I2C / SPI Flash / EEPROM / USB-PD** 的实际操作；
- 同时提供 **USB-PD Source Capability 监测**，可在不建立 PD 合同的前提下观察适配器能力。

### 1.2 核心特征

| 项 | 规格 |
|---|---|
| 通信 | USB CDC ACM，单接口，EP0 控制 + EP1/EP2 数据 |
| 命令格式 | ASCII，CR/LF 结束，不区分大小写；成功 `OK ...`，失败 `ERR <原因>` |
| 命令缓冲 | 8 深度 FIFO，支持同一 USB OUT 包内多条命令；满则 `ERR QUEUE_FULL` |
| 单次传输上限 | 64 字节（`USB2P_MAX_TRANSFER`） |
| 数值格式 | 十进制或 `0x` 前缀；二进制用连续十六进制（如 `9F000000`） |
| 多行响应 | `HELP` 以 `OK END` 结束 |
| 系统时钟 | 48 MHz |

### 1.3 受控外设一览

| 外设 | 型号/通道 | 引脚 | 固件能力 |
|---|---|---|---|
| GPIO | PA16～PA23 | 8 bit | 通用输入/输出 + 上拉下拉；**仅开放此 8 个** |
| ADC | ADC1_CH1～CH4 | PA1～PA4 | 单通道读 + 扫描；采样 4～11 周期，平均 1/2/4/8/16 次 |
| PWM | TIM2_CH1 | PA0 | 1 Hz～1 MHz，占空比 0～1000‰ |
| UART | USART3 | PB3(TX) PB4(RX) | 8N/E/O，1/2 停止位，RTS/CTS |
| RS-485 | USART3 + DE | PB5 | AUTO / MANUAL 方向控制 |
| ISO-7816 | USART3 | PB3/PB4 + PB5(CK) | direct-convention T=0 字节传输**原型** |
| I2C | I2C1 | PA13(SCL) PA14(SDA) | 10 kHz～400 kHz，组合写读，总线恢复 |
| EEPROM | I2C 器件 | 共享 I2C1 | 页写、ACK polling、页大小可配 |
| SPI | SPI1 | PA9(MISO) PA10(MOSI) PA11(SCK) PA12(CS) | mode 0～3，分频，MSB/LSB |
| SPI Flash | W25Qxx | 共享 SPI1 | ID / 读 / 页写 / 4K 擦除 |
| USB-PD | USBPD PHY | PC14(CC1) PC15(CC2) | 状态与 Source PDO 查询 |

### 1.4 明确不在本期范围

`USART1`、`USART2`、`USART4`、`I2C_INT0～2`、`KEY`、`LED`、`PIOC_IO`、`PB9/TIM1_CH1 PWM 检测` —— **仅按 Pinmux 保留，协议未实现**。硬件需留出这些引脚（引脚不冲突），但不做对外接口。

---

## 2. 器件选型清单（BOM 草案）

> 型号为建议值，须按"是否量产 / 是否需要安规 / 供应链可得性"重新选型。

| 位号 | 器件 | 建议型号 | 封装 | 说明 |
|---|---|---|---|---|
| U1 | MCU | CH32X035C8T6 | 48-pin（LQFP/QFN 待官方确认） | 主控，48 MHz |
| U2 | USB Type-C 插座 | 16P 沉板 / USB2.0 母座 | — | USBFS 数据 + VBUS + CC |
| U3 | 3.3 V LDO | AP2112K-3.3（600 mA）或同级 | SOT-23-5 | VBUS(5 V) → VDD 3.3 V |
| U4 | RS-485 收发器 | SP3485 / MAX3485 | SOIC-8 | 3.3 V，DE/RE 由 PB5 驱动 |
| U5 | SPI NOR Flash | W25Q32 / W25Q64（SOIC-8） | SOIC-8 | 16 MB / 32 MB |
| U6 | I2C EEPROM | AT24C02 / AT24C04 | SOIC-8 或 SOT-23 | 7-bit 地址 0x50 |
| U7 | ISO-7816 插座 | SAM 11-pin 插槽 | — | RST / CLK / IO / VCC / CARD_DET |
| J1 | RS-485 端子 | 5.08 mm 3P 或 2P | — | A / B / GND |
| J2 | I2C 扩展排针 | 2.54 mm 4P | — | SCL / SDA / VCC / GND |
| J3 | ADC 排针 | 2.54 mm 4P | — | A1～A4 |
| J4 | GPIO 排针 | 2.54 mm 8P | — | IO0～IO7 |
| J5 | 调试排针 | 2.54 mm 4P | — | 3V3 / GND / SWDIO / SWCLK（+RXD/TXD 可选） |
| SW1 | 复位按钮 | 贴片轻触 | — | 接 NRST |
| SW2 | BOOT 按钮 | 贴片轻触 | — | 接 BOOT0 |
| K1 | USB 双面锁扣 | — | — | 治具用 |
| D1 | USB ESD | USBLC6-2SC6 或 SRV05-4 | SOT-23-6 | USB D+/D− 保护 |
| D2 | VBUS 过压/反接 | — | — | 见 §3.3 |
| FB1 | USB D+/D− 共模电感 | 90 Ω @100 MHz | 0805 | 可选，抑制 EMI |
| R1/R2 | CC1/CC2 下拉 | 5.1 kΩ ±5% | 0402/0603 | **USB-C Rd，必装** |
| R3/R4 | VBUS 分压 | 见 §3.4 | 0402 | VBUS 检测 |
| RP1 | RS-485 终端 | 120 Ω + 跳线 | 0603 | 可跳线 |

### 2.1 封装与引脚开放项（阻塞）

> **U1 封装形式与 VDD/VSS 引脚数量尚未确认。** `Pinmux.md` 仅给出 48 个引脚的功能分配（Pin 47=GND、Pin 48=VDD），未说明 VDD/VSS 是否为多个相邻引脚合并引出。**去耦电容数量必须按官方 pinout 确定**，不得按"1 个 VDD 就放 1 个电容"处理。

---

## 3. 电源与地设计

### 3.1 电源树

```text
USB-C VBUS (5 V)
   │
   ├── D2 过压/反接保护 ──┬── U3 LDO (3.3 V) ── VDD_3V3 ── U1 / 全部数字外设
   │                      │
   │                      ├── RS-485 收发器 VCC (3.3 V)
   │                      ├── Flash VCC (3.3 V)
   │                      └── EEPROM VCC (3.3 V)
   │
   ├── (可选) 受限流开关输出 VBUS_5V_OUT → J1 或独立端子
   │
   └── R3/R4 分压 ── MCU VBUS_DET 引脚（见 §4.3 开放项）

USB-C GND ── GND（整板单一地平面）
```

### 3.2 LDO 与去耦

| 位号 | 值 | 位置 | 作用 |
|---|---|---|---|
| C1 | 100 nF | U3 IN | 输入高频旁路 |
| C2 | 10 µF | U3 IN | 输入储能 |
| C3 | 100 nF | U3 OUT | 输出高频旁路 |
| C4 | 10 µF | U3 OUT | 输出储能 |
| C5～Cn | 100 nF | 每个 VDD 引脚 | **按官方 pinout 数量配置** |
| C_vdda | 100 nF + 1 µF | VDDA（如独立引出） | 模拟供电 |
| C6 | 4.7 µF | USB VBUS 引脚 | USBFS 内部上拉供电储能 |

> CH32X035 的 USBFS 需要 VBUS 检测（判断 USB 是否连接），参考 WCH 官方 USBFS 例程通常在 VBUS 引脚接 100 nF 电容到地。

### 3.3 VBUS 输入保护

USB-C VBUS 最高可达 20 V（USB-PD EPR）或常规 5 V。本项目**未实现 EPR**，建议：

- 方案 A（推荐）：使用带过压钳位的专用开关（如限流开关 + TVS）；
- 方案 B：仅支持 5 V 常规 VBUS，则在 VBUS 路径串入肖特基 + 限流电阻，并在原理图明确标注"**不支持 EPR / 不支持 20 V VBUS**"；
- **禁止**把裸 VBUS 直接接到任何 GPIO 或 ADC 输入。

### 3.4 VBUS 分压检测（产品化必需）

`FUNCTIONAL_REVIEW.md` 指出 SDK PD 示例**未实现基于 VBUS 的可靠拔出检测**。产品化硬件需增加：

| 参数 | 建议值 | 说明 |
|---|---|---|
| R3 | 100 kΩ | VBUS → 分压点 |
| R4 | 27 kΩ | 分压点 → GND |
| 分压比 | 3.70 : 1 | 5 V → 1.35 V；20 V → 5.4 V（**超 MCU 范围，须钳位**） |
| 输入保护 | BAT54S 钳位到 VDD/GND，或改用 1 MΩ + 22 kΩ（比值 46.5，20 V→0.43 V） | 防止 EPR 损坏 MCU |
| 接入点 | 建议接 PA1～PA4 之一（ADC）或专设 GPIO | 具体引脚待定，PA1～PA4 当前已占用于 ADC 测量 |

> **替代方案**：改用 R3 = 1 MΩ / R4 = 22 kΩ，可覆盖 20 V 而无需钳位，代价是 ADC 分辨率下降（5 V 时仅约 0.108 V/LSB，12-bit 下约 9 LSB，对插拔检测足够）。

### 3.5 地

- 整板**单一 GND 平面**，不分割。
- USB 差分对下方**完整铺地**，不得跨平面分割。
- RS-485 差分对与 USB 差分对间距 ≥ 3 mm，避免串扰。
- Flash / EEPROM 去耦电容紧贴器件电源脚。

---

## 4. 引脚分配与网络表

### 4.1 完整引脚分配表（48-pin）

来源：`Pinmux.md`。**这是建库与画图的唯一引脚基准**。

| Pin | 引脚名 | 网络（Net） | 方向 | 电气属性 | 说明 |
|---:|---|---|---|---|---|
| 1 | PA15 | `UART2_TX` | O | AF_PP | 保留，未分配配套 RX，**不可作完整 UART 端口** |
| 2 | PA16 | `IO0` | IO | GPIO | 通用 GPIO 0 |
| 3 | PA17 | `IO1` | IO | GPIO | 通用 GPIO 1 |
| 4 | PA18 | `IO2` | IO | GPIO | 通用 GPIO 2 |
| 5 | PA19 | `IO3` | IO | GPIO | 通用 GPIO 3 |
| 6 | PA20 | `IO4` | IO | GPIO | 通用 GPIO 4 |
| 7 | PA21 | `IO5` | IO | GPIO | 通用 GPIO 5 |
| 8 | PA22 | `IO6` | IO | GPIO | 通用 GPIO 6 |
| 9 | PA23 | `IO7` | IO | GPIO | 通用 GPIO 7 |
| 10 | PA0 | `PWM_OUT` | O | AF_PP | TIM2_CH1 PWM 输出 |
| 11 | PA1 | `ADC_A1` | A | AIN | ADC1_CH1 |
| 12 | PA2 | `ADC_A2` | A | AIN | ADC1_CH2 |
| 13 | PA3 | `ADC_A3` | A | AIN | ADC1_CH3 |
| 14 | PA4 | `ADC_A4` | A | AIN | ADC1_CH4 |
| 15 | PA5 | `UART4_TX?` | — | 待定 | **UART4 信号不明确，阻塞项** |
| 16 | PA6 | `I2C_INT0` | — | 保留 | I2C 中断输入 |
| 17 | PA7 | `UART4_CTS` | I | 保留 | UART4 CTS |
| 18 | PC6 | `I2C_INT1` | — | 保留 | I2C 中断输入 |
| 19 | PC7 | `PIOC_IO` | — | 保留 | PIOC 专用 IO |
| 20 | PB0 | `UART4_TX` | O | 保留 | UART4 TX |
| 21 | PB1 | `UART4_RX` | I | 保留 | UART4 RX |
| 22 | PB2 | `UART4_CK` | O | 保留 | UART4 CK / DE |
| 23 | PB3 | `UART3_TX` | O | AF_PP | USART3 TX；ISO 模式下复用为 I/O 线 |
| 24 | PB4 | `UART3_RX` | I | IN_FLOATING | USART3 RX；ISO 模式下复用为 I/O 线 |
| 25 | PB5 | `UART3_CK_DE` | O | AF_PP | **三用互斥**：USART3 CK / ISO-7816 CLK / RS-485 DE+RE |
| 26 | PB6 | `UART3_CTS` | I | IN_FLOATING | 仅 NORMAL 模式有效 |
| 27 | PB7 | `UART3_RTS` | O | AF_PP | 仅 NORMAL 模式有效 |
| 28 | PB8 | `KEY` | I | 保留 | 按键 |
| 29 | PB9 | `TIM1_CH1` | I | 保留 | **当前被 TIM1 用作 1 ms 时基，暂不可用** |
| 30 | PB10 | `UART1_TX` | O | 保留 | USART1 TX |
| 31 | PB11 | `UART1_RX` | I | 保留 | USART1 RX |
| 32 | PC16 | `USB_DM` | IO | USB | USBFS 数据 − |
| 33 | PC17 | `USB_DP` | IO | USB | USBFS 数据 + |
| 34 | PC18 | `SWDIO` | IO | 调试 | **禁止通用 GPIO 占用** |
| 35 | PB12 | `LED` | O | 保留 | LED |
| 36 | PB13 | `I2C_INT2` | — | 保留 | I2C 中断输入 |
| 37 | PC19 | `SWCLK` | I | 调试 | **禁止通用 GPIO 占用** |
| 38 | PC14 | `PD_CC1` | IO | 模拟 | USB-PD CC1 |
| 39 | PC15 | `PD_CC2` | IO | 模拟 | USB-PD CC2 |
| 40 | PA8 | `UART4_RTS` | O | 保留 | UART4 RTS |
| 41 | PA9 | `SPI_MISO` | I | AF_PP | SPI1 MISO |
| 42 | PA10 | `SPI_MOSI` | O | AF_PP | SPI1 MOSI |
| 43 | PA11 | `SPI_SCK` | O | AF_PP | SPI1 SCK |
| 44 | PA12 | `SPI_CS` | O | AF_PP | SPI1 CS（Flash 片选） |
| 45 | PA13 | `I2C_SCL` | O | AF_OD | I2C1 SCL（remap1），**需外部上拉** |
| 46 | PA14 | `I2C_SDA` | IO | AF_OD | I2C1 SDA（remap1），**需外部上拉** |
| 47 | GND | `GND` | PWR | — | 地 |
| 48 | VDD | `VDD_3V3` | PWR | — | **主供电，去耦数量按官方 pinout** |

### 4.2 网络表（按模块）

#### 4.2.1 USB-C 与 USBFS

| Net | 连接点 | 要求 |
|---|---|---|
| `USB_DP` | U2 (D+) → D1 → U1 PC17 | 90 Ω 差分对 |
| `USB_DM` | U2 (D−) → D1 → U1 PC16 | 90 Ω 差分对，与 DP 等长 |
| `USB_VBUS` | U2 VBUS → D2 → 电源树 | 见 §3.3 |
| `USB_CC1` | U2 CC1 → R1 (5.1 kΩ) → GND | **Rd 必装**；如需 SRC 角色则改 Rp |
| `USB_CC2` | U2 CC2 → R2 (5.1 kΩ) → GND | 同上 |
| `USB_C1/C2` | U2 SBU/CFG | NC 或测试点 |

> ⚠️ **CC 电阻角色冲突**：本板同时要接 USB-C 做 USBFS 数据、又要监测 USB-PD。若只做 Sink 受电，CC 挂 5.1 kΩ Rd 即可；若需要区分"充电头 vs 数据主机"则必须同时具备 Rp 与 Rd 的可切换电路（USB Type-C 规范要求 Rp 与 Rd 均不可同时硬接）。**建议采用可切换方案**：Rp 经 MOSFET 由 MCU 控制，Rd 固定。此项属阻塞项，需产品定义确认。

#### 4.2.2 SPI Flash（W25Qxx）

| Net | 连接点 |
|---|---|
| `SPI_CS` | U1 PA12 → U5 pin1 (CS#) |
| `SPI_SCK` | U1 PA11 → U5 pin6 (SCK) |
| `SPI_MISO` | U1 PA9 → U5 pin2 (DO) |
| `SPI_MOSI` | U1 PA10 → U5 pin3 (DI) |
| `SPI_FLASH_VCC` | VDD_3V3 → U5 pin7 (VCC) + 100 nF |
| `SPI_FLASH_GND` | GND → U5 pin4 (GND) |
| `SPI_FLASH_WP` | 3.3 V 上拉 10 kΩ → U5 pin5 (WP#) |
| `SPI_FLASH_HOLD` | 3.3 V 上拉 10 kΩ → U5 pin8 (HOLD#) |

> SPI 最高速率受 `USB2P_SPI_CLOCK_HZ = 48 MHz` 与 mode/分频配置约束；W25Qxx 常规读操作支持 50～133 MHz，无需额外阻抗匹配。

#### 4.2.3 I2C EEPROM

| Net | 连接点 |
|---|---|
| `I2C_SCL` | U1 PA13 ↔ J2.1 ↔ U6 pin6 (SCL) |
| `I2C_SDA` | U1 PA14 ↔ J2.2 ↔ U6 pin5 (SDA) |
| `I2C_PU_SCL` | VDD_3V3 → Rp 4.7 kΩ → `I2C_SCL` |
| `I2C_PU_SDA` | VDD_3V3 → Rp 4.7 kΩ → `I2C_SDA` |
| `EEPROM_A0/A1/A2` | GND（地址 0x50）或按需接高/低 |
| `EEPROM_VCC` | VDD_3V3 + 100 nF |

> **I2C 外部上拉必须由硬件提供**，MCU 内部上拉不足以驱动标准速率。上拉阻值按总线电容与 400 kHz 上限核算，推荐 2.2～4.7 kΩ。

#### 4.2.4 RS-485

| Net | 连接点 |
|---|---|
| `UART3_TX` | U1 PB3 → U4 (DI) |
| `UART3_RX` | U1 PB4 → U4 (RO) |
| `UART3_CK_DE` | U1 PB5 → U4 **DE 与 /RE 并联**（DE 高 = 发送，/RE 低 = 接收） |
| `RS485_A` | U4 A → J1.1 |
| `RS485_B` | U4 B → J1.2 |
| `RS485_GND` | GND → J1.3 |
| `RS485_TERM` | 120 Ω between `RS485_A` and `RS485_B`（**经跳线/继电器可选**） |

> ⚠️ **DE 极性**：SP3485/MAX3485 的 DE 为**高有效**、/RE 为**低有效**。固件 `UART RS485 AUTO` 按此极性实现。若选用极性相反的收发器（如 /RE 高有效型号），**必须同步修改 `User/peripheral_bridge.c` 的 DE 逻辑**。
> ⚠️ **DE 释放时序**：AUTO 模式下所有发送路径（含超时、错误）都必须释放 DE，否则会阻塞总线。固件已实现，硬件需保证 DE 与 /RE 并联可同时驱动。

#### 4.2.5 ISO-7816 插槽

| Net | 连接点 | 状态 |
|---|---|---|
| `ISO_IO` | U1 PB3 / PB4（双向复用） ↔ U7 pin 7 (I/O) | ⚠️ 需双向缓冲 |
| `ISO_CLK` | U1 PB5 ↔ U7 pin 3 (CLK) | ⚠️ 与 RS-485 DE 互斥 |
| `ISO_RST` | U1 GPIO ↔ U7 pin 2 (RST) | 需另分配 GPIO（当前无空闲通用 IO，见 §11.1） |
| `ISO_VCC` | 3.3 V / 5 V 经选型 | 需卡电源控制 |
| `ISO_CDET` | CARD_DET 输入 | 需另分配 GPIO |

> ⚠️ **ISO-7816 是本板最复杂的部分**。固件当前仅实现 direct-convention T=0 **字节传输原型**，不含 ATR、procedure byte、WWT/BWT、T=1、inverse convention、卡电源与复位控制。硬件若要"真·智能卡"，必须补齐：
> - **双向 I/O 电平转换**（MCU TX 与卡 I/O 需开漏 + 上拉，卡侧 5 V 上拉时须电平转换）；
> - **RST 独立驱动**（不能与 ISO_CLK 复用）；
> - **CARD_DET** 输入；
> - **卡电源 VCC 控制**（常闭 3.3 V 或 5 V）；
> - **ESD 与过压保护**（卡侧 I/O 可达 5.5 V）。
>
> **建议**：本期把 ISO-7816 做成**可插拔子板/预留焊盘**，主板只保留占位网络，待协议栈完善后再定版。

#### 4.2.6 调试与启动

| Net | 连接点 | 要求 |
|---|---|---|
| `SWDIO` | U1 PC18 ↔ J5 | 禁止复用 |
| `SWCLK` | U1 PC19 ↔ J5 | 禁止复用 |
| `NRST` | U1 NRST ↔ SW1 ↔ 10 kΩ 上拉 VDD + 100 nF 到地 | 标准 RC 复位 |
| `BOOT0` | U1 BOOT0 ↔ SW2 ↔ 10 kΩ 上拉 VDD | 低电平进入 ISP 下载模式 |

#### 4.2.7 对外排针

| 排针 | 信号 |
|---|---|
| J2 (I2C, 4P) | `I2C_SCL` / `I2C_SDA` / `VDD_3V3` / `GND` |
| J3 (ADC, 4P) | `ADC_A1` / `ADC_A2` / `ADC_A3` / `ADC_A4` / `GND`（按实际位数） |
| J4 (GPIO, 8P) | `IO0`～`IO7` / `GND` |
| J5 (调试, 4P) | `VDD_3V3` / `GND` / `SWDIO` / `SWCLK` |

> **ADC 排针电压**：外部接入信号**必须**限制在 0～3.3 V，超出将损坏 MCU。建议每路串 1 kΩ + 肖特基钳位到 VDD/GND。

### 4.3 开放项：VBUS 检测接入点

`Pinmux.md` 未分配 VBUS 检测引脚。可选方案：

1. 复用 PA1～PA4 之一（会与 ADC 测量通道争用）；
2. 使用 PB8（`KEY`，当前仅保留）改作 VBUS_DET；
3. 使用 PA6 / PC6 / PB13（`I2C_INT0/1/2`，当前仅保留）之一；
4. 由 USBFS 内部 VBUS 感知（若该封装已引出 VBUS 专用引脚，**须以官方 pinout 确认**）。

> **建议采用方案 2 或 3** —— 把纯保留引脚改作 VBUS_DET，不影响任何已实现功能。

---

## 5. 原理图分页结构建议

在立创 EDA 专业版中建立 1 个工程、5 张原理图页：

| 页 | 名称 | 内容 |
|---:|---|---|
| 1 | `ROOT` | 电源树、LDO、去耦、VBUS 保护与分压、Type-C 座、UART1 调试口；含页标题与网络标号 |
| 2 | `MCU` | U1 CH32X035C8T6 全部引脚、VDD/VSS 去耦、NRST/BOOT0 电路 |
| 3 | `USB_PD` | USB-C 座（USBFS + CC1/CC2）、ESD、共模电感、5.1 kΩ Rd（及 Rp 切换电路）、VBUS 检测分压 |
| 4 | `PERIPH` | SPI Flash、I2C EEPROM + 上拉、RS-485 收发器与端子、ADC/GPIO/I2C/UART 排针 |
| 5 | `ISO7816` | SAM 插槽、I/O 双向缓冲、RST、CARD_DET、卡电源（预留子板接口） |

### 5.1 命名规范（建议）

| 对象 | 规则 | 示例 |
|---|---|---|
| 电阻/电容 | `R<页>_<序号>` / `C<页>_<序号>` | `R3_1`, `C5_2` |
| 网络（Net Label） | 全大写下划线，功能_对象 | `USB_DP`, `SPI_SCK`, `UART3_TX`, `ADC_A1` |
| 电源符号 | `VDD_3V3`, `GND`, `VBUS_5V` | — |
| 位号注释 | 中文功能名放 Text 标签，位号保持纯数字 | "5V 输入保护" |
| 页文件名 | 英文大写 | `MCU`, `USB_PD`, `PERIPH` |

> 网络名必须与 `User/board_config.h` 中的宏所对应的物理引脚一致；若改网络名，需同步核对固件 `peripheral_bridge.c` 中的初始化代码。

---

## 6. PCB 布局布线约束

### 6.1 层叠与基本参数

| 项 | 建议 |
|---|---|
| 层数 | **2 层**（本项目无高速信号，2 层成本最优）；若需严格 USB 阻抗则 4 层 |
| 板厚 | 1.6 mm |
| 铜厚 | 1 oz |
| 最小线宽/间距 | 6 mil / 6 mil（工厂默认） |
| 过孔 | ≥ 0.3 mm 钻孔，焊盘 ≥ 0.6 mm |
| 板尺寸 | 建议 ≤ 100 × 60 mm |

### 6.2 USB 差分对

| 规则 | 值 |
|---|---|
| 差分阻抗 | 90 Ω ±10%（2 层板需计算或加共模电感妥协） |
| 线宽/间距 | 90 Ω @ 1.6 mm 板厚约 11 mil / 8 mil（以实际叠层计算为准） |
| 等长 | D+ 与 D− 长度差 ≤ 5 mil |
| 参考平面 | 下方完整地平面，**不得跨越平面分割** |
| 过孔 | 差分对**两侧对称打孔**（伴随过孔），或完全不过孔 |
| ESD 器件 | 靠近 USB 连接器放置，**回流路径直接接地**，不走 MCU 方向 |

### 6.3 RS-485 差分对

- 90 Ω 差分阻抗（同 USB 要求）；
- 与 USB 差分对间距 ≥ 3 mm，平行长度 ≤ 10 mm；
- 终端电阻靠近连接器放置；
- TVS/共模电感紧靠端子。

### 6.4 I2C

- SCL/SDA 走线尽量等长，速率仅 400 kHz，无需阻抗控制；
- 上拉电阻紧靠总线源头（靠近 MCU 或靠近连接器，取近端）；
- 总线走线避免过长（> 30 cm 需考虑缓冲）。

### 6.5 SPI Flash

- SCK/CLK 走线短，CS 走线独立；
- Flash 下方铺地，Decoupling 电容紧贴 VCC/GND 引脚；
- 若 Flash 与 I2C EEPROM 共用 SPI 总线，注意 SS 走线不与时钟线平行过长。

### 6.6 布局分区

```text
┌──────────────┬─────────────────────┬──────────────┐
│  USB-C + ESD │   MCU (U1) 中央      │  RS-485 端子 │
│  (板边)      │   + 去耦电容紧贴     │  + 收发器    │
│              │                     │              │
├──────────────┼─────────────────────┼──────────────┤
│  排针 J2~J5  │  SPI Flash / EEPROM  │  ADC 排针   │
│  (板边)      │  (下层)              │  (板边)      │
└──────────────┴─────────────────────┴──────────────┘
```

- **去耦电容必须紧贴 MCU 各 VDD 引脚**（≤ 3 mm）。
- **USB ESD 紧靠连接器**，走线不穿越 MCU 区域。
- **模拟 ADC 输入走线**远离 USB / RS-485 / SPI 时钟线；若 A1～A4 与数字信号在同一层，优先走内层或加地线保护。
- **LDO 的输入/输出电容紧贴** U3。
- **隔离**：RS-485 收发器与数字区之间保持间距，A/B 走线在板边。

### 6.7 丝印与标识

- 板名 `USB2P`、版本 `V1.0`、日期；
- 连接器丝印：`USB-C`、`RS485 (A/B/GND)`、`I2C (SCL/SDA/3V3/GND)`、`ADC (A1~A4)`、`IO0~IO7`、`SWD`；
- 极性标识：`RS485 A+ / A-`、`USB VBUS +5V`；
- 跳线标注：`TERM 120R`、`Jumper 1-2`。

---

## 7. 固件部署

### 7.1 构建

**方式 A：MounRiver Studio（推荐）**

1. 打开 `USB2P.wvproj`；
2. 目标器件 `CH32X035C8T6`；
3. 工程链接 `../SRC` 下的 Core / Peripheral / Startup / Debug；
4. 链接脚本 `Ld/Link.ld`：Flash `0x00000000` / 62 KB，RAM `0x20000000` / 20 KB，栈 2 KB；
5. 输出 `obj/USB2P.elf` / `.hex` / `.bin`。

**方式 B：Makefile**

```bash
# 需先安装 MounRiver Studio 2 的 RISC-V GCC 12 工具链
make TOOLCHAIN=D:/MounRiver/MounRiver_Studio2/resources/app/resources/win32/components/WCH/Toolchain/RISC-V\ Embedded\ GCC12/bin/riscv-wch-elf-
make clean && make
```

编译选项：`-march=rv32imac -mabi=ilp32 -Os -g -Wall -ffunction-sections -fdata-sections`。

### 7.2 烧录

| 方式 | 步骤 |
|---|---|
| WCH-LinkE / WCH-LinkW | USB 连线 → 下载工具选芯片 CH32X035C8T6 → 载入 `obj/USB2P.hex` → 下载并运行 |
| ISP 串口 | BOOT0 拉低 → USB 转串口接 PA9/PA10（USART1）→ 官方 ISP 工具烧录 → BOOT0 复位拉高 |
| 自定义 USB bootloader | 若产品化可实现 DFU 类升级，**当前固件未包含** |

> 调试口为 SWD（PC18/PC19），2 线即可；建议同时引出 USART1（PB10/PB11）作为带日志的下载通道。

### 7.3 固件侧关键配置

修改 `User/board_config.h` 可调整：

| 宏 | 默认 | 含义 |
|---|---|---|
| `USB2P_TARGET_MCU` | `CH32X035C8T6` | 目标型号字符串（`INFO` 响应中返回） |
| `USB2P_GPIO_AVAILABLE` | `A16-A23` | GPIO 开放范围 |
| `USB2P_ADC_VREF_MV` | `3300` | ADC 换算参考电压（**须按实测标定**） |
| `USB2P_ADC_FIRST_CHANNEL` / `LAST_CHANNEL` | `1` / `4` | ADC 通道范围 |
| `USB2P_MAX_TRANSFER` | `64` | 单次传输上限 |
| `USB2P_EEPROM_DEFAULT_PAGE_SIZE` | `16` | EEPROM 默认页大小 |
| `USB2P_EEPROM_DEFAULT_TIMEOUT_MS` | `20` | EEPROM 写超时 |
| `USB2P_IO_TIMEOUT` | `200000` | I2C/SPI 超时计数 |
| `USB2P_FLASH_TIMEOUT` | `2000000` | Flash 超时计数 |

> **硬件改板后必须同步核对** `board_config.h` 中的引脚宏，否则固件会操作到错误引脚。

### 7.4 运行时序约束

- USB 中断**仅搬运数据**；命令解析与慢速外设操作在主循环执行。
- I2C、SPI、Flash 等待**均带超时**，不会像 SDK 示例那样无限等待。
- 命令 FIFO 深度 8；连续灌入超过 8 条命令会返回 `ERR QUEUE_FULL`。

---

## 8. 上位机部署

### 8.1 安装

```bash
cd host
python -m pip install -r requirements.txt
```

### 8.2 基本使用

```bash
python usb2p.py list                                  # 列出串口
python usb2p.py --port COM5 info                      # 设备信息
python usb2p.py --port COM5 gpio-caps
python usb2p.py --port COM5 adc-caps
python usb2p.py --port COM5 raw "HELP"                # 发送原始命令
```

### 8.3 Profile 批量应用

```bash
# 先干跑校验，不连设备
python usb2p.py --port COM5 apply-profile usb2p_profile.json --dry-run
# 实际应用
python usb2p.py --port COM5 apply-profile usb2p_profile.json
```

`usb2p_profile.json` 支持段：`gpio` / `adc` / `pwm` / `uart` / `iso7816` / `i2c` / `eeprom` / `spi` / `commands`。

> ⚠️ **profile 是顺序执行而非事务**：中途失败**不会回滚**已应用的配置。自动化脚本须自行记录已执行步数。

### 8.4 驱动

- Linux / macOS：CDC ACM 免驱；
- Windows 10/11：使用系统内置 `usbser.sys`，设备管理器中表现为"USB 串口设备"。

---

## 9. 固件命令协议速查

> 与 `User/command.c` 的 `command_help()` 一致。`HELP` 返回完整列表，末尾 `OK END`。

### 9.1 系统与 GPIO

```text
INFO
GPIO CAPS
GPIO CFG <P> <N> IN|OUT [NONE|UP|DOWN]
GPIO READ <P> <N>
GPIO WRITE <P> <N> <0|1>
```

> `GPIO CFG` 仅接受 **A16～A23**，其余返回 `ERR`。

### 9.2 ADC

```text
ADC CAPS
ADC CFG <SAMPLE_CYCLES> <AVERAGE> <VREF_MV>
ADC READ <CH>
ADC SCAN <START> <COUNT>
```

采样周期 4～11；平均次数 1/2/4/8/16；通道范围 1～4。

### 9.3 PWM

```text
PWM CFG <CH> <HZ> <DUTY_PERMILLE>
PWM DUTY <CH> <DUTY_PERMILLE>
PWM STOP <CH>
```

频率 1 Hz～1 MHz；占空比 0～1000‰；当前仅通道 1。

### 9.4 UART / RS-485 / ISO

```text
UART MODE <NORMAL|RS485>
UART FLOW <NONE|RTS|CTS|RTSCTS>
UART RS485 <AUTO|MANUAL>
UART DE <0|1>
UART STATUS
UART CFG <BAUD> [8] [N|E|O] [1|2]
UART WRITE <HEX>
UART READ <LEN>
UART ERRORS [CLEAR]
ISO CFG <BAUD> [DIRECT|INVERSE]
ISO APDU <HEX>
```

> `UART FLOW` 仅在 `NORMAL` 模式有效；`ISO` 必须通过 `ISO CFG` 进入；`ISO CFG ... INVERSE` 返回 `ERR UNSUPPORTED`。

### 9.5 I2C / EEPROM

```text
I2C CFG <HZ>              # 10 kHz ~ 400 kHz
I2C RECOVER                # GPIO 模拟开漏时钟恢复总线
I2C XFER <ADDR7> <TXHEX|-> <RXLEN>
EEPROM CFG <PAGE_SIZE> <TIMEOUT_MS>
EEPROM READ  <ADDR7> <MEM> <AW:1|2> <LEN>
EEPROM WRITE <ADDR7> <MEM> <AW> <HEX>
```

### 9.6 SPI / Flash

```text
SPI CFG <MODE> <HZ> <MSB|LSB>
SPI XFER <HEX>
FLASH ID
FLASH READ  <ADDR> <LEN>
FLASH WRITE <ADDR> <HEX>
FLASH ERASE4K <ADDR> CONFIRM
```

> `SPI XFER` 固定使用 Flash CS、mode 0、8-bit、MSB first。
> `FLASH WRITE` 是 Page Program，**不自动擦除**，不得跨 256 字节页边界。
> `FLASH ERASE4K` 必须带 `CONFIRM`。

### 9.7 USB-PD

```text
PD STATUS
PD PDO
```

---

## 10. 验证测试计划

### 10.1 必测项（引自 `FUNCTIONAL_REVIEW.md`）

| # | 项目 | 方法 | 通过判据 |
|---:|---|---|---|
| 1 | USB 枚举 | Windows 设备管理器 | 出现 CDC ACM 设备；`usbser` 绑定成功；反复插拔 20 次、USB reset 后自动重连 |
| 2 | 多命令同包 | 构造单个 USB OUT 包含 N 条命令 | 响应顺序与入队顺序一致；>8 条时返回 `ERR QUEUE_FULL` |
| 3 | PWM 频率 | 示波器 | 1 Hz / 1 kHz / 65 536 Hz / 1 MHz 误差 < 1%；占空比误差 < 2‰ |
| 4 | UART 帧格式 | 逻辑分析仪 | 8N1 / 8E1 / 8O1 / 8N2 位序与校验均正确 |
| 5 | RTS/CTS | 逻辑分析仪 + 对端拉低 CTS | PB7 输出正确；PB6 低时本端不发送 |
| 6 | RS-485 DE | 示波器双通道 | PB5 极性正确；发送完成后 DE 释放；无总线冲突 |
| 7 | I2C | 逻辑分析仪 + 各类从设备 | 1/2/3/64 字节读写正确；NACK 可识别；SDA 被拉低后 `I2C RECOVER` 可恢复 |
| 8 | EEPROM | 逻辑分析仪 + 多型号器件 | 页边界正确；写周期等待正确；ACK polling 生效 |
| 9 | Flash | 逻辑分析仪 | 擦除、页写、读回一致；非法地址边界不越界 |
| 10 | USB-PD | 插入/拔出适配器 | 状态与 PDO 正确更新；异常报文不崩溃 |

### 10.2 建议新增项

| # | 项目 | 说明 |
|---:|---|---|
| 11 | 电源完整性 | 各负载点 VDD 纹波 < 50 mV；VBUS 5 V 跌落 < 100 mV |
| 12 | USB ESD 抗扰 | 接触放电 ±8 kV、空气放电 ±15 kV 后功能正常 |
| 13 | 温升 | 满负载 30 分钟，U1/LDO/RS-485 温升 < 40 K |
| 14 | 长时间稳定性 | 连续运行 72 小时无死机、无 FIFO 溢出 |
| 15 | VBUS 检测 | 插入/拔出 100 次，连接状态响应时间 < 500 ms |

### 10.3 退出条件

1. 完成官方 pinout / AF 交叉核对，并更新 `User/board_config.h`；
2. 每个外设建立真实硬件测试夹具与自动回归记录；
3. 决定是否实现通用 SPI、EEPROM 自动分页、完整 ISO-7816；否则**冻结并公开当前边界**；
4. 增加 USB 枚举/控制请求、协议 parser、Python mock serial 自动测试（当前用标准库 `unittest`，**不依赖 pytest**）；
5. PD / USB / RS-485 / ISO 电气部分完成原理图与保护设计审核。

---

## 11. 已知边界与阻塞项

### 11.1 固件功能边界（已在 `FUNCTIONAL_REVIEW.md` 记录，此处摘要）

| 项 | 边界 |
|---|---|
| UART | **不支持真正的 9-bit 数据帧**；HEX 协议只传 8-bit 字节 |
| UART 模式 | `UART MODE` 只开放 NORMAL / RS485；ISO 需原子 `ISO CFG` 进入 |
| ISO-7816 | **不是完整智能卡栈**：无 ATR、T=0 procedure byte、WWT/BWT、T=1、inverse convention、卡电源与复位控制 |
| SPI | `SPI XFER` 固定 Flash CS、8-bit、单次事务 CS；不支持多 CS / CS 保持 / 16-bit / 三线 |
| EEPROM | 已支持页大小配置、自动分页、ACK polling；**无写后回读校验、无器件容量自动识别** |
| CDC | EP1 notification 端点**尚未发送 SERIAL_STATE** 通知 |
| CDC 吞吐 | RX 已是 256-byte ring buffer；**慢外设操作期间无高吞吐流式传输，无 TX ring buffer** |
| ADC VREF | 是**用户配置参数**，非内/外参考的自动测量或校准结果 |
| PWM 检测 | PB9/TIM1_CH1 未实现；TIM1 被 1 ms 时基 / PD 调度占用 |
| 保留外设 | USART1/2/4、I2C_INT、KEY、LED、PIOC 仅按 Pinmux 保留，协议未实现 |
| Profile | 顺序执行非事务，失败不回滚 |
| USB-PD | 基于 SDK Sink 示例，**只请求第一个 PDO**，不支持 PPS / 任意电压控制 |
| 拔出检测 | SDK 示例无基于 VBUS 的可靠拔出检测（§3.4 硬件补齐） |

### 11.2 硬件阻塞项（必须以官方数据手册 + 最终原理图确认）

| # | 阻塞项 | 影响 | 需要的证据 |
|---:|---|---|---|
| 1 | SPI1 PA9～PA12 是否为 `GPIO_PartialRemap2_SPI1` | SPI 完全不可用 | 官方 AF 表 |
| 2 | I2C1 PA13/PA14 是否为 `GPIO_PartialRemap1_I2C1` | I2C 完全不可用 | 官方 AF 表 |
| 3 | PC14/PC15/PC16/PC17 的 USB-PD / USBFS 电气连接 | PD 与 USB 不可用 | 官方 AF 表 + 原理图 |
| 4 | USART3 PB3～PB7 的 AF 映射；PB5 在 USART CK 与 GPIO DE 间的切换行为 | UART / RS-485 / ISO 三者取舍 | 官方 AF 表 |
| 5 | RS-485 收发器 DE/RE 接法与有效电平 | RS-485 方向控制 | 收发器手册 + 原理图 |
| 6 | I2C 外部上拉、USB-C CC Rd、VBUS 检测/保护 | I2C、USB、PD 全部受影响 | 原理图评审 |
| 7 | ISO-7816 所需电源、RST、CARD_DET、单线 I/O、电平转换与保护 | 智能卡功能 | 原理图评审 |
| 8 | U1 封装形式与 VDD/VSS 引脚数量 | 去耦电容数量、封装库 | 官方 pinout |
| 9 | USB-C CC 电阻角色（固定 Rd vs 可切换 Rp/Rd） | 与 PD SRC 角色兼容性 | 产品定义 + 规范核对 |

> **SDK 工程目录中未找到目标芯片 PDF**。当前 remap 编号依据 `Pinmux.md` 的功能名后缀与 SDK remap 宏推断，**不能替代官方 AF 表或真机验证**。

---

## 12. AI 助手执行指引

### 12.1 可委派工作项

| 编号 | 任务 | 输入 | 输出 | 前置依赖 |
|---|---|---|---|---|
| T1 | 建 MCU 符号 + 封装 | 官方 pinout | 立创 EDA 器件（U1） | 阻塞项 #8 |
| T2 | 建 USB-C 座、RS-485 收发器、Flash、EEPROM、SAM 插槽器件 | 器件手册 | 立创 EDA 器件库 | 无 |
| T3 | 绘制 `ROOT` 页（电源树） | 本文 §3 | 原理图页 | U1 电源域确定 |
| T4 | 绘制 `MCU` 页 | §4.1 + 官方 pinout | 原理图页 | T1 |
| T5 | 绘制 `USB_PD` 页 | §4.2.1 + §3.4 | 原理图页 | 阻塞项 #3、#6、#9 |
| T6 | 绘制 `PERIPH` 页 | §4.2.2～4.2.4、§4.2.7 | 原理图页 | 阻塞项 #1、#2、#4、#5 |
| T7 | 绘制 `ISO7816` 页 | §4.2.5 | 原理图页（建议做成可插拔预留） | 阻塞项 #7 |
| T8 | 生成网络表并与 `board_config.h` 交叉校验 | 原理图 + `board_config.h` | 差异报告 | T3～T7 |
| T9 | PCB 布局 | 原理图 + §6 | PCB 文件 | T3～T7 |
| T10 | PCB 布线 | §6.2～6.6 | PCB 文件 | T9 |
| T11 | DRC + ERC | 立创 EDA 内置检查 | 报告 | T9/T10 |
| T12 | 写 Python mock serial 测试 | `host/` + 本文 §9 | `host/tests/` 用例 | 无（**可立即开始**） |
| T13 | 写协议 parser 单测 | `User/command.c` 协议定义 | 用例 | 无（**可立即开始**） |

### 12.2 执行优先级建议

```text
第一梯队（无阻塞，可立即并行）
  T2 器件建库 · T12/T13 软件测试

第二梯队（需官方资料）
  T1 MCU 建库 → T4 MCU 页 → T3 ROOT 页

第三梯队（需官方 AF 表 + 原理图评审）
  T5 USB_PD · T6 PERIPH · T7 ISO7816

第四梯队（需 T3～T7 完成）
  T8 网络表校验 → T9 布局 → T10 布线 → T11 DRC/ERC
```

### 12.3 AI 执行守则

1. **引脚分配不可自行变更** —— 任何偏离 `Pinmux.md` 的改动必须先在 `board_config.h` 与固件代码同步更新，并记录在案。
2. **网络名必须与固件语义一致** —— 改名时同步检索 `User/peripheral_bridge.c`、`User/command.c` 中的引用。
3. **不臆造 AF 映射** —— 遇到 remap 不确定时，输出为"待确认项"而非猜测实现。
4. **电气保护优先** —— USB/CC/VBUS/ADC/ISO 通道的保护电路是硬性要求，不可省略以简化设计。
5. **每次改动后跑 DRC** —— 立创 EDA 内置 DRC 需零错误方可提交 Gerber。
6. **状态回写文档** —— 每完成一项工作，更新 §11.2 阻塞项状态与 §10.3 退出条件勾选。

### 12.4 关键路径提示

```text
官方 CH32X035C8T6 数据手册（AF 表 + pinout）
        │
        ├──► T1 MCU 建库 ──► T4 MCU 页 ──┐
        │                                  ├──► T8 网络表校验
        └──► T5/T6/T7 外设页 ─────────────┘         │
                                                     ▼
                          T9 布局 ──► T10 布线 ──► T11 DRC/ERC ──► Gerber
                                                     │
                                                     ▼
                                      真机回归（§10）──► 冻结
```

> **关键路径上的最长依赖是"官方数据手册到手"**。建议 T2、T12、T13 先行启动以压缩总工期。

---

## 附录 A：与固件侧文件的对应关系

| 本文章节 | 对应固件文件 | 说明 |
|---|---|---|
| §4.1 引脚表 | `User/board_config.h` | 引脚宏的唯一真值来源 |
| §4.2.4 RS-485 | `User/peripheral_bridge.c` | DE 极性、AUTO/MANUAL 逻辑 |
| §7.3 固件配置 | `User/board_config.h` | 超时、页大小、VREF 等参数 |
| §9 命令协议 | `User/command.c` → `command_help()` | 命令表的唯一真值来源 |
| §7.2 烧录 | `USB2P.wvproj`、`Makefile`、`Ld/Link.ld` | 构建与链接配置 |
| §8 上位机 | `host/usb2p.py`、`host/usb2p_profile.json` | CLI 与 profile |
| §11.1 边界 | `FUNCTIONAL_REVIEW.md` | 边界清单来源 |
| §4.1 引脚表 | `Pinmux.md` | 板级分配基准 |

## 附录 B：术语

| 缩写 | 全称 | 说明 |
|---|---|---|
| CDC ACM | Communications Device Class / Abstract Control Model | USB 虚拟串口 |
| EP | Endpoint | USB 端点 |
| Rd / Rp | 下拉 / 上拉电阻 | USB-C CC 通道角色 |
| PDO | Power Data Object | PD 电源能力对象 |
| PPR | Port Power Role | 供电角色（Source / Sink） |
| SOP0/1/2 | Start Of Packet | PD 数据包起始序列 |
| BMC | Bio-Marking Convention | PD 物理层编码 |
| T=0 / T=1 | 智能卡传输协议 | ISO 7816 |
| DE | Driver Enable | RS-485 收发器发送使能 |
| NACK | Not Acknowledged | I2C 从机不应答 |
| W25Qxx | Winbond SPI NOR Flash 系列 | — |
