# CH32V407RET6／CH32V467RET6 八路读卡主控

- [RET-R0 EVT 转接板](ret_evt_adapter.kicad_pro) 接官方开发板 P7、P9、P12，把八路卡条接口和两路串口引出。调试和以太网使用 EVT 板上的接口。
- [RET6 正式主控板](ret_controller.kicad_pro) 可选装 CH32V407RET6 或 CH32V467RET6，封装为 LQFP64，尺寸 7 × 7 mm，脚距 0.4 mm。板上包含 25 MHz 晶振、复位、WCH-Link 调试、内置 PHY 的 10/100M 以太网和一路 USB-C 设备口。

两块板均配套 [1.8 V MFF2 卡条](../mff2/README.md)。每路通过一个 2.54 mm 单排 11 针排针接卡条 J1，第二条卡条从第一条的 J2 级联。每路的 DIO、RCLK 和送往线束的 CLK 独立，SER、SHCP、OE_N 共用。

## MCU 脚号与 EVT 排针

| 用途 | MCU 引脚 / 脚号 | EVT 排针 | 本路 RCLK，引脚 / 脚号及排针 |
| --- | --- | --- | --- |
| SIM1 · USART1 | PA9 / 44 | P9.14 | PC1 / 9 · P7.12 |
| SIM2 · USART2 | PA2 / 16 | P7.18 | PC3 / 11 · P7.14 |
| SIM3 · USART3 | PB10 / 40 | P9.9 | PC5 / 24 · P7.25 |
| SIM4 · USART4 | PC10 / 52 | P9.21 | PA0 / 14 · P7.16 |
| SIM5 · USART5 | PC12 / 54 | P9.23 | PA1 / 15 · P7.17 |
| SIM6 · USART6 | PC0 / 8 | P7.11 | PA3 / 17 · P7.19 |
| SIM7 · USART7 | PC2 / 10 | P7.13 | PA8 / 43 · P9.13 |
| SIM8 · USART8 | PC4 / 23 | P7.24 | PC13 / 2 · P7.5 |
| LOG · USART9 重映射 01 | PA4 / 19 TX，PA5 / 20 RX | P7.20，P7.21 | — |
| CMD · USART10 重映射 01 | PB8 / 61 TX，PB9 / 62 RX | P12.8，P12.9 | — |
| CLK · TIM8_CH1 重映射 | PB6 / 59 | P12.6 | — |
| SER / SHCP / OE_N | PB13 / 36、PB15 / 38、PB12 / 35 | P9.6、P9.8、P9.5 | — |

USART1–8 使用默认 TX 引脚做单线智能卡 I/O。LOG、CMD 为 **3.3 V TTL** 串口，TX/RX 以 MCU 为方向基准，可分别接 USB 转 TTL 串口。CMD 对应 Cmder 环境中的串口终端。

## 卡条接口与供电

| 针 | 信号 |
| --- | --- |
| 1、11 | GND |
| 2 | 3.3 V VLOGIC |
| 3 | SER |
| 4 | SHCP |
| 5 | 本路 RCLK |
| 6 | OE_N，10 kΩ 上拉，启动时禁用选卡矩阵 |
| 7 | 1.8 V V_SIM |
| 8 | 本路缓冲后的 1.8 V CLK |
| 9 | 预留 |
| 10 | 本路 1.8 V 双向开漏 DIO |

两片 RS0104YQ 共提供八路双向转换，A 侧 1.8 V、B 侧 3.3 V。SN74LVC244ADW 在 1.8 V 下把 TIM8 时钟分成八路。卡条 CLK 保留缓冲器或 0 Ω 的装配选项。

EVT 版从 P9.1 获取 3.3 V 逻辑电源，SIM 的 1.8 V 来自外部稳压电源。正式版采用外部稳压后的 3.3 V 和 1.8 V 双输入，两路共地。卡条第 7 脚直接连 SIM 电源，供电模块和线束按实装数量的启动电流及末端电压选型。

## 正式主控的 USB1 与 MCU 选贴

- USB1 使用 PA11（46 脚）和 PA12（47 脚）分别传输 D− 和 D+。该 USB-C 口为自供电设备端，CC1、CC2 各用一颗 5.1 kΩ 下拉。VBUS 用于检测连接，主控与卡条继续用外部电源。
- PA10（45 脚）检测低有效的 VBUS 信号。应用固件需在检测到 VBUS 后启用 USB PHY，掉线时停用。PB6（59 脚）继续输出 TIM8_CH1 卡时钟。
- 第 34 脚的两颗电容在 407 装配时空贴，467 装配时实装 100 nF 与 2.2 µF。第 34 脚在 467 上是内部 PSRAM 电源输出，与卡条 1.8 V 电源隔离。18 脚在两个型号上均为 3.3 V VDD。
- 布板时在主 VDD 第 32 脚就近放置 100 nF 和 10 µF，在 VDDK 第 27 脚就近放置 100 nF 和 2.2 µF。USB1 差分对按 90 Ω 布线，ESD 器件靠近连接器。

## 固件与样机

现有固件使用 VET 封装引脚。RET6 需应用本页引脚表和重映射，并把日志切到 USART9。卡条使能同时释放 RST，固件须先开启接收再选通并等待 ATR。CMD 命令处理、USB 设备功能及 VBUS 检测、PCB 和两种 MCU 的实板联调待完成。

级联两条卡条时，实测 CLK 占空比和边沿、DIO 低电平与释放后的上升沿。RS0104YQ 的低电平规格按输入不高于 0.15 V 测试，需检查 SIM 经 4067 回传的电平裕量。 [RS0104 数据手册](https://www.run-ic.com/upload/goods/20230707/202307071652434147.pdf)

MCU 与 EVT 排针依据 `CH32V407EVT/PUB/CH32V4x7SCH.pdf` 第 1 页，复用依据 `Doc/RM/CH32V407RM.PDF` 表 10-20 至 10-30。
