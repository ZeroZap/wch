# CH32X033F8P6 TSSOP20 最小开发板硬件设计

主控：`CH32X033F8P6`（48 MHz RISC-V，62 KB Flash，20 KB SRAM，USB 2.0 FS，
PIOC，2×OPA，2×CMP）。本板只针对这一颗芯片，不与其他 20 脚 MCU 混用。

---

## 1. 官方引脚（`CH32X035DS0.PDF` V2.1 表 2-2）

| 脚  | 名称         | 功能 / 备注                         |
| --- | ------------ | ----------------------------------- |
| 1   | PA6          | SPI1_MISO / ADC6                    |
| 2   | PA7 (=PB0)   | SPI1_MOSI，与 PB0 内部合封（注 10） |
| 3   | PB1          | USART4_RX / ADC9                    |
| 4   | PB7          | RST 功能脚                          |
| 5   | PC16 (=PC11) | USB D−，与 PC11 合封（注 4）        |
| 6   | PC17 (=PC10) | USB D+，BOOT 检测脚（注 8）         |
| 7   | GND          | 电源                                |
| 8   | PC18         | SWDIO / DIO / PIOC_IO0              |
| 9   | VDD          | 电源                                |
| 10  | PA9          | 通用 IO（可重映射 USART4_RX）       |
| 11  | PA11         | I2C1_SDA / C2P1                     |
| 12  | PA10         | I2C1_SCL                            |
| 13  | PC3          | ADC13                               |
| 14  | PA0          | ADC0                                |
| 15  | PA1          | ADC1                                |
| 16  | PA2          | USART2_TX / ADC2                    |
| 17  | PA3          | USART2_RX / ADC3                    |
| 18  | PC19         | SWCLK / DCK / PIOC_IO1              |
| 19  | PA4          | SPI1_CS                             |
| 20  | PA5          | SPI1_SCK                            |

> 注 8：PC17 上电为高进入 BOOT（USB ISP）。
> 注 10：PA7 与 PB0 内部短接合封，禁止两个 IO 同时配成输出。
> 注 4：PC16 与 PC11、PC17 与 PC10 内部短接合封，禁止同组双输出。

---

## 2. 板级功能分配

| 外设                    | 引脚                                                          |
| ----------------------- | ------------------------------------------------------------- |
| LED（低有效）           | PA6(pin1)                                                     |
| KEY（按下接地，内上拉） | PA5(pin20)                                                    |
| BOOT 键                 | PC17(pin6)                                                    |
| USB                     | PC16(pin5) / PC17(pin6)                                       |
| SWD                     | PC18(pin8) / PC19(pin18)                                      |
| 复位                    | PB7(pin4) 的 RST 功能                                         |
| UART                    | USART2：PA2(pin16)/PA3(pin17)                                 |
| I2C                     | PA10(pin12)/PA11(pin11)                                       |
| SPI1                    | CS=PA4(pin19)、SCK=PA5(pin20)、MISO=PA6(pin1)、MOSI=PA7(pin2) |
| ADC                     | PA0/PA1/PA2/PA3/PA4/PA5/PA6/PA7、PB1、PC3                     |

---

## 3. 最小系统（文本原理图）

```text
USB-C J1
  VBUS ── F1(500mA 自恢复) ── 5V ── U2(HT7533-3.3) ── VDD(pin9)
  CC1 ── 5.1k ── GND
  CC2 ── 5.1k ── GND
  D− ── R 22R ── pin5(PC16)
  D+ ── R 22R ── pin6(PC17)
  D+/D− ── U3(CH412K ESD) ── GND

VDD ── C1 100nF ── GND
VDD ── C2 10uF  ── GND

PB7(pin4) ── R2 10k ── VDD      （复用功能 RST，按参考手册使能）
          ├── C3 100nF ── GND
          └── S1(RST 按键) ── GND

PC17(pin6) ── S4(BOOT 按键) ── VDD   （按下上电进 USB ISP；平时浮空/下拉）

PA6(pin1) ── R_LED 1k ── LED ── GND    （低有效）
PA5(pin20) ── S2(KEY 按键) ── GND      （内上拉）

SWD_HEADER: [VDD] [GND] [PB7/RST] [PC18/SWDIO] [PC19/SWCLK]
UART2_HEADER: [PA2 TX] [PA3 RX] [GND] [VDD]
其余引脚全部引到两侧 8×2 排针
```

---

## 4. 选贴（DNP）

单芯片板大部分固定，只保留少量选贴：

| 位号                              | 默认 | 说明                                  |
| --------------------------------- | ---- | ------------------------------------- |
| U2 HT7533                         | 贴   | 3.3V LDO；5V 直供时 DNP 并焊 0R 旁路  |
| R_BYPASS 0R                       | DNP  | 5V 直供时贴（CH32X033 支持 2.0–5.5V） |
| USB 通路(22R×2 + CH412K + 5.1K×2) | 贴   | 不用 USB 时 DNP，PC16/PC17 作普通 IO  |
| S4 BOOT 键                        | 贴   | 不用 USB ISP 时可 DNP                 |
| R_LED 1k + LED                    | 贴   | 不需要指示灯时 DNP                    |
| 32.768k 晶振                      | DNP  | CH32X033 无此晶振脚，不涉及           |

---

## 5. BOM

见 `hardware/BOM.csv`。

---

## 6. 调试与量产检查

1. 空片、已烧录、异常固件三种状态都能通过 SWD 或 USB ISP 重新下载。
2. 上电默认进用户程序；BOOT 键 + 上电进 USB ISP，作为救砖路径。
3. PC16/PC11、PC17/PC10、PA7/PB0 三组合封脚不同时配输出。
4. 复位脚 PB7 的复用功能含 RST（表 2-2）；需外部复位按键时，请按参考手册使能
   PB7 的 RST 功能，不使能时 PB7 作普通 IO 使用。
5. VDD 就近 100nF；USB D+/D− 串 22R、CH412K 做 ESD。
