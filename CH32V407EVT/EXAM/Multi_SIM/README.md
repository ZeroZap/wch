# CH32V407 EVT 多路 SIM 读卡

工程面向 CH32V407VET6 和 CH32V407VET-R0 评估板。卡片信息限 **ICCID 与 IMSI**。固件按槽读取 T=0 直约定 SIM／USIM，将结果通过板载 RJ45 直接发给 MQTT 3.1.1 Broker。

| 配置 | 实装 | 一路上传条数 |
| --- | --- | --- |
| 首次验证 | 一路、一块模组、第一组 16 槽 | 16 |
| 基础 | 每路一块 64 槽模组，最多八路 | 64 |
| 扩展 | 每路两块相同模组，最多八路 | 128 |

官方 EVT 通过排针线束直接为卡条提供 5 V、3.3 V、控制信号和 USART 单线 I/O。每条 64 槽卡条用一位拨码统一设定电压，两条相同卡条可接成 128 槽。每路选择和复位独立，允许同时等待各路卡片响应。槽号和通道号从零开始。

## 工程入口

- [工作原理（纯文字版）](PRINCIPLES.md)
- [开发与烧录计划](DEVELOPMENT.md)
- [硬件接线与供电](hardware/README.md)
- [官方 EVT 接线图](hardware/evt_carrier.kicad_pro)
- [可级联 64 槽卡条原理图](hardware/sim_module.kicad_pro)
- [64 位 MFF2 贴片版 PCB，固定 1.8 V](hardware/mff2/README.md)
- [MounRiver 工程](Multi_SIM.wvproj)
- [验收步骤](tests/ACCEPTANCE.md)

## 构建固件

需要 Python 3.12+ 和 WCH RISC-V GCC 15。命令在本目录执行。把 [配置示例](firmware/site_config.example.h) 复制为本地的 `firmware/site_config.h`，填写唯一 `SIM_DEVICE_ID`、IPv4 网络和 Broker。默认启用 USART1 的 64 槽，静态地址为 `192.168.1.50`，Broker 为 `192.168.1.100:1883`。只验证一组时把该路改为 16，级联两条时改为 128。卡座版断电后通过拨码选电压。MFF2 贴片版使用固定 1.8 V。

~~~powershell
python tools/build.py --gcc 'C:\path\to\riscv32-wch-elf-gcc.exe'
~~~

构建脚本校验固定版本 lwIP 2.2.0 的 SHA-256，可用 `--lwip-archive` 指定本地归档。产物位于 `build/Multi_SIM.elf`、`.hex`、`.bin` 和 `.map`。使用 IDE 时先运行 `python tools/build.py --prepare`，再导入 `Multi_SIM.wvproj`。命令行构建是本次验证过的路径。

## 接收 MQTT 数据

~~~powershell
python -m pip install -r tools/requirements.txt
python tools/receiver.py --broker 192.168.1.100 --db sim-batches.sqlite3
~~~

分别为设备和接收器配置 Broker ACL。设备发布 `sim/{device_id}/batches`，订阅同设备的 `sim/{device_id}/acks`。接收器需要反向权限。接收器可通过 `--user` 和 `SIM_RECEIVER_PASSWORD` 配置凭据。`tools/mosquitto-local.conf` 只监听本机，用于主机测试。EVT 联调使用配置有受控局域网监听地址的 Broker。MQTTs 留到后续版本。

一轮扫描有一个 `scan_id`，每路形成一个 `batch_id`。例如卡记录 `{"slot":0,"status":"ok","iccid":"0987654321098765432","imsi":"012345678901234"}`。`slot`、`status` 和批次字段用于定位和重传。读不到的标识用 `null`，保留已成功读取的标识。

接收器提交 SQLite 事务后，用 QoS 1 发回紧凑 JSON `{"batch_id":"原批次ID"}`。设备仅在收到匹配的应用层 ACK 后释放批次。断网重连使用原 ID 重发。重新上电生成新 ID 并重新扫描。默认完成后空闲，`SIM_RESCAN_SECONDS` 可启用周期扫描。

## 验证命令

~~~powershell
python tests/run.py --cc 'C:\path\to\gcc.exe'
python tools/check_hardware.py --kicad-cli 'C:\path\to\kicad-cli.exe'
~~~

启动 `mosquitto -c tools/mosquitto-local.conf` 后，可以另开终端运行 `python tests/mqtt_loopback.py`，验证接收器的 ACK 和去重。

主机测试使用合成 ATR、APDU 和标识。实卡兼容性、电压、波形、吞吐和板端 MQTT 联调见实板验收。
