# USB2P — CH32X035 USB 外设桥

USB2P 将 CH32X035 枚举为标准 USB CDC ACM 串口，通过 ASCII 命令控制 GPIO、ADC、I2C、SPI，并提供 EEPROM、W25Qxx SPI Flash 和 USB-PD Source Capability 监测。

## 默认引脚

| 功能                        | 引脚                     |
| --------------------------- | ------------------------ |
| USBFS DM / DP               | PC16 / PC17              |
| USB-PD CC1 / CC2            | PC14 / PC15              |
| SPI1 CS / SCK / MISO / MOSI | PA12 / PA11 / PA9 / PA10 |
| I2C1 SCL / SDA              | PA13 / PA14              |
| ADC A1～A4                  | PA1 / PA2 / PA3 / PA4    |
| 通用 GPIO IO0～IO7          | PA16～PA23               |
| PWM 输出 TIM2_CH1           | PA0                      |
| USART3 TX / RX              | PB3 / PB4                |
| USART3 CK / RS-485 DE       | PB5                      |
| USART3 CTS / RTS            | PB6 / PB7                |

默认配置位于 `User/board_config.h`，以 `Pinmux.md` 的 48-pin `CH32X035C8T6` 分配为板级基准。通用 `GPIO CFG` 只开放 PA16～PA23；ADC 只开放 PA1～PA4。SPI1 使用 `GPIO_PartialRemap2_SPI1`，I2C1 使用 `GPIO_PartialRemap1_I2C1`。remap 编号是依据 Pinmux 功能名后缀与 SDK remap 定义对应得到，仍应使用官方 AF 表或真机信号验证。

I2C 引脚必须按目标器件电压安装外部上拉电阻。CH32X035 内部没有 USB-C Sink 所需的 5.1 kΩ Rd，CC1/CC2 必须使用合规的外部 Rd 与保护电路。不要把高于 MCU 允许范围的 VBUS 直接接到 GPIO/ADC。

## 串口协议

- 标准 CDC ACM，无需厂商专用协议；Linux/macOS 通常免驱，Windows 10/11 使用系统 `usbser`。
- 命令以 CR 或 LF 结束，不区分大小写。
- 成功响应：`OK ...`；失败响应：`ERR <原因>`；多行 `HELP` 以 `OK END` 结束。
- 固件包含 8 深度命令 FIFO，可接收同一 USB OUT 包内的多条完整命令；队列满返回 `ERR QUEUE_FULL`。
- 数值支持十进制或 `0x` 前缀；二进制数据使用连续十六进制，例如 `9F000000`。
- 单次数据长度最多 64 字节。
- ADC 支持 `ADC CFG <SAMPLE_CYCLES> <AVERAGE> <VREF_MV>`：采样周期 4～11，平均次数 1/2/4/8/16；VREF 仅用于毫伏换算，必须按实际硬件标定。

发送 `HELP` 可查看命令摘要。

### 示例

```text
INFO
GPIO CFG A 16 OUT
GPIO WRITE A 16 1
GPIO READ A 16
ADC READ 1
UART CFG 115200
UART WRITE 010203
UART READ 16

I2C XFER 0x50 00 16
I2C XFER 0x44 2400 6
EEPROM READ 0x50 0x20 1 16
EEPROM WRITE 0x50 0x20 1 01020304

SPI XFER 9F000000
FLASH ID
FLASH READ 0x000000 16
FLASH WRITE 0x000100 DEADBEEF
FLASH ERASE4K 0x000000 CONFIRM

PD STATUS
PD PDO
```

`FLASH WRITE` 是 W25Qxx Page Program，不自动擦除，且一次写入不能跨越 256 字节页边界。`FLASH ERASE4K` 必须带 `CONFIRM`，以减少脚本误擦风险。当前 `SPI XFER` 固定使用 Flash CS、mode 0、8-bit、MSB first 和固定分频，不是完整通用 SPI 控制器。

UART 对外支持常用 `8N1/8E1/8O1` 及 1/2 停止位；校验模式在硬件中使用 9-bit word length，以保留 8 个数据位。协议暂不支持真正的 9-bit 数据帧。RTS/CTS 只允许用于 `NORMAL`，PB5 在 `RS485` 下作为 DE/RE 控制，在 `ISO7816` 下作为 CK，两种用途不能同时启用。

ISO-7816 当前仅为 direct-convention T=0 字节传输原型，不含卡电源、RST、卡检测、ATR、procedure byte、WWT/BWT、T=1 或 inverse convention，不能作为完整智能卡接口。

## USB-PD 行为与限制

PD 实现复用 SDK 的 `USBPD_SNK` 状态机：

- 监听并解析 Source Capabilities；
- `PD PDO` 返回固定电源 PDO 的电压和最大电流；
- 固件只请求第一个 PDO（通常为 5 V），命令接口不提供任意升压操作；
- SDK 示例本身未实现基于 VBUS 的可靠拔出检测，因此产品化硬件应增加 VBUS 分压检测，并据此清理连接状态；
- PPS/APDO 会从可显示的固定 PDO 列表中剔除。

## 构建

用 MounRiver Studio 打开 `USB2P.wvproj`，目标为 `CH32X035C8T6`。工程链接 `../SRC` 下的 SDK Core、Peripheral、Startup 和 Debug 源码，使用 `Ld/Link.ld` 从 Flash 起始地址构建普通独立固件。

本工程源自 SDK 的 USBFS device 和 USBPD SNK 示例，USB 中断仅搬运数据；命令解析和慢速外设操作在主循环执行。I2C、SPI 和 Flash 等待均有限时，不会沿用 SDK 示例中的无限等待。

硬件接线分配与完整真机测试流程见 [HARDWARE_TEST.md](HARDWARE_TEST.md)。
