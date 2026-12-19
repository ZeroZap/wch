# CH32X035C8T6 USB2P Pinmux

> 本表是 48-pin 板级分配基准。固件当前已落实 USBFS、USB-PD、SPI1、
> I2C1、ADC A1～A4、GPIO IO0～IO7、TIM2_CH1 和 USART3。
> `MISO_2/MOSI_2/SCK_2` 按 SDK 的 `GPIO_PartialRemap2_SPI1` 实现，
> `SCL_1/SDA_1` 按 `GPIO_PartialRemap1_I2C1` 实现；该 remap 对应关系仍需
> 官方 AF 表或真机波形最终确认。

| Pin  | GPIO | Default Function | Final Function |
| ---- | ---- | ---------------- | -------------- |
| 1    | PA15 | TX2/RTX          | TX2            |
| 2    | PA16 | IO0              | IO0            |
| 3    | PA17 | IO1              | IO1            |
| 4    | PA18 | IO2              | IO2            |
| 5    | PA19 | IO3              | IO3            |
| 6    | PA20 | IO4              | IO4            |
| 7    | PA21 | IO5              | IO5            |
| 8    | PA22 | IO6              | IO6            |
| 9    | PA23 | IO7              | IO7            |
| 10   | PA0  | A0/T2C1          | Timer2         |
| 11   | PA1  | A1               | A1             |
| 12   | PA2  | A2               | A2             |
| 13   | PA3  | A3               | A3             |
| 14   | PA4  | A4               | A4             |
| 15   | PA5  | A5               | UART4          |
| 16   | PA6  | A6/T3C1          | I2C_INT0       |
| 17   | PA7  | CTS4_1           | CTS4           |
| 18   | PC6  | KEY/LED          | I2C_INT1       |
| 19   | PC7  | PIOC_IO0_1       | PIOC_IO        |
| 20   | PB0  | TX4              | TX4            |
| 21   | PB1  | RX4              | RX4            |
| 22   | PB2  | CK4/DE           | CK4            |
| 23   | PB3  | TX3              | TX3            |
| 24   | PB4  | RX3              | RX3            |
| 25   | PB5  | CK3/DET          | CK3/DET        |
| 26   | PB6  | CTS3             | CTS3           |
| 27   | PB7  | RTS3             | RTS3           |
| 28   | PB8  | KEY              | KEY            |
| 29   | PB9  | T1C1/ PWM 检测   | Timer1         |
| 30   | PB10 | TX1              | TX1            |
| 31   | PB11 | RX1              | RX1            |
| 32   | PC16 | UDM              | UDM            |
| 33   | PC17 | UDP              | UDP            |
| 34   | PC18 | DIO/PIOC_IO1     | SWDIO          |
| 35   | PB12 | KEY/LED          | LED            |
| 36   | PB13 | KEY/LED          | I2C_INT2       |
| 37   | PC19 | DCK/PIOC_IO1     | SWCLK          |
| 38   | PC14 | CC1              | CC1            |
| 39   | PC15 | CC2              | CC2            |
| 40   | PA8  | RTS4             | RTS4           |
| 41   | PA9  | MISO_2           | MISO           |
| 42   | PA10 | MOSI_2           | MOSI           |
| 43   | PA11 | SCK_2            | SCK            |
| 44   | PA12 | CS_2             | CS             |
| 45   | PA13 | SCL_1            | SCL            |
| 46   | PA14 | SDA_1            | SDA            |
| 47   | GND  | GND              | GND            |
| 48   | VDD  | VDD              | VDD            |

## 固件资源状态

### 已落实

- PA16～PA23：通用 GPIO IO0～IO7；这是 `GPIO CFG/READ/WRITE` 唯一开放范围。
- PA0：TIM2_CH1 PWM 输出。
- PA1～PA4：ADC A1～A4。
- PB3/PB4/PB5/PB6/PB7：USART3 TX/RX/CK(DE)/CTS/RTS。
- PA9/PA10/PA11/PA12：SPI1 MISO/MOSI/SCK/CS。
- PA13/PA14：I2C1 SCL/SDA。
- PC16/PC17：USBFS DM/DP；PC14/PC15：USB-PD CC1/CC2。

### 已保留但当前协议未实现

- PA15：USART2 TX；未分配配套 RX，当前不可作为完整 UART 端口。
- PA5、PA7、PA8、PB0～PB2：USART4 相关资源。PA5 的具体 UART4 信号不明确，
  且 TX4/RX4 已分配在 PB0/PB1，需原理图和 AF 表确认后再实现。
- PB10/PB11：USART1 TX/RX。
- PA6、PC6、PB13：I2C_INT0～2；PC7：PIOC_IO；PB8：KEY；PB12：LED。
- PC18/PC19：调试接口，不允许通用 GPIO 占用。

### 冲突和限制

- PB5 的 USART3 CK、ISO-7816 CK 和 RS-485 DE 互斥，不能同时启用。
- PB6/PB7 的 CTS/RTS 仅在 USART3 `NORMAL` 模式使用。
- PB9 是 TIM1_CH1/PWM 检测输入，但 TIM1 当前用于 1 ms 系统和 PD 调度；
  在迁移系统时基前不能启用 PB9 PWM 检测。
- I2C1 必须配置外部上拉；CC1/CC2、VBUS、ADC 输入必须有符合电压范围的保护。
