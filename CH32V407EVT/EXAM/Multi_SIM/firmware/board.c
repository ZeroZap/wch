#include "board.h"
#include "sim.h"
#include "debug.h"

#define SHIFT_DATA GPIO_Pin_13
#define SHIFT_CLOCK GPIO_Pin_15
#define SAFE_OE GPIO_Pin_0
#define USART_ERRORS (USART_FLAG_PE | USART_FLAG_FE | USART_FLAG_NE | USART_FLAG_ORE)
#define FAST __attribute__((interrupt("WCH-Interrupt-fast")))

static const struct {
    USART_TypeDef *uart;
    GPIO_TypeDef *data_port, *latch_port;
    uint16_t data_bit, latch_bit;
    IRQn_Type irq;
} pins[SIM_LANES] = {
#define SIM_PIN(lane, uart, data_port, data_bit, latch_port, latch_bit) \
    [lane] = {uart, GPIO##data_port, GPIO##latch_port, 1u << data_bit, 1u << latch_bit, uart##_IRQn},
#include "pins.def"
#undef SIM_PIN
};

static struct {
    volatile uint16_t rx[32];
    volatile uint8_t head, tail, tx_result;
    volatile bool tx_active, overflow;
} uart_state[SIM_LANES];

static volatile uint32_t milliseconds;
static uint32_t random_fallback = 0x33dc5f11;

uint32_t board_millis(void)
{
    return milliseconds;
}

void FAST TIM2_IRQHandler(void)
{
    TIM_ClearITPendingBit(TIM2, TIM_IT_Update);
    ++milliseconds;
}

static void gpio(GPIO_TypeDef *port, uint16_t bit, GPIOMode_TypeDef mode)
{
    GPIO_InitTypeDef config = {.GPIO_Pin = bit, .GPIO_Mode = mode, .GPIO_Speed = GPIO_Speed_High};
    GPIO_Init(port, &config);
}

static void shift_byte(uint8_t value)
{
    for (unsigned bit = 0x80; bit; bit >>= 1) {
        if (value & bit)
            GPIOB->BSHR = SHIFT_DATA;
        else
            GPIOB->BCR = SHIFT_DATA;
        Delay_Us(1);
        GPIOB->BSHR = SHIFT_CLOCK;
        Delay_Us(1);
        GPIOB->BCR = SHIFT_CLOCK;
    }
}

void board_sim_frame(unsigned lane, uint8_t far_mux, uint8_t far_control,
                     uint8_t near_mux, uint8_t near_control)
{
    shift_byte(far_mux);
    shift_byte(far_control);
    shift_byte(near_mux);
    shift_byte(near_control);
    pins[lane].latch_port->BSHR = pins[lane].latch_bit;
    Delay_Us(1);
    pins[lane].latch_port->BCR = pins[lane].latch_bit;
}

void board_sim_uart(unsigned lane, bool enable)
{
    USART_TypeDef *uart = pins[lane].uart;
    NVIC_DisableIRQ(pins[lane].irq);
    USART_ITConfig(uart, USART_IT_TC, DISABLE);
    USART_Cmd(uart, DISABLE);
    (void)uart->STATR;
    (void)uart->DATAR;
    uart_state[lane].head = uart_state[lane].tail = 0;
    uart_state[lane].overflow = false;
    uart_state[lane].tx_active = false;
    if (enable) {
        USART_Cmd(uart, ENABLE);
        NVIC_ClearPendingIRQ(pins[lane].irq);
        NVIC_EnableIRQ(pins[lane].irq);
    }
}

void board_sim_send(unsigned lane, uint8_t byte)
{
    USART_TypeDef *uart = pins[lane].uart;
    uart_state[lane].tx_result = SIM_TX_OK;
    uart_state[lane].tx_active = true;
    USART_SendData(uart, byte);
    USART_ITConfig(uart, USART_IT_TC, ENABLE);
}

sim_tx board_sim_sent(unsigned lane)
{
    return uart_state[lane].tx_active ? SIM_TX_WAIT : (sim_tx)uart_state[lane].tx_result;
}

sim_rx board_sim_receive(unsigned lane, uint8_t *byte)
{
    if (uart_state[lane].overflow)
        return SIM_RX_FAULT;
    uint8_t tail = uart_state[lane].tail;
    if (tail == uart_state[lane].head)
        return SIM_RX_NONE;
    uint16_t sample = uart_state[lane].rx[tail];
    uart_state[lane].tail = (tail + 1) & 31;
    *byte = (uint8_t)sample;
    return (sim_rx)(sample >> 8);
}

static void handle_uart(unsigned lane)
{
    USART_TypeDef *uart = pins[lane].uart;
    uint16_t flags = uart->STATR;
    if (flags & (USART_FLAG_RXNE | USART_ERRORS)) {
        uint8_t byte = (uint8_t)uart->DATAR;
        if (uart_state[lane].tx_active) {
            if (flags & (USART_FLAG_NE | USART_FLAG_ORE))
                uart_state[lane].tx_result = SIM_TX_FAULT;
            else if (flags & USART_FLAG_FE)
                uart_state[lane].tx_result = SIM_TX_NACK;
        } else {
            unsigned result = SIM_RX_BYTE;
            if (flags & (USART_FLAG_FE | USART_FLAG_NE | USART_FLAG_ORE))
                result = SIM_RX_FAULT;
            else if (flags & USART_FLAG_PE)
                result = SIM_RX_PARITY;
            uint8_t head = uart_state[lane].head;
            uint8_t next = (head + 1) & 31;
            if (next == uart_state[lane].tail)
                uart_state[lane].overflow = true;
            else {
                uart_state[lane].rx[head] = (uint16_t)((result << 8) | byte);
                uart_state[lane].head = next;
            }
        }
    }
    if (flags & USART_FLAG_TC) {
        USART_ITConfig(uart, USART_IT_TC, DISABLE);
        uart_state[lane].tx_active = false;
    }
}

#define SIM_PIN(lane, uart, data_port, data_bit, latch_port, latch_bit) \
    void FAST uart##_IRQHandler(void) { handle_uart(lane); }
#include "pins.def"
#undef SIM_PIN

bool board_random(uint32_t *value)
{
    uint32_t deadline = board_millis() + 20;
    do {
        if (RNG_GetFlagStatus(RNG_FLAG_CECS) || RNG_GetFlagStatus(RNG_FLAG_SECS))
            return false;
        if (RNG_GetFlagStatus(RNG_FLAG_DRDY)) {
            *value = RNG_GetRandomNumber();
            return true;
        }
    } while (!sim_due(board_millis(), deadline));
    return false;
}

uint32_t board_lwip_rand(void)
{
    if (RNG_GetFlagStatus(RNG_FLAG_DRDY) && !RNG_GetFlagStatus(RNG_FLAG_CECS) &&
        !RNG_GetFlagStatus(RNG_FLAG_SECS))
        return RNG_GetRandomNumber();
    random_fallback ^= random_fallback << 13;
    random_fallback ^= random_fallback >> 17;
    random_fallback ^= random_fallback << 5;
    return random_fallback;
}

void board_watchdog(void)
{
    IWDG_ReloadCounter();
}

void board_fault(void)
{
    GPIOD->BSHR = SAFE_OE;
    NVIC_SystemReset();
    for (;;)
        ;
}

void FAST HardFault_Handler(void) { board_fault(); }
void FAST NMI_Handler(void) { board_fault(); }

void board_init(void)
{
    RCC_PB2PeriphClockCmd(RCC_PB2Periph_AFIO | RCC_PB2Periph_GPIOA | RCC_PB2Periph_GPIOB |
        RCC_PB2Periph_GPIOC | RCC_PB2Periph_GPIOD | RCC_PB2Periph_TIM8 |
        RCC_PB2Periph_USART1, ENABLE);
    RCC_PB1PeriphClockCmd(RCC_PB1Periph_TIM2 | RCC_PB1Periph_USART2 | RCC_PB1Periph_USART3 |
        RCC_PB1Periph_USART4 | RCC_PB1Periph_USART5 | RCC_PB1Periph_USART6 |
        RCC_PB1Periph_USART7 | RCC_PB1Periph_USART8, ENABLE);

    /* Shared OE is released by the external pull-up during reset. */
    GPIOD->BSHR = SAFE_OE;
    gpio(GPIOD, SAFE_OE, GPIO_Mode_Out_OD);
    GPIOB->BCR = SHIFT_DATA | SHIFT_CLOCK;
    gpio(GPIOB, SHIFT_DATA | SHIFT_CLOCK, GPIO_Mode_Out_PP);
    Delay_Init();

    /* EVT MAC_RAW system clock sets PCLK1/PCLK2 and TIM8 to 200 MHz. */
    RCC_ClocksTypeDef clocks;
    RCC_GetClocksFreq(&clocks);
    if (clocks.PCLK1_Frequency != 200000000 || clocks.PCLK2_Frequency != 200000000)
        board_fault();
    TIM_TimeBaseInitTypeDef tick = {.TIM_Period = 999, .TIM_Prescaler = 199,
                                   .TIM_CounterMode = TIM_CounterMode_Up};
    TIM_TimeBaseInit(TIM2, &tick);
    TIM_ClearITPendingBit(TIM2, TIM_IT_Update);
    TIM_ITConfig(TIM2, TIM_IT_Update, ENABLE);
    NVIC_EnableIRQ(TIM2_IRQn);
    TIM_Cmd(TIM2, ENABLE);
    TIM_TimeBaseInitTypeDef clock = {.TIM_Period = 55, .TIM_CounterMode = TIM_CounterMode_Up};
    TIM_OCInitTypeDef pulse = {.TIM_OCMode = TIM_OCMode_PWM1,
        .TIM_OutputState = TIM_OutputState_Enable, .TIM_Pulse = 28,
        .TIM_OCPolarity = TIM_OCPolarity_High, .TIM_OCIdleState = TIM_OCIdleState_Reset};
    TIM_TimeBaseInit(TIM8, &clock);
    TIM_OC1Init(TIM8, &pulse);
    gpio(GPIOC, GPIO_Pin_6, GPIO_Mode_AF_PP);
    TIM_CtrlPWMOutputs(TIM8, ENABLE);
    TIM_Cmd(TIM8, ENABLE);

    for (unsigned lane = 0; lane < SIM_LANES; ++lane) {
        USART_TypeDef *uart = pins[lane].uart;
        pins[lane].latch_port->BCR = pins[lane].latch_bit;
        gpio(pins[lane].latch_port, pins[lane].latch_bit, GPIO_Mode_Out_PP);
        gpio(pins[lane].data_port, pins[lane].data_bit, GPIO_Mode_AF_OD);
        USART_InitTypeDef config = {
            .USART_BaudRate = 9601, .USART_WordLength = USART_WordLength_9b,
            .USART_StopBits = USART_StopBits_1_5, .USART_Parity = USART_Parity_Even,
            .USART_Mode = USART_Mode_Tx | USART_Mode_Rx,
            .USART_HardwareFlowControl = USART_HardwareFlowControl_None
        };
        USART_Init(uart, &config);
        USART_SmartCardCmd(uart, ENABLE);
        USART_SmartCardNACKCmd(uart, ENABLE);
        USART_SetGuardTime(uart, 1);
        USART_ITConfig(uart, USART_IT_RXNE, ENABLE);
        USART_ITConfig(uart, USART_IT_PE, ENABLE);
        USART_ITConfig(uart, USART_IT_ERR, ENABLE);
        NVIC_SetPriority(pins[lane].irq, 1);
        board_sim_frame(lane, 0x0f, 0, 0x0f, 0);
    }
    GPIOD->BCR = SAFE_OE;
    RCC_HBPeriphClockCmd(RCC_HBPeriph_RNG, ENABLE);
    RCC_RNGCLKConfig(RCC_RNGCLKSource_SYSCLK);
    RNG_Cmd(ENABLE);
    IWDG_WriteAccessCmd(IWDG_WriteAccess_Enable);
    IWDG_SetPrescaler(IWDG_Prescaler_64);
    IWDG_SetReload(3000);
    IWDG_ReloadCounter();
    IWDG_Enable();
}
