# CH32X033_TSSOP20

CH32X033F8P6（TSSOP20）最小开发板示例工程。

- 引脚分配见 `User/board_config.h` 与 `HARDWARE.md`。
- 默认演示：`PA6`(pin1) 上的 LED 慢闪，按住 `PA5`(pin20) 的 KEY 快闪。
- 本工程是 TSSOP20 兼容板系列的第一个落地工程，兼容性总文档见
  `Doc/Boards/TSSOP20_Universal_DevBoard.md`（含多芯片兼容矩阵与选贴方案）。

## 目录

```
CH32X033_TSSOP20/
├── User/
│   ├── main.c            演示程序
│   ├── board_config.h    引脚映射（官方 表2-2）
│   ├── ch32x035_it.c/.h  中断处理
│   ├── ch32x035_conf.h   外设配置头
│   └── system_ch32x035.c/.h  系统时钟（48MHz HSI）
├── Ld/Link.ld            链接脚本（0x0，62K Flash / 20K RAM）
├── tools/build.sh        编译脚本
├── hardware/
│   ├── pinmap.csv        引脚表
│   └── BOM.csv           BOM
├── HARDWARE.md           硬件设计
└── README.md
```

## 编译

需要 WCH 的 RISC-V 工具链（MounRiver Studio 自带，或单独安装
`riscv-none-embed-gcc`）。找到工具链后：

```sh
# 方式一：指定工具链 bin 目录
export RISCV_GCC_BIN="/d/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Toolchain/RISC-V Embedded GCC/bin"
sh tools/build.sh

# 方式二：PATH 里已有 riscv-none-embed-gcc
sh tools/build.sh
```

产物在 `build/`：`ch32x033_tssop20.elf/.hex/.bin/.map`。

## 烧录

- **WCH-LinkE（SWD）**：接 `VDD/GND/PC18(SWDIO)/PC19(SWCLK)`，打开
  `build/ch32x033_tssop20.hex` 烧录。
- **USB ISP**：按住 BOOT 键（PC17 拉高）上电进入 BOOT，用 WCHISPTool 通过
  USB 烧录。
