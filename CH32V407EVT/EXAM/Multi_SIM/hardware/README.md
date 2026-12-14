# 硬件工程

| KiCad 10 工程 | 用途 |
| --- | --- |
| [64 位 MFF2 卡条](mff2/sim_strip.kicad_pro) | 主原理图为 `sim_strip.kicad_sch`，SIM 00–63 复用 `sim_card.kicad_sch`，PCB 为 `sim_strip.kicad_pcb` |
| [RET-R0 EVT 转接板](ret_controller/ret_evt_adapter.kicad_pro) | 接官方开发板的排针，引出八路卡条和 LOG、CMD 串口 |
| [RET6 正式主控板](ret_controller/ret_controller.kicad_pro) | 兼容 CH32V407RET6／CH32V467RET6，含供电、以太网、八路卡条接口、两路串口和一路 USB1 |

联调时任选一套主控方案，通过 2.54 mm 排针接同一款卡条。每路由主控接第一条的 J1，第一条的 J2 可接第二条的 J1，扩展至 128 位。

- [卡条接线、装配和 PCB 状态](mff2/README.md)
- [卡条单页网络连接总图](mff2/overview.html)
- [主控侧排针对照与供电](ret_controller/README.md)
