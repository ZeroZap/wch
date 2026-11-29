# Strip_Games — WS2812 灯带街机（三合一）

把 [`CH32X033_WS2812_Arcade_Games.md`](CH32X033_WS2812_Arcade_Games.md) 的设计落地
成一个可编译、可上板、可 USB 升级的工程：

- **驱动**：`WS2812_Panel_IAP/User/ws2812.c` 原样复用（PIOC 硬件单线、限流、抖动）
- **框架**：`IAP_USB_SIGNED` 的应用侧（链接在 `0x2800`，10 KB boot + 50 KB app）
- **游戏**：能量对波 / 拆弹轮盘 / 1D 跑酷，逻辑移植自设计文档

`WS2812_Panel_IAP` 和 `IAP_USB_SIGNED` **没有任何改动**，本目录是独立工程。

## 目录

```
Strip_Games/
├── User/
│   ├── main.c            三个游戏 + 蜂鸣器音效 + 帧循环
│   ├── strip_usb.c/.h    USB CDC 命令（INFO/PING/SET_GAME/SET_BRIGHT/UPGRADE）
│   ├── board_config.h    封装/引脚表（LQFP48 / TSSOP20）
│   ├── game_config.h     LED 数、帧率、亮度、驱动宏
│   ├── wsp_config.h      驱动宏的转 include（ws2812.c 依赖）
│   ├── ws2812.c/.h       ← 拷贝自 WS2812_Panel_IAP
│   ├── RGB1W.c/.h        ← PIOC 机器码
│   ├── wsp_gamma.c/.h    ← gamma/占空比表
│   ├── wsp_tick.c/.h     ← TIM3 1 ms tick
│   ├── usb_cdc.c/.h      ← CDC 端点（PID 1A86:FE0E）
│   ├── usb_desc.c/.h     ← 描述符，产品名 "Strip Games"
│   ├── app_iap.c/.h      ← 写 0xF100 UPGRADE flag + 复位
│   └── system_* / ch32x035_* ← 标准外设库胶水
├── Ld/Link.ld            app @0x2800 / 50 KB，RAM 16 KB（高 4 KB 归 PIOC）
├── tools/build.sh        编译 + 签名打包 + factory.bin
├── tools/stripctl.py     主机侧 USB 调试工具
├── GAMEPLAY.md           玩法规则、时序、颜色/音效对照
└── .gitignore            build/
```

## 硬件接线

| 功能       | LQFP48（参考板，当前开发目标） | CH32X033 TSSOP20 | 说明                                  |
| ---------- | ------------------------------ | ---------------- | ------------------------------------- |
| WS2812 DIN | **PC7**                        | **PC18**         | PIOC IO0；PC7 走重映射，保留 SDI 调试 |
| P1 按键    | PA0                            | PA0              | 内部上拉，按下接地                    |
| P2 按键    | PA1                            | PA1              | 内部上拉，按下接地                    |
| 无源蜂鸣器 | **PA2 / TIM2_CH3**             | PA2 / TIM2_CH3   | 50% 方波，不需要外部驱动              |
| USB        | PC16 / PC17                    | PC16 / PC17      | CDC，`1A86:FE0E`                      |

> 设计文档里蜂鸣器写的是 `PA8 / TIM1_CH1`，但 `PA8` 在 TSSOP20 上不存在，
> 这里统一改成 `PA2 / TIM2_CH3`（PinMux 默认复用里就有 `T2C3`）。

供电建议（来自设计文档）：灯带 `VDD` 串一颗 1N4007 降到约 4.3 V，让 3.3 V 逻辑
高电平稳定过阈值；灯带电源并 470~1000 µF 电解电容防爆闪拉低 USB 5 V。软件已把整体
亮度限制在 25%、帧限流 350 mA，普通 USB 口可以带 48 颗。

蜂鸣器为 `PA2 / TIM2_CH3` 推挽输出（`GPIO_Mode_AF_PP` + `TIM_OCMode_PWM1` +
`TIM_OCPolarity_High`），高电平有效，不需要外部上拉。固件支持两种蜂鸣器，用
`WSP_BUZZER_ACTIVE` 选择：

| 类型             | 行为                                            | 构建                                                               |
| ---------------- | ----------------------------------------------- | ------------------------------------------------------------------ |
| 无源（默认）     | 发声时输出音符频率的 50% 方波，音高由代码决定   | `sh tools/build.sh --tssop20 -DGAME_LEDS=64`                       |
| 有源（自带振荡） | 发声时 PA2 常高，静音时低；音高由蜂鸣器自身决定 | `sh tools/build.sh --tssop20 -DGAME_LEDS=64 -DWSP_BUZZER_ACTIVE=1` |

有源蜂鸣器直接由 3.3 V 引脚驱动可能偏小声；若是 5 V 器件，建议加三极管或使用低电平
触发的模块。

## 玩法与按键

完整规则（判定条件、时序、颜色/音效含义、调参）见 [`GAMEPLAY.md`](GAMEPLAY.md)，速查：

| 模式 | 游戏     | 操作                                                                                   |
| ---- | -------- | -------------------------------------------------------------------------------------- |
| 0    | 能量对波 | P1 在左、P2 在右；短按发射，长按 ≥0.5 s 松开打蓄力重击；击穿对面扣 1 格护盾（各 5 格） |
| 1    | 拆弹轮盘 | 红点来回反弹，进入中央绿区时按任意键拆弹；成功一次后加速、绿区缩小，失手重置           |
| 2    | 1D 跑酷  | P1 跳跃（玩家变青色，0.37 s 滞空），P2 发射黄色激光击毁红色障碍                        |

**同时按住 P1+P2 5 秒**（`GAME_SWITCH_MS`）切下一款游戏。按住期间游戏画面和操作完全
不受影响（双键仍按蓄力/射击正常参与），只有满 5 秒才切换；切完需松开双键才能再切。
游戏内任何时候都可以用 USB `SET_GAME` / `stripctl.py --game N` 切换（`--games` 查看）。

## 构建

```sh
sh tools/build.sh                 # LQFP48，默认 48 颗灯
sh tools/build.sh -DGAME_SWITCH_MS=8000    # 切游戏双键长按改成 8 秒
sh tools/build.sh --tssop20 -DGAME_LEDS=64 # CH32X033 TSSOP20（20 脚）
sh tools/build.sh --tssop20 -DGAME_LEDS=64 -DWSP_BUZZER_ACTIVE=1  # 有源蜂鸣器
sh tools/build.sh -DGAME_LEDS=30  # 换灯带长度（24..120 体验最好）
sh tools/build.sh -DGAME_SELFTEST=1        # 硬件自检镜像（灯带渐变 + 蜂鸣器）
sh tools/build.sh --no-pack       # 只出 elf/bin
sh tools/build.sh --standalone    # 链接在 0x0，纯调试用（不经过 boot）
```

### MounRiver Studio 工程

目录中已提供 `.cproject` / `.project` / `.template`，可直接用 MRS 的
`File → Import → Existing Projects into Workspace` 导入，工程名为 `Strip_Games`。
工程内已固定：

- `WSP_BOARD=WSP_BOARD_TSSOP20`
- `GAME_LEDS=64`

即 CH32X033 TSSOP20、64 颗 WS2812。`board_config.h` 的默认值仍是 LQFP48，只影响
命令行构建；改封装或灯数时优先改 `.cproject` 的 Defined symbols。

MRS 构建完成后会自动执行 Post-build steps（`tools/mrs_postbuild.py`），在 `obj/`
生成：

| 文件                       | 用途                         |
| -------------------------- | ---------------------------- |
| `obj/Strip_Games.hex/.bin` | 链接在 `0x2800` 的应用本体   |
| `obj/strip_games.img`      | USB 升级用签名镜像           |
| `obj/factory.bin`          | **调试器直接烧录的完整镜像** |

`factory.bin` 需要 `../IAP_USB_SIGNED/build/boot/boot.bin`；若不存在，post-build 会
打印提示并跳过。先编译 boot：

```sh
cd ../IAP_USB_SIGNED && sh tools/build.sh boot
```

也可以手动运行：

```sh
cd obj && python ../tools/mrs_postbuild.py
```

不用 MRS 时，命令行构建仍可用：

```sh
sh tools/build.sh --tssop20 -DGAME_LEDS=64
```

TSSOP20 的 WS2812 使用 PC18，与 SWDIO 复用：PIOC 要驱动灯带就必须关闭 SWJ。
`board_config.h` 默认在上电后先保持 SWD 可用 2 秒，再释放引脚：

```c
#define WSP_SWJ_RELEASE_DELAY_MS  2000u
```

因此：

- 上电/复位后有约 2 秒窗口可以 attach 调试器或重新烧录（boot 自身的 USB 窗口另计）
- 窗口结束后 SWD 关闭，只能重新上电，或走 USB 升级
- 设为 `0` 可立即接管引脚（灯带更快亮，但没有调试窗口）

```sh
sh tools/build.sh --tssop20 -DGAME_LEDS=64 -DWSP_SWJ_RELEASE_DELAY_MS=0
```

需要单步调试时仍建议使用 LQFP48（PC7，保留 SDI）或 `--standalone` 版本。

### 产物命名

`dist/` 下按「封装 + 灯数 + 变体」命名，避免烧错。游戏镜像的四组组合：

| 按键（PA0/PA1）              | 蜂鸣器       | 文件                                             |
| ---------------------------- | ------------ | ------------------------------------------------ |
| 按下接 GND（默认，内部上拉） | 无源（默认） | `factory_tssop20_64led.bin`                      |
| 按下接 GND                   | 有源         | `factory_tssop20_64led_buzzeractive.bin`         |
| 高电平有效（板上有下拉电阻） | 无源         | `factory_tssop20_64led_btnhigh.bin`              |
| 高电平有效                   | 有源         | `factory_tssop20_64led_btnhigh_buzzeractive.bin` |

硬件自检镜像（不跑游戏/USB，上电先响两声，再 RGB 渐变 + 周期蜂鸣）：

| 蜂鸣器 | 文件                                              |
| ------ | ------------------------------------------------- |
| 无源   | `factory_tssop20_64led_selftest.bin`              |
| 有源   | `factory_tssop20_64led_selftest_buzzeractive.bin` |

USB 升级镜像：`strip_games_tssop20_64led.img`；应用本体（不含 boot）：
`strip_games_tssop20_64led.bin`。每多一个变体（`_btnhigh`/`_buzzeractive`）
对应多一个 `.img`。

`build/` 产物：

| 文件                                       | 用途                                                     |
| ------------------------------------------ | -------------------------------------------------------- |
| `strip_games.elf/.bin/.map`                | 应用本体，链接在 `0x2800`                                |
| `strip_games.img`                          | 签名镜像，给 USB 升级用                                  |
| `factory.bin`                              | **boot + app + 头页 + flag 页**，61952 B，调试器一次刷完 |
| `factory_payload.bin` / `factory_meta.bin` | 需要分区写入的烧录器用                                   |
| `strip_games_standalone.elf/.bin`          | `--standalone` 时生成，链接在 `0x0`                      |

`factory.bin` 需要 `IAP_USB_SIGNED/build/boot/boot.bin`，没有就先编译 boot：

```sh
cd ../IAP_USB_SIGNED && sh tools/build.sh boot
```

## 烧录与升级

```sh
# 1) 调试器一次刷完（生产/换板）
sh ../IAP_USB_SIGNED/tools/flash.sh factory dist/factory_tssop20_64led.bin

# 2) 现场升级：app 已经在跑时，先回 boot
python ../IAP_USB_SIGNED/tools/iap_flash.py --port COM62 --reboot-to-boot
#   等 1A86:FE0E 变成 1A86:FE0D（COM 号通常会变）
python ../IAP_USB_SIGNED/tools/iap_flash.py --port COM61 --image dist/strip_games_tssop20_64led.img

# 3) 硬件自检：不跑游戏和 USB，只验证 PC18 灯带与蜂鸣器
sh ../IAP_USB_SIGNED/tools/flash.sh factory dist/factory_tssop20_64led_selftest.bin

# 4) 调游戏逻辑：不经过 boot，0x0 直接跑，可单步/断点
sh tools/build.sh --standalone
#   烧 build/strip_games_standalone.elf（会覆盖 boot，调完按 1) 刷回来）
```

> 调试器侧不能"只刷 app"：WCH OpenOCD 的 `program` 会整片擦除，会冲掉 `0xF000`
> 头页和 `0xF100` flag 页。调试器永远用 `factory.bin`，换应用走 USB。

无按键升级手势：升级入口只有 USB 命令，按键只负责玩和切游戏。

## 烧录后没反应

按顺序排查：

1. **看 USB**：应用正常运行时枚举为 `1A86:FE0E`（产品名 `Strip Games`）。
   只看到 `1A86:FE0D` 说明还停在 boot，镜像没有被接受；什么设备都没有说明
   固件没跑起来。
2. **确认烧的是哪个文件**：调试器必须烧 `dist/factory_*.bin`（含 boot、头页和
   flag 页），不能烧 `obj/Strip_Games.hex` 或 `strip_games_*.bin`（只有 app）。
3. **PC18 是否被调试口占用**：WCH-Link 接着时 PC18 是 SWDIO。拔掉调试器再上电，
   或者确认应用已过 2 秒释放窗口（`WSP_SWJ_RELEASE_DELAY_MS`）。
4. **先刷自检镜像**：`factory_tssop20_64led_selftest.bin`（有源蜂鸣器选
   `factory_tssop20_64led_selftest_buzzeractive.bin`）。它不上 USB、不跑游戏，
   只做 RGB 渐变 + 蜂鸣器。能亮说明 PC18/灯带正常，问题在游戏或 USB；不亮则
   查灯带供电/共地/DIN 接线。
5. **蜂鸣器无声**：确认类型。无源蜂鸣器用默认镜像；有源蜂鸣器用
   `factory_tssop20_64led_buzzeractive.bin`（或 `-DWSP_BUZZER_ACTIVE=1` 重新编译）。
   5 V 蜂鸣器直接接 3.3 V 引脚也可能声音很小。
6. **电源**：64 颗全亮瞬时电流大，USB 口或杜邦线压降过大时会复位或颜色异常。

TSSOP20 上没有可用的调试串口（PB10 未引出），代码已把 `printf` 编译为空。

## USB 协议

帧格式与 boot 完全一致：

```
A5 5A | CMD | LEN_L LEN_H | PAYLOAD | CRC8        CRC8 poly 0x07, init 0
回复：CMD | 0x80，其余字段相同
```

| CMD    | 名称       | payload | 说明                                             |
| ------ | ---------- | ------- | ------------------------------------------------ |
| `0x01` | INFO       | —       | 回 `ver, leds, fps, game, bright, 0,0,0`         |
| `0x02` | PING       | ≤56 B   | 原样回显                                         |
| `0x10` | SET_GAME   | 1 B     | `0` 能量对波 / `1` 拆弹 / `2` 跑酷               |
| `0x11` | SET_BRIGHT | 1 B     | 驱动全局亮度 0..255（RAM，掉电恢复默认）         |
| `0x20` | UPGRADE    | —       | 先 ACK，再写 `0xF100` UPGRADE flag 并复位进 boot |

主机侧工具：

```sh
python tools/stripctl.py --port COM62 --info
python tools/stripctl.py --port COM62 --ping 00112233
python tools/stripctl.py --port COM62 --game 2
python tools/stripctl.py --port COM62 --bright 64
python tools/stripctl.py --port COM62 --upgrade
```

`stripctl.py` 复用 `IAP_USB_SIGNED/tools/iap_flash.py` 的 `Link`（同一套帧/CRC
实现），只需要 `pyserial`。

## 尺寸与余量

| 封装    | flash（`.bin`） | 占 50 KB 槽 | RAM（data+bss，另加 2 KB 栈） | 占 16 KB |
| ------- | --------------- | ----------- | ----------------------------- | -------- |
| LQFP48  | 20280 B         | 40%         | 3496 B                        | 21%      |
| TSSOP20 | 15424 B         | 30%         | 3480 B                        | 21%      |

LQFP48 比 TSSOP20 多约 4.9 KB，差在调试串口的 `printf`（`%u/%s` 走 libc）。

`Ld/Link.ld` 有 `ASSERT(_ebss <= ...)`，RAM 溢出直接编译失败；FLASH 由
`LENGTH = 50K` 兜底。

## 和 `WS2812_Panel_IAP` 的关系

| 项          | `WS2812_Panel_IAP`        | 这里                                   |
| ----------- | ------------------------- | -------------------------------------- |
| 用途        | 蛇形灯带 + 图片/特效/字库 | 48 颗一维灯带的小游戏                  |
| WS2812 驱动 | PIOC                      | **同一份拷贝，未改**                   |
| 链接        | `0x2800` / 50 KB          | 相同                                   |
| USB PID     | `0xFE0E`                  | 相同                                   |
| gamma       | 开                        | **关**（游戏是加色混合，gamma 会失真） |
| 限流        | 按面板几何算              | 350 mA 固定                            |

## 注意

- **TSSOP20 尚未实测**（手头没有板子），只保证编译通过、引脚表与 PinMux CSV 一致。
  该封装上 WS2812 用 PC18，会关掉 SDI，调试只能 `--standalone` + LQFP48。
- **boot 只剩 <400 B 余量**（9964 / 10240），不要往 boot 加功能；需要更多能力请
  另开 boot 版本。
- **`-flto` 不可用**：会让 weak 向量覆盖 strong handler，上板后卡在
  `mcause=0x8000000e`。`tools/build.sh` 里已经去掉。
- **PIOC 占用 RAM 高 4 KB**（`0x20004000..0x20004FFF`），所以 C 运行时只给 16 KB。
- **跳转必须走 `SW_Handler`**：直接函数指针跳 `0x2800` 会因 `csrw 0xbc0` 非法指令卡死。
- key 变了要重新打包：`iap_pack.py` 与 boot 共用
  `IAP_USB_SIGNED/boot/User/img_key.c`；`-D` 覆盖时两边必须一致。
