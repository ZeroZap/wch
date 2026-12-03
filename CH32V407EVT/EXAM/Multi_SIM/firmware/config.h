#ifndef MULTI_SIM_CONFIG_H
#define MULTI_SIM_CONFIG_H

/* Copy site_config.example.h to site_config.h for local overrides. */
#if __has_include("site_config.h")
#include "site_config.h"
#endif

#ifndef SIM_DEVICE_ID
#define SIM_DEVICE_ID "evt-multi-sim"
#endif
#ifndef SIM_LANE_COUNTS
#define SIM_LANE_COUNTS {64, 0, 0, 0, 0, 0, 0, 0}
#endif
#ifndef SIM_RESCAN_SECONDS
#define SIM_RESCAN_SECONDS 0u
#endif
#ifndef SIM_USE_DHCP
#define SIM_USE_DHCP 0
#endif
#ifndef SIM_LOCAL_IP
#define SIM_LOCAL_IP "192.168.1.50"
#endif
#ifndef SIM_LOCAL_MASK
#define SIM_LOCAL_MASK "255.255.255.0"
#endif
#ifndef SIM_GATEWAY
#define SIM_GATEWAY "192.168.1.1"
#endif
#ifndef SIM_BROKER_IP
#define SIM_BROKER_IP "192.168.1.100"
#endif
#ifndef SIM_BROKER_PORT
#define SIM_BROKER_PORT 1883
#endif
#ifndef SIM_MQTT_USER
#define SIM_MQTT_USER NULL
#endif
#ifndef SIM_MQTT_PASSWORD
#define SIM_MQTT_PASSWORD NULL
#endif

#endif
