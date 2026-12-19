# USB2P 功能完整性审核

审核目标：CH32X035C8T6 48-pin 单 CDC ACM USB-to-Port 检测工具。

## 当前结论

工程已达到“可编译、可进行样机联调”的阶段，但尚不能标记为硬件验证完成或量产就绪。固件和上位机已按 `Pinmux.md` 的 C8T6 48-pin 分配收敛；最终完整性仍取决于官方 AF 表、实际板卡电气设计以及真机回归测试。

## 已实现并完成构建验证

- USBFS 单 CDC ACM 枚举框架和 CR/LF ASCII 命令协议
- 8 深度命令 FIFO，可处理同一 USB 包内的多条命令
- GPIO 配置、读写和能力查询；按板级分配仅开放 PA16～PA23
- ADC PA1～PA4 单通道读取和扫描；支持采样周期、平均次数和 VREF 换算配置
- TIM2_CH1 PWM 1 Hz～1 MHz、0～1000‰；频率计算使用 64 位中间值
- USART3 常规 UART：8N/E/O、1/2 stop；UART 错误状态查询/清理
- NORMAL 模式 RTS/CTS 配置入口
- RS-485 AUTO/MANUAL DE 控制；AUTO 所有发送超时路径释放 DE
- I2C 10 kHz～400 kHz、组合写读、NACK/总线错误识别和 `I2C RECOVER` GPIO 总线恢复
- EEPROM 基础读写、页边界分段写和 ACK polling；通过 `EEPROM CFG` 配置页大小/写超时
- SPI mode 0～3、分频速率、MSB/LSB 配置；W25Qxx ID/读/页写/4K 擦除
- USB-PD 状态和 Source PDO 查询
- ISO-7816 direct-convention T=0 字节传输原型入口
- Python CLI、raw 命令、JSON profile、dry-run、参数校验和 `spi-xfer`
- 多行 `HELP` 使用 `OK END` 结束标记
- CDC line coding、配置值和接口号的基础 EP0 校验

## 必须真机验证

1. USB 枚举、Windows `usbser` 绑定、反复插拔和 USB reset。
2. 一个 CDC OUT 包包含多条命令时，响应顺序和队列满行为。
3. PWM 1 Hz、1 kHz、65,536 Hz、1 MHz 的示波器频率和占空比。
4. UART 8N1、8E1、8O1、8N2 的逻辑分析仪帧格式。
5. USART3 RTS/CTS 在 PB7/PB6 的硬件流控和实际握手行为。
6. RS-485 PB5 DE 极性、发送完成释放时间和总线冲突行为。
7. I2C 1/2/3/64 字节读、设备 NACK、SDA 被拉低后的恢复。
8. EEPROM 不同器件的页边界和写周期。
9. W25Qxx 擦写、掉电和非法地址边界。
10. PD 接入、拔出、Source Capability 更新和异常报文。

## 硬件阻塞项

必须依据官方 CH32X035C8T6 数据手册 AF 表及最终原理图确认：

- SPI1 PA9～PA12 是否对应 `GPIO_PartialRemap2_SPI1`
- I2C1 PA13/PA14 是否对应 `GPIO_PartialRemap1_I2C1`
- PC14/PC15/PC16/PC17 的 USB-PD/USBFS 电气连接
- USART3 PB3～PB7 的 AF 映射及 PB5 在 USART CK 与 GPIO DE 间切换行为
- 外部 RS-485 收发器的 DE/RE 接法和有效电平
- I2C 外部上拉、USB-C CC Rd、VBUS 检测/保护
- ISO-7816 所需电源、RST、CARD_DET、单线 I/O、电平转换和保护

SDK 工程目录中未找到目标芯片 PDF。当前 remap 编号根据 `Pinmux.md` 功能名后缀和 SDK 宏推断，不能替代官方 AF 表或真机验证。

## 已知功能边界

- UART 不支持真正的 9-bit 数据帧；HEX 协议只传输 8-bit 字节。
- `UART MODE` 只开放 NORMAL/RS485；ISO 必须通过原子 `ISO CFG` 进入。
- ISO-7816 不是完整智能卡栈：无 ATR、T=0 procedure byte、WWT/BWT、T=1、inverse convention、卡电源和复位控制。
- `SPI XFER` 仍固定使用 Flash CS、8-bit 和单次事务 CS；mode/速率/位序可配置，但暂不支持多 CS、CS 保持、16-bit 或三线 SPI。
- EEPROM 已支持页大小配置、自动分页和 ACK polling，但尚无写后读取校验和器件容量识别。
- CDC EP1 notification 端点尚未发送 SERIAL_STATE 通知。
- CDC RX 已扩展为 256-byte ring buffer；慢外设操作期间仍不提供高吞吐流式传输和 TX ring buffer。
- ADC VREF 当前是用户配置的换算参数，不是内部/外部参考的自动测量或校准结果。
- PB9/TIM1_CH1 的 PWM 检测尚未实现；TIM1 当前被 1 ms 系统/PD 调度占用。
- USART1、USART2、USART4、I2C_INT、KEY、LED 和 PIOC 仅按 Pinmux 保留，协议尚未实现。
- profile 顺序执行而非事务，失败不会回滚已应用配置。
- USB-PD 仍基于 SDK sink 示例，只请求第一个 PDO，不支持 PPS/任意电压控制。

## 量产前退出条件

- 完成官方 pinout/AF 交叉核对并更新 `User/board_config.h`
- 为每个外设建立真实硬件测试夹具和自动回归记录
- 决定是否实现通用 SPI、EEPROM 自动分页和完整 ISO-7816；否则冻结并公开当前边界
- 增加 USB 枚举/控制请求、协议 parser 和 Python mock serial 自动测试（当前测试使用标准库 `unittest`，无需 pytest）
- 对 PD/USB/RS-485/ISO 电气部分完成原理图与保护设计审核
