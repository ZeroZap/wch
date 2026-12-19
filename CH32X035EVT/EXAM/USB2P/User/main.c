#include "PD_Process.h"
#include "ch32x035_usbfs_device.h"
#include "command.h"
#include "debug.h"
#include "peripheral_bridge.h"

volatile UINT8 Tim_Ms_Cnt;
static volatile u32 system_ms;

void TIM1_UP_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));

static void Timer_Init(void) {
  TIM_TimeBaseInitTypeDef timer = {0};
  NVIC_InitTypeDef nvic = {0};
  RCC_APB2PeriphClockCmd(RCC_APB2Periph_TIM1, ENABLE);
  timer.TIM_Period = 999;
  timer.TIM_Prescaler = 48 - 1;
  timer.TIM_ClockDivision = TIM_CKD_DIV1;
  timer.TIM_CounterMode = TIM_CounterMode_Up;
  TIM_TimeBaseInit(TIM1, &timer);
  TIM_ClearITPendingBit(TIM1, TIM_IT_Update);
  TIM_ITConfig(TIM1, TIM_IT_Update, ENABLE);
  nvic.NVIC_IRQChannel = TIM1_UP_IRQn;
  nvic.NVIC_IRQChannelPreemptionPriority = 1;
  nvic.NVIC_IRQChannelSubPriority = 1;
  nvic.NVIC_IRQChannelCmd = ENABLE;
  NVIC_Init(&nvic);
  TIM_Cmd(TIM1, ENABLE);
}

int main(void) {
  u32 last_pd_detect = 0;
  NVIC_PriorityGroupConfig(NVIC_PriorityGroup_1);
  SystemCoreClockUpdate();
  Delay_Init();
  USART_Printf_Init(115200);
  printf("USB2P CH32X035 peripheral bridge\r\n");

  Bridge_Init();
  PD_Init();
  Timer_Init();
  Command_Init();
  USBFS_RCC_Init();
  USBFS_Device_Init(ENABLE, PWR_VDD_SupplyVoltage());

  while (1) {
    TIM_ITConfig(TIM1, TIM_IT_Update, DISABLE);
    Tmr_Ms_Dlt = Tim_Ms_Cnt - Tmr_Ms_Cnt_Last;
    Tmr_Ms_Cnt_Last = Tim_Ms_Cnt;
    TIM_ITConfig(TIM1, TIM_IT_Update, ENABLE);
    if ((system_ms - last_pd_detect) >= 5U) {
      last_pd_detect = system_ms;
      PD_Ctl.Det_Timer = 0;
      PD_Det_Proc();
    }
    PD_Main_Proc();
    Command_Task();
  }
}

void TIM1_UP_IRQHandler(void) {
  if (TIM_GetITStatus(TIM1, TIM_IT_Update) != RESET) {
    Tim_Ms_Cnt++;
    system_ms++;
    TIM_ClearITPendingBit(TIM1, TIM_IT_Update);
  }
}
