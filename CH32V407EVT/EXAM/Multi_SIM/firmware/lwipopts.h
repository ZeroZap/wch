#ifndef MULTI_SIM_LWIPOPTS_H
#define MULTI_SIM_LWIPOPTS_H

#include "config.h"

#define NO_SYS                        1
#define SYS_LIGHTWEIGHT_PROT          0
#define LWIP_NETCONN                  0
#define LWIP_SOCKET                   0
#define LWIP_IPV4                     1
#define LWIP_IPV6                     0
#define LWIP_DHCP                     SIM_USE_DHCP
#define LWIP_DNS                      0
#define LWIP_IGMP                     0
#define LWIP_STATS                    0
#define LWIP_NETIF_HOSTNAME           0
#define MEM_ALIGNMENT                 4
#define MEM_SIZE                      (35 * 1024)
#define PBUF_POOL_SIZE                8
#define PBUF_POOL_BUFSIZE             1536
#define MEMP_NUM_TCP_PCB              4
#define MEMP_NUM_TCP_SEG              20
#define TCP_MSS                       1460
#define TCP_WND                       (3 * TCP_MSS)
#define TCP_SND_BUF                   (5 * TCP_MSS)
#define TCP_QUEUE_OOSEQ               0
#define MQTT_OUTPUT_RINGBUF_SIZE      16384
#define MQTT_VAR_HEADER_BUFFER_LEN    192
#define MQTT_CONNECT_TIMOUT           15
#define MQTT_REQ_TIMEOUT              30

#endif
