/********************************** (C) COPYRIGHT *******************************
 * File Name          : main.c
 * Description        : CH32X033F8P6 TSSOP20 minimal dev board demo.
 *
 *   - LED on PA6 (pin 1), active-low.
 *   - KEY on PA5 (pin 20), active-low with internal pull-up.
 *     Holding KEY makes the LED blink faster.
 *********************************************************************************
 * Copyright (c) 2021 Nanjing Qinheng Microelectronics Co., Ltd.
 * Attention: This software (modified or not) and binary are used for
 * microcontroller manufactured by Nanjing Qinheng Microelectronics.
 *******************************************************************************/

#include "debug.h"
#include "board_config.h"

int main(void)
{
    GPIO_InitTypeDef GPIO_InitStructure = {0};

    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_1);
    Delay_Init();

    /* LED：推挽输出 */
    RCC_APB2PeriphClockCmd(X033_LED_PORT_RCC, ENABLE);
    GPIO_InitStructure.GPIO_Pin   = X033_LED_PIN;
    GPIO_InitStructure.GPIO_Mode  = GPIO_Mode_Out_PP;
    GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(X033_LED_PORT, &GPIO_InitStructure);

    /* KEY：上拉输入 */
    RCC_APB2PeriphClockCmd(X033_KEY_PORT_RCC, ENABLE);
    GPIO_InitStructure.GPIO_Pin   = X033_KEY_PIN;
    GPIO_InitStructure.GPIO_Mode  = GPIO_Mode_IPU;
    GPIO_Init(X033_KEY_PORT, &GPIO_InitStructure);

    X033_LED_OFF();

    while (1) {
        X033_LED_ON();
        Delay_Ms(120);
        X033_LED_OFF();

        if (GPIO_ReadInputDataBit(X033_KEY_PORT, X033_KEY_PIN) == Bit_RESET) {
            Delay_Ms(120);   /* 按住 KEY：快闪 */
        } else {
            Delay_Ms(500);   /* 松开：慢闪 */
        }
    }
}
