#ifndef USB2P_USBFS_DEVICE_H
#define USB2P_USBFS_DEVICE_H

#include "ch32x035_usb.h"
#include "debug.h"

#define USB2P_CDC_PACKET_SIZE 64U

extern volatile u8 USBFS_DevConfig;

void USBFS_RCC_Init(void);
void USBFS_Device_Init(FunctionalState state, PWR_VDD voltage);
u8 CDC_Read(u8 *data, u8 max_len);
u8 CDC_Write(const u8 *data, u8 len);
u8 CDC_TxReady(void);

#endif
