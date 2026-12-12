/********************************** (C) COPYRIGHT *******************************
 * File Name          : board_config.h
 * Description        : Pin map for the CH32X033F8P6 TSSOP20 minimal dev board.
 *
 * Official pinout (CH32X035DS0.PDF V2.1, 表2-2 CH32X033引脚定义):
 *
 *   pin 1  PA6           SPI1_MISO / ADC6
 *   pin 2  PA7 (=PB0)    SPI1_MOSI（与 PB0 内部合封，注10）
 *   pin 3  PB1           USART4_RX / ADC9
 *   pin 4  PB7           RST 功能脚
 *   pin 5  PC16 (=PC11)  USB D-（与 PC11 合封，注4）
 *   pin 6  PC17 (=PC10)  USB D+ / BOOT 检测脚（注8）
 *   pin 7  GND
 *   pin 8  PC18          SWDIO / DIO / PIOC_IO0
 *   pin 9  VDD
 *   pin 10 PA9           通用 IO（可重映射 USART4_RX）
 *   pin 11 PA11          I2C1_SDA / C2P1
 *   pin 12 PA10          I2C1_SCL
 *   pin 13 PC3           ADC13
 *   pin 14 PA0           ADC0
 *   pin 15 PA1           ADC1
 *   pin 16 PA2           USART2_TX / ADC2
 *   pin 17 PA3           USART2_RX / ADC3
 *   pin 18 PC19          SWCLK / DCK / PIOC_IO1
 *   pin 19 PA4           SPI1_CS
 *   pin 20 PA5           SPI1_SCK
 *********************************************************************************
 * Copyright (c) 2021 Nanjing Qinheng Microelectronics Co., Ltd.
 * Attention: This software (modified or not) and binary are used for
 * microcontroller manufactured by Nanjing Qinheng Microelectronics.
 *******************************************************************************/
#ifndef __BOARD_CONFIG_H
#define __BOARD_CONFIG_H

#include "ch32x035.h"

/*------------------------------------------------------------------------------
 * LED —— pin 1 = PA6，低电平点亮
 *------------------------------------------------------------------------------*/
#define X033_LED_PORT           GPIOA
#define X033_LED_PIN            GPIO_Pin_6
#define X033_LED_PORT_RCC       RCC_APB2Periph_GPIOA
#define X033_LED_ON()           GPIO_WriteBit(X033_LED_PORT, X033_LED_PIN, Bit_RESET)
#define X033_LED_OFF()          GPIO_WriteBit(X033_LED_PORT, X033_LED_PIN, Bit_SET)

/*------------------------------------------------------------------------------
 * KEY —— pin 20 = PA5，按下接地，使用内部上拉
 *------------------------------------------------------------------------------*/
#define X033_KEY_PORT           GPIOA
#define X033_KEY_PIN            GPIO_Pin_5
#define X033_KEY_PORT_RCC       RCC_APB2Periph_GPIOA

/*------------------------------------------------------------------------------
 * BOOT —— pin 6 = PC17，上电为高进入 USB ISP（注8）
 *------------------------------------------------------------------------------*/
#define X033_BOOT_PORT          GPIOC
#define X033_BOOT_PIN           GPIO_Pin_17
#define X033_BOOT_PORT_RCC      RCC_APB2Periph_GPIOC

/*------------------------------------------------------------------------------
 * USB —— pin 5/6 = PC16(DM) / PC17(DP)
 *------------------------------------------------------------------------------*/
#define X033_USB_DM_PORT        GPIOC
#define X033_USB_DM_PIN         GPIO_Pin_16
#define X033_USB_DP_PORT        GPIOC
#define X033_USB_DP_PIN         GPIO_Pin_17
#define X033_USB_PORT_RCC       RCC_APB2Periph_GPIOC

/*------------------------------------------------------------------------------
 * SWD —— pin 8/18 = PC18(DIO) / PC19(DCK)
 *------------------------------------------------------------------------------*/
#define X033_SWDIO_PORT         GPIOC
#define X033_SWDIO_PIN          GPIO_Pin_18
#define X033_SWCLK_PORT         GPIOC
#define X033_SWCLK_PIN          GPIO_Pin_19
#define X033_SWD_PORT_RCC       RCC_APB2Periph_GPIOC

/*------------------------------------------------------------------------------
 * USART2 —— pin 16/17 = PA2(TX) / PA3(RX)
 *------------------------------------------------------------------------------*/
#define X033_UART2_PORT         GPIOA
#define X033_UART2_TX_PIN       GPIO_Pin_2
#define X033_UART2_RX_PIN       GPIO_Pin_3
#define X033_UART2_PORT_RCC     RCC_APB2Periph_GPIOA

/*------------------------------------------------------------------------------
 * I2C1 —— pin 12/11 = PA10(SCL) / PA11(SDA)
 *------------------------------------------------------------------------------*/
#define X033_I2C1_PORT          GPIOA
#define X033_I2C1_SCL_PIN       GPIO_Pin_10
#define X033_I2C1_SDA_PIN       GPIO_Pin_11
#define X033_I2C1_PORT_RCC      RCC_APB2Periph_GPIOA

/*------------------------------------------------------------------------------
 * SPI1 —— CS/SCK/MISO/MOSI = pin19/20/1/2 = PA4/PA5/PA6/PA7
 *------------------------------------------------------------------------------*/
#define X033_SPI1_PORT          GPIOA
#define X033_SPI1_CS_PIN        GPIO_Pin_4
#define X033_SPI1_SCK_PIN       GPIO_Pin_5
#define X033_SPI1_MISO_PIN      GPIO_Pin_6
#define X033_SPI1_MOSI_PIN      GPIO_Pin_7
#define X033_SPI1_PORT_RCC      RCC_APB2Periph_GPIOA

#endif /* __BOARD_CONFIG_H */
