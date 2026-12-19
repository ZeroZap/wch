# USB2P 上位机

这是 USB2P 的命令行上位机，通过标准 USB CDC ACM 串口与 CH32X035 固件通信。

## 安装

```bash
python -m pip install -r requirements.txt
```

## 使用

列出串口：

```bash
python usb2p.py list
```

查询设备：

```bash
python usb2p.py --port COM5 info
python usb2p.py --port COM5 gpio-caps
python usb2p.py --port COM5 adc-caps
```

GPIO、ADC 和 PWM：

```bash
python usb2p.py --port COM5 gpio-cfg B 0 OUT
python usb2p.py --port COM5 gpio-write B 0 1
python usb2p.py --port COM5 gpio-read B 0
python usb2p.py --port COM5 adc-read 1
python usb2p.py --port COM5 adc-read 3
python usb2p.py --port COM5 pwm-config 1 1000 500
python usb2p.py --port COM5 pwm-duty 1 250
python usb2p.py --port COM5 pwm-stop 1
```

外设读写：

```bash
python usb2p.py --port COM5 uart-mode NORMAL
python usb2p.py --port COM5 uart-flow RTSCTS
python usb2p.py --port COM5 uart-config 115200 8 N 1
python usb2p.py --port COM5 uart-status
python usb2p.py --port COM5 uart-errors
python usb2p.py --port COM5 uart-errors CLEAR
# RS-485 手动方向：发送前 DE=1，发送后 DE=0
python usb2p.py --port COM5 uart-rs485 MANUAL
python usb2p.py --port COM5 uart-de 1
python usb2p.py --port COM5 uart-write 010203
python usb2p.py --port COM5 uart-de 0
python usb2p.py --port COM5 uart-config 57600 8 E 2
python usb2p.py --port COM5 uart-write 010203
python usb2p.py --port COM5 uart-read 16
python usb2p.py --port COM5 i2c-config 400000
python usb2p.py --port COM5 i2c-recover
python usb2p.py --port COM5 eeprom-config 16 20
python usb2p.py --port COM5 spi-config 0 6000000 MSB
python usb2p.py --port COM5 i2c-xfer 0x44 2400 6
python usb2p.py --port COM5 spi-xfer 9F000000
python usb2p.py --port COM5 uart-mode RS485
python usb2p.py --port COM5 uart-rs485 AUTO
python usb2p.py --port COM5 uart-flow NONE
python usb2p.py --port COM5 uart-config 115200 8 N 1
python usb2p.py --port COM5 uart-de 1
python usb2p.py --port COM5 uart-write 010203
python usb2p.py --port COM5 uart-de 0
python usb2p.py --port COM5 uart-mode ISO7816
python usb2p.py --port COM5 iso-config 9600 DIRECT
python usb2p.py --port COM5 iso-apdu 00A4040000
python usb2p.py --port COM5 eeprom-read 0x50 0x20 1 16
python usb2p.py --port COM5 flash-id
python usb2p.py --port COM5 flash-read 0x000000 16
python usb2p.py --port COM5 pd-status
```

发送原始命令：

```bash
python usb2p.py --port COM5 raw "INFO"
```

## 详细配置和批量应用

可使用 `usb2p_profile.json` 作为模板。配置项包括：

- `gpio`: `port`、`pin`、`mode`、`pull`、可选 `value`
- `adc`: `channels` 或 `[start, count]` 扫描
- `pwm`: `channel`、`frequency_hz`、`duty_permille`
- `uart`: `baudrate`、`data_bits` (`8`)、`parity` (`N`/`E`/`O`)、`stop_bits` (`1`/`2`)、`mode`、`flow`，以及 RS-485 可选的 `rs485_direction`/`de`
- `iso7816`: `baudrate`、`convention`（当前仅 `DIRECT`）
- `i2c`: `clock_hz`（10 kHz～400 kHz）
- `eeprom`: `page_size`、`timeout_ms`
- `spi`: `mode`、`clock_hz`、`MSB/LSB`
- `commands`: 任意固件已支持的原始命令

先检查命令但不连接设备：

```bash
python usb2p.py --port COM5 apply-profile usb2p_profile.json --dry-run
```

应用配置：

```bash
python usb2p.py --port COM5 apply-profile usb2p_profile.json
```

当前固件能力限制会被上位机主动校验：UART 支持 8 数据位、N/E/O 校验、1/2 停止位，以及 NORMAL 模式下的 RTS/CTS；真正的 9-bit 数据帧尚未纳入 HEX 协议。PWM 当前只支持通道 1；I2C 时钟支持 10 kHz 到 400 kHz；ADC 通道 2、5、6、7、10、11 分别被 SPI/I2C 占用。RS-485 使用 CK 引脚作为 DE/RE，支持 AUTO/MANUAL 方向控制。

ISO-7816 当前提供 `ISO CFG` 和 `ISO APDU`，用于直接 T=0 字节传输。`INVERSE` convention 会返回 `ERR UNSUPPORTED`，因为完整 ISO-7816 需要反向电平、RST、CLK、I/O 半双工、上拉和电平保护电路；当前硬件只连接普通 USART TX/RX，不能宣称完整智能卡接口。

`spi-xfer` 对应固件当前固定的 Flash CS、mode 0、8-bit、MSB first 配置；SPI 模式/速率/CS、EEPROM 页大小等参数尚未开放。EEPROM 写仍使用固定写周期等待，调用方必须避免跨器件页边界。

`COM5` 替换为设备管理器中实际的 CDC 端口。固件命令以 CR/LF 结束，响应以 `OK` 或 `ERR` 开头；多行 `HELP` 以 `OK END` 结束。当前工具为单命令模式，每次执行连接一次设备并等待完整响应。profile 按顺序应用但不是事务，失败不会回滚已应用配置。`I2C RECOVER` 会使用 GPIO 模拟开漏时钟恢复总线，要求 SDA/SCL 外部上拉；`UART ERRORS` 查询并可用 `CLEAR` 清理 UART 错误状态。
