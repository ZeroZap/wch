#include "peripheral_bridge.h"

static GPIO_TypeDef *gpio_port(char port) {
  switch (port) {
  case 'A':
    return GPIOA;
  case 'B':
    return GPIOB;
  case 'C':
    return GPIOC;
  default:
    return 0;
  }
}

static u32 gpio_pin(u8 pin) { return (pin < 24U) ? (1UL << pin) : 0; }
static u8 pwm_active;
static bridge_uart_mode_t uart_mode = BRIDGE_UART_NORMAL;
static bridge_uart_flow_t uart_flow = BRIDGE_UART_FLOW_NONE;
static u8 rs485_de;
static u8 rs485_automatic = 1U;
static u32 uart_baudrate = USB2P_UART_DEFAULT_BAUD;
static u8 uart_data_bits = 8U, uart_parity, uart_stop_bits = 1U;
static u8 uart_errors;
static u32 i2c_clock_hz = 100000UL;
static u8 eeprom_page_size = USB2P_EEPROM_DEFAULT_PAGE_SIZE;
static u16 eeprom_timeout_ms = USB2P_EEPROM_DEFAULT_TIMEOUT_MS;
static u8 spi_mode;
static u8 spi_lsb_first;
static u32 spi_clock_hz = USB2P_SPI_CLOCK_HZ / 8U;
static u8 adc_sample_cycles = USB2P_ADC_DEFAULT_SAMPLE_CYCLES;
static u8 adc_average = USB2P_ADC_DEFAULT_AVERAGE;
static u16 adc_vref_mv = USB2P_ADC_VREF_MV;

static void rs485_de_write(u8 enabled) {
  GPIO_WriteBit(USB2P_RS485_DE_PORT, USB2P_RS485_DE_PIN,
                enabled ? Bit_SET : Bit_RESET);
  rs485_de = enabled ? 1U : 0U;
}

static void uart_ck_gpio(u8 output) {
  GPIO_InitTypeDef gpio = {0};
  gpio.GPIO_Pin = USB2P_UART_CK_PIN;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  gpio.GPIO_Mode = output ? GPIO_Mode_Out_PP : GPIO_Mode_IN_FLOATING;
  GPIO_Init(USB2P_UART_CK_PORT, &gpio);
}

static void uart_ck_af(void) {
  GPIO_InitTypeDef gpio = {0};
  gpio.GPIO_Pin = USB2P_UART_CK_PIN;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  gpio.GPIO_Mode = GPIO_Mode_AF_PP;
  GPIO_Init(USB2P_UART_CK_PORT, &gpio);
}

static u8 gpio_reserved(char port, u8 pin) {
  return port != 'A' || pin < 16U || pin > 23U;
}

static bridge_status_t i2c_error(void) {
  if (I2C_GetFlagStatus(I2C1, I2C_FLAG_AF) != RESET)
    return BRIDGE_ERR_NACK;
  if (I2C_GetFlagStatus(I2C1, I2C_FLAG_BERR) != RESET ||
      I2C_GetFlagStatus(I2C1, I2C_FLAG_ARLO) != RESET ||
      I2C_GetFlagStatus(I2C1, I2C_FLAG_OVR) != RESET)
    return BRIDGE_ERR_TIMEOUT;
  return BRIDGE_OK;
}

static bridge_status_t wait_i2c_event(u32 event) {
  u32 timeout = USB2P_IO_TIMEOUT;
  bridge_status_t status;
  while (!I2C_CheckEvent(I2C1, event)) {
    status = i2c_error();
    if (status != BRIDGE_OK)
      return status;
    if (--timeout == 0)
      return BRIDGE_ERR_TIMEOUT;
  }
  return BRIDGE_OK;
}

static bridge_status_t wait_i2c_flag(u32 flag) {
  u32 timeout = USB2P_IO_TIMEOUT;
  bridge_status_t status;
  while (I2C_GetFlagStatus(I2C1, flag) == RESET) {
    status = i2c_error();
    if (status != BRIDGE_OK)
      return status;
    if (--timeout == 0)
      return BRIDGE_ERR_TIMEOUT;
  }
  return BRIDGE_OK;
}

static bridge_status_t wait_i2c_idle(void) {
  u32 timeout = USB2P_IO_TIMEOUT;
  while (I2C_GetFlagStatus(I2C1, I2C_FLAG_BUSY) != RESET) {
    if (--timeout == 0)
      return BRIDGE_ERR_TIMEOUT;
  }
  return BRIDGE_OK;
}

static void i2c_abort(void) {
  I2C_GenerateSTOP(I2C1, ENABLE);
  I2C_ClearFlag(I2C1, I2C_FLAG_AF);
  I2C_ClearFlag(I2C1, I2C_FLAG_BERR);
  I2C_ClearFlag(I2C1, I2C_FLAG_ARLO);
  I2C_ClearFlag(I2C1, I2C_FLAG_OVR);
  I2C_AcknowledgeConfig(I2C1, ENABLE);
  I2C_NACKPositionConfig(I2C1, I2C_NACKPosition_Current);
  I2C_SoftwareResetCmd(I2C1, ENABLE);
  I2C_SoftwareResetCmd(I2C1, DISABLE);
  Bridge_I2C_Config(i2c_clock_hz);
}

static void i2c_gpio(u32 pin, GPIOMode_TypeDef mode) {
  GPIO_InitTypeDef gpio = {0};
  gpio.GPIO_Pin = pin;
  gpio.GPIO_Mode = mode;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  GPIO_Init(USB2P_I2C_PORT, &gpio);
  if (mode == GPIO_Mode_Out_PP)
    GPIO_ResetBits(USB2P_I2C_PORT, pin);
}

static u16 spi_prescaler(u32 requested_hz, u32 *actual_hz) {
  static const u16 values[] = {
      SPI_BaudRatePrescaler_2,   SPI_BaudRatePrescaler_4,
      SPI_BaudRatePrescaler_8,   SPI_BaudRatePrescaler_16,
      SPI_BaudRatePrescaler_32,  SPI_BaudRatePrescaler_64,
      SPI_BaudRatePrescaler_128, SPI_BaudRatePrescaler_256};
  static const u16 divisors[] = {2U, 4U, 8U, 16U, 32U, 64U, 128U, 256U};
  u8 i;
  for (i = 0; i < 8U; i++) {
    if (USB2P_SPI_CLOCK_HZ / divisors[i] <= requested_hz) {
      *actual_hz = USB2P_SPI_CLOCK_HZ / divisors[i];
      return values[i];
    }
  }
  *actual_hz = USB2P_SPI_CLOCK_HZ / 256U;
  return SPI_BaudRatePrescaler_256;
}

static bridge_status_t spi_byte(u8 value, u8 *received) {
  u32 timeout = USB2P_IO_TIMEOUT;
  while (SPI_I2S_GetFlagStatus(SPI1, SPI_I2S_FLAG_TXE) == RESET)
    if (--timeout == 0)
      return BRIDGE_ERR_TIMEOUT;
  SPI_I2S_SendData(SPI1, value);
  timeout = USB2P_IO_TIMEOUT;
  while (SPI_I2S_GetFlagStatus(SPI1, SPI_I2S_FLAG_RXNE) == RESET)
    if (--timeout == 0)
      return BRIDGE_ERR_TIMEOUT;
  *received = (u8)SPI_I2S_ReceiveData(SPI1);
  return BRIDGE_OK;
}

static void flash_select(u8 selected) {
  GPIO_WriteBit(USB2P_SPI_PORT, USB2P_SPI_CS_PIN,
                selected ? Bit_RESET : Bit_SET);
}

static bridge_status_t flash_wait_ready(void) {
  u32 timeout = USB2P_FLASH_TIMEOUT;
  u8 dummy, status;
  do {
    flash_select(1);
    if (spi_byte(0x05, &dummy) != BRIDGE_OK) {
      flash_select(0);
      return BRIDGE_ERR_TIMEOUT;
    }
    if (spi_byte(0xFF, &status) != BRIDGE_OK) {
      flash_select(0);
      return BRIDGE_ERR_TIMEOUT;
    }
    flash_select(0);
    if ((status & 1U) == 0)
      return BRIDGE_OK;
  } while (--timeout);
  return BRIDGE_ERR_TIMEOUT;
}

static bridge_status_t flash_write_enable(void) {
  u8 dummy;
  flash_select(1);
  if (spi_byte(0x06, &dummy) != BRIDGE_OK) {
    flash_select(0);
    return BRIDGE_ERR_TIMEOUT;
  }
  flash_select(0);
  return BRIDGE_OK;
}

void Bridge_Init(void) {
  GPIO_InitTypeDef gpio = {0};
  I2C_InitTypeDef i2c = {0};
  SPI_InitTypeDef spi = {0};

  RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO | RCC_APB2Periph_GPIOA |
                             RCC_APB2Periph_GPIOB | RCC_APB2Periph_GPIOC |
                             RCC_APB2Periph_ADC1 | RCC_APB2Periph_SPI1,
                         ENABLE);
  RCC_APB1PeriphClockCmd(RCC_APB1Periph_I2C1, ENABLE);
  GPIO_PinRemapConfig(USB2P_SPI_REMAP, ENABLE);
  GPIO_PinRemapConfig(USB2P_I2C_REMAP, ENABLE);
  pwm_active = 0;
  uart_errors = 0;
  uart_mode = BRIDGE_UART_NORMAL;
  uart_flow = BRIDGE_UART_FLOW_NONE;
  rs485_de_write(0);
  uart_ck_gpio(0);

  gpio.GPIO_Pin = USB2P_I2C_SCL_PIN | USB2P_I2C_SDA_PIN;
  gpio.GPIO_Mode = GPIO_Mode_AF_PP;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  GPIO_Init(USB2P_I2C_PORT, &gpio);
  i2c.I2C_ClockSpeed = 100000;
  i2c.I2C_Mode = I2C_Mode_I2C;
  i2c.I2C_DutyCycle = I2C_DutyCycle_2;
  i2c.I2C_OwnAddress1 = 0;
  i2c.I2C_Ack = I2C_Ack_Enable;
  i2c.I2C_AcknowledgedAddress = I2C_AcknowledgedAddress_7bit;
  I2C_Init(I2C1, &i2c);
  I2C_Cmd(I2C1, ENABLE);

  Bridge_I2C_Config(100000UL);
  Bridge_UART_Config(USB2P_UART_DEFAULT_BAUD, 8U, 0U, 1U);

  gpio.GPIO_Pin = USB2P_SPI_CS_PIN;
  gpio.GPIO_Mode = GPIO_Mode_Out_PP;
  GPIO_Init(USB2P_SPI_PORT, &gpio);
  GPIO_SetBits(USB2P_SPI_PORT, USB2P_SPI_CS_PIN);
  gpio.GPIO_Pin = USB2P_SPI_SCK_PIN | USB2P_SPI_MOSI_PIN;
  gpio.GPIO_Mode = GPIO_Mode_AF_PP;
  GPIO_Init(USB2P_SPI_PORT, &gpio);
  gpio.GPIO_Pin = USB2P_SPI_MISO_PIN;
  gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
  GPIO_Init(USB2P_SPI_PORT, &gpio);
  spi.SPI_Direction = SPI_Direction_2Lines_FullDuplex;
  spi.SPI_Mode = SPI_Mode_Master;
  spi.SPI_DataSize = SPI_DataSize_8b;
  spi.SPI_CPOL = SPI_CPOL_Low;
  spi.SPI_CPHA = SPI_CPHA_1Edge;
  spi.SPI_NSS = SPI_NSS_Soft;
  spi.SPI_BaudRatePrescaler = SPI_BaudRatePrescaler_8;
  spi.SPI_FirstBit = SPI_FirstBit_MSB;
  spi.SPI_CRCPolynomial = 7;
  SPI_Init(SPI1, &spi);
  SPI_Cmd(SPI1, ENABLE);

  ADC_CLKConfig(ADC1, ADC_CLK_Div6);
  ADC_DeInit(ADC1);
  {
    ADC_InitTypeDef adc = {0};
    adc.ADC_Mode = ADC_Mode_Independent;
    adc.ADC_ScanConvMode = DISABLE;
    adc.ADC_ContinuousConvMode = DISABLE;
    adc.ADC_ExternalTrigConv = ADC_ExternalTrigConv_None;
    adc.ADC_DataAlign = ADC_DataAlign_Right;
    adc.ADC_NbrOfChannel = 1;
    ADC_Init(ADC1, &adc);
  }
  ADC_Cmd(ADC1, ENABLE);
}

bridge_status_t Bridge_GPIO_Config(char port, u8 pin, u8 output, u8 pull) {
  GPIO_InitTypeDef gpio = {0};
  GPIO_TypeDef *base = gpio_port(port);
  u32 mask = gpio_pin(pin);
  if (!base || !mask)
    return BRIDGE_ERR_ARG;
  if (gpio_reserved(port, pin))
    return BRIDGE_ERR_ARG;
  gpio.GPIO_Pin = mask;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  gpio.GPIO_Mode =
      output
          ? GPIO_Mode_Out_PP
          : (pull == 1U ? GPIO_Mode_IPU
                        : (pull == 2U ? GPIO_Mode_IPD : GPIO_Mode_IN_FLOATING));
  GPIO_Init(base, &gpio);
  return BRIDGE_OK;
}

bridge_status_t Bridge_GPIO_Write(char port, u8 pin, u8 value) {
  GPIO_TypeDef *base = gpio_port(port);
  u32 mask = gpio_pin(pin);
  if (!base || !mask || gpio_reserved(port, pin))
    return BRIDGE_ERR_ARG;
  GPIO_WriteBit(base, mask, value ? Bit_SET : Bit_RESET);
  return BRIDGE_OK;
}

bridge_status_t Bridge_GPIO_Read(char port, u8 pin, u8 *value) {
  GPIO_TypeDef *base = gpio_port(port);
  u32 mask = gpio_pin(pin);
  if (!base || !mask || !value || gpio_reserved(port, pin))
    return BRIDGE_ERR_ARG;
  *value = GPIO_ReadInputDataBit(base, mask) ? 1U : 0U;
  return BRIDGE_OK;
}

bridge_status_t Bridge_I2C_Config(u32 clock_hz) {
  I2C_InitTypeDef i2c = {0};
  if (clock_hz < 10000UL || clock_hz > 400000UL)
    return BRIDGE_ERR_ARG;
  I2C_Cmd(I2C1, DISABLE);
  I2C_DeInit(I2C1);
  i2c.I2C_ClockSpeed = clock_hz;
  i2c.I2C_Mode = I2C_Mode_I2C;
  i2c.I2C_DutyCycle = I2C_DutyCycle_2;
  i2c.I2C_OwnAddress1 = 0;
  i2c.I2C_Ack = I2C_Ack_Enable;
  i2c.I2C_AcknowledgedAddress = I2C_AcknowledgedAddress_7bit;
  I2C_Init(I2C1, &i2c);
  I2C_Cmd(I2C1, ENABLE);
  I2C_AcknowledgeConfig(I2C1, ENABLE);
  I2C_NACKPositionConfig(I2C1, I2C_NACKPosition_Current);
  i2c_clock_hz = clock_hz;
  return BRIDGE_OK;
}

bridge_status_t Bridge_UART_Config(u32 baudrate, u8 data_bits, u8 parity,
                                   u8 stop_bits) {
  GPIO_InitTypeDef gpio = {0};
  USART_InitTypeDef uart = {0};
  if (baudrate < 1200UL || baudrate > 3000000UL || data_bits != 8U ||
      parity > 2U || (stop_bits != 1U && stop_bits != 2U))
    return BRIDGE_ERR_ARG;
  RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART3, ENABLE);
  RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB, ENABLE);
  gpio.GPIO_Pin = USB2P_UART_TX_PIN;
  gpio.GPIO_Mode = GPIO_Mode_AF_PP;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  GPIO_Init(USB2P_UART_PORT, &gpio);
  gpio.GPIO_Pin = USB2P_UART_RX_PIN;
  gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
  GPIO_Init(USB2P_UART_PORT, &gpio);
#if USB2P_UART_HAS_RTSCTS
  gpio.GPIO_Pin = USB2P_UART_RTS_PIN;
  gpio.GPIO_Mode = (uart_flow == BRIDGE_UART_FLOW_RTS ||
                    uart_flow == BRIDGE_UART_FLOW_RTSCTS)
                       ? GPIO_Mode_AF_PP
                       : GPIO_Mode_IN_FLOATING;
  GPIO_Init(USB2P_UART_RTS_PORT, &gpio);
  gpio.GPIO_Pin = USB2P_UART_CTS_PIN;
  gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
  GPIO_Init(USB2P_UART_CTS_PORT, &gpio);
#endif
  uart.USART_BaudRate = baudrate;
  /* With parity enabled, the parity bit occupies the MSB of the configured
   * word. A 9-bit word is therefore required for conventional 8E/8O. */
  uart.USART_WordLength =
      parity == 0U ? USART_WordLength_8b : USART_WordLength_9b;
  uart.USART_StopBits = stop_bits == 2U ? USART_StopBits_2 : USART_StopBits_1;
  uart.USART_Parity = parity == 1U
                          ? USART_Parity_Even
                          : (parity == 2U ? USART_Parity_Odd : USART_Parity_No);
  uart.USART_HardwareFlowControl =
      uart_flow == BRIDGE_UART_FLOW_RTS
          ? USART_HardwareFlowControl_RTS
          : (uart_flow == BRIDGE_UART_FLOW_CTS
                 ? USART_HardwareFlowControl_CTS
                 : (uart_flow == BRIDGE_UART_FLOW_RTSCTS
                        ? USART_HardwareFlowControl_RTS_CTS
                        : USART_HardwareFlowControl_None));
  uart.USART_Mode = USART_Mode_Tx | USART_Mode_Rx;
  USART_Cmd(USB2P_UART, DISABLE);
  USART_Init(USB2P_UART, &uart);
  USART_Cmd(USB2P_UART, ENABLE);
  uart_baudrate = baudrate;
  uart_data_bits = data_bits;
  uart_parity = parity;
  uart_stop_bits = stop_bits;
  return BRIDGE_OK;
}

bridge_status_t Bridge_UART_Mode(bridge_uart_mode_t mode) {
  USART_ClockInitTypeDef clock = {0};
  if (mode > BRIDGE_UART_ISO7816)
    return BRIDGE_ERR_ARG;
  USART_Cmd(USB2P_UART, DISABLE);
  USART_SmartCardCmd(USB2P_UART, DISABLE);
  rs485_de_write(0);
  if (mode != BRIDGE_UART_NORMAL)
    uart_flow = BRIDGE_UART_FLOW_NONE;
  if (Bridge_UART_Config(uart_baudrate, uart_data_bits, uart_parity,
                         uart_stop_bits) != BRIDGE_OK)
    return BRIDGE_ERR_ARG;
  USART_Cmd(USB2P_UART, DISABLE);
  if (mode == BRIDGE_UART_RS485) {
    uart_ck_gpio(1);
    rs485_de_write(0);
  } else if (mode == BRIDGE_UART_ISO7816) {
    uart_ck_af();
    clock.USART_Clock = USART_Clock_Enable;
    clock.USART_CPOL = USART_CPOL_Low;
    clock.USART_CPHA = USART_CPHA_1Edge;
    clock.USART_LastBit = USART_LastBit_Enable;
    USART_ClockInit(USB2P_UART, &clock);
    USART_SmartCardCmd(USB2P_UART, ENABLE);
  } else {
    uart_ck_gpio(0);
    clock.USART_Clock = USART_Clock_Disable;
    clock.USART_CPOL = USART_CPOL_Low;
    clock.USART_CPHA = USART_CPHA_1Edge;
    clock.USART_LastBit = USART_LastBit_Disable;
    USART_ClockInit(USB2P_UART, &clock);
  }
  USART_Cmd(USB2P_UART, ENABLE);
  uart_mode = mode;
  return BRIDGE_OK;
}

bridge_status_t Bridge_UART_Flow(bridge_uart_flow_t flow) {
  if (flow > BRIDGE_UART_FLOW_RTSCTS || uart_mode != BRIDGE_UART_NORMAL ||
      (flow != BRIDGE_UART_FLOW_NONE && !USB2P_UART_HAS_RTSCTS))
    return BRIDGE_ERR_UNSUPPORTED;
  uart_flow = flow;
  return Bridge_UART_Config(uart_baudrate, uart_data_bits, uart_parity,
                            uart_stop_bits);
}

bridge_status_t Bridge_RS485_Config(u8 automatic) {
  if (uart_mode != BRIDGE_UART_RS485 || automatic > 1U)
    return BRIDGE_ERR_UNSUPPORTED;
  rs485_automatic = automatic;
  if (automatic)
    rs485_de_write(0);
  return BRIDGE_OK;
}

bridge_status_t Bridge_UART_DE(u8 enabled) {
  if (uart_mode != BRIDGE_UART_RS485 || rs485_automatic || enabled > 1U)
    return BRIDGE_ERR_UNSUPPORTED;
  rs485_de_write(enabled);
  return BRIDGE_OK;
}

bridge_uart_mode_t Bridge_UART_GetMode(void) { return uart_mode; }
bridge_uart_flow_t Bridge_UART_GetFlow(void) { return uart_flow; }
u32 Bridge_UART_Baudrate(void) { return uart_baudrate; }
u8 Bridge_UART_DataBits(void) { return uart_data_bits; }
u8 Bridge_UART_Parity(void) { return uart_parity; }
u8 Bridge_UART_StopBits(void) { return uart_stop_bits; }
u8 Bridge_UART_DE_State(void) { return rs485_de; }
u8 Bridge_RS485_Automatic(void) { return rs485_automatic; }

bridge_status_t Bridge_UART_Write(const u8 *data, u8 len) {
  u8 i;
  u32 timeout;
  if (!data || !len)
    return BRIDGE_ERR_ARG;
  if (uart_mode == BRIDGE_UART_RS485 && rs485_automatic)
    rs485_de_write(1);
  for (i = 0; i < len; i++) {
    timeout = USB2P_IO_TIMEOUT;
    while (USART_GetFlagStatus(USB2P_UART, USART_FLAG_TXE) == RESET)
      if (--timeout == 0) {
        if (uart_mode == BRIDGE_UART_RS485 && rs485_automatic)
          rs485_de_write(0);
        return BRIDGE_ERR_TIMEOUT;
      }
    USART_SendData(USB2P_UART, data[i]);
  }
  timeout = USB2P_IO_TIMEOUT;
  while (USART_GetFlagStatus(USB2P_UART, USART_FLAG_TC) == RESET)
    if (--timeout == 0) {
      if (uart_mode == BRIDGE_UART_RS485 && rs485_automatic)
        rs485_de_write(0);
      return BRIDGE_ERR_TIMEOUT;
    }
  if (uart_mode == BRIDGE_UART_RS485 && rs485_automatic)
    rs485_de_write(0);
  return BRIDGE_OK;
}

bridge_status_t Bridge_ISO7816_Config(u32 baudrate, u8 inverse, u8 convention) {
  bridge_status_t status;
  if (inverse || convention != 0U)
    return BRIDGE_ERR_UNSUPPORTED;
  if (baudrate < 1200UL || baudrate > 3000000UL)
    return BRIDGE_ERR_ARG;
  /* This remains a direct-convention T=0 byte transport prototype. External
   * card power, reset, level shifting and ATR/procedure-byte handling are not
   * provided. */
  status = Bridge_UART_Config(baudrate, 8U, 1U, 2U);
  if (status != BRIDGE_OK)
    return status;
  return Bridge_UART_Mode(BRIDGE_UART_ISO7816);
}

bridge_status_t Bridge_ISO7816_APDU(const u8 *command, u8 command_len,
                                    u8 *response, u8 response_max,
                                    u8 *response_len) {
  u32 timeout;
  u8 count;
  if (!command || !command_len || !response || !response_max || !response_len ||
      command_len > USB2P_MAX_TRANSFER)
    return BRIDGE_ERR_ARG;
  if (uart_mode != BRIDGE_UART_ISO7816)
    return BRIDGE_ERR_UNSUPPORTED;
  if (Bridge_UART_Write(command, command_len) != BRIDGE_OK)
    return BRIDGE_ERR_TIMEOUT;
  Delay_Ms(2);
  timeout = USB2P_IO_TIMEOUT;
  count = 0;
  while (count < response_max) {
    if (USART_GetFlagStatus(USB2P_UART, USART_FLAG_RXNE) != RESET) {
      response[count++] = (u8)USART_ReceiveData(USB2P_UART);
      timeout = USB2P_IO_TIMEOUT;
    } else if (count && --timeout == 0) {
      break;
    } else if (!count && --timeout == 0) {
      return BRIDGE_ERR_TIMEOUT;
    }
  }
  *response_len = count;
  return count ? BRIDGE_OK : BRIDGE_ERR_TIMEOUT;
}

u8 Bridge_UART_Read(u8 *data, u8 max_len) {
  u8 count = 0;
  u16 status;
  if (!data || !max_len)
    return 0;
  while (count < max_len) {
    status = USB2P_UART->STATR;
    uart_errors |= (u8)(status & (USART_FLAG_PE | USART_FLAG_FE |
                                  USART_FLAG_NE | USART_FLAG_ORE));
    if (!(status & USART_FLAG_RXNE))
      break;
    data[count++] = (u8)USART_ReceiveData(USB2P_UART);
  }
  return count;
}

u8 Bridge_UART_Errors(u8 clear) {
  u16 status = USB2P_UART->STATR;
  uart_errors |= (u8)(status & (USART_FLAG_PE | USART_FLAG_FE | USART_FLAG_NE |
                                USART_FLAG_ORE));
  status = uart_errors;
  if (clear) {
    uart_errors = 0;
    if (USB2P_UART->STATR &
        (USART_FLAG_PE | USART_FLAG_FE | USART_FLAG_NE | USART_FLAG_ORE))
      (void)USART_ReceiveData(USB2P_UART);
  }
  return (u8)status;
}

bridge_status_t Bridge_PWM_Config(u8 channel, u32 frequency_hz,
                                  u16 duty_permille) {
  GPIO_InitTypeDef gpio = {0};
  TIM_TimeBaseInitTypeDef timer = {0};
  TIM_OCInitTypeDef output = {0};
  u32 prescaler, period, pulse;
  unsigned long long denominator;
  if (channel != 1U || frequency_hz < 1UL || frequency_hz > 1000000UL ||
      duty_permille > 1000U)
    return BRIDGE_ERR_ARG;
  denominator = (unsigned long long)frequency_hz * 65536ULL;
  prescaler =
      (u32)(((unsigned long long)USB2P_PWM_TIMER_HZ + denominator - 1ULL) /
            denominator);
  if (prescaler < 1UL)
    prescaler = 1UL;
  period = USB2P_PWM_TIMER_HZ / prescaler / frequency_hz;
  if (!period || period > 65536UL)
    return BRIDGE_ERR_ARG;
  period--;
  pulse = ((period + 1UL) * duty_permille) / 1000UL;
  RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
  RCC_APB1PeriphClockCmd(USB2P_PWM_TIMER_CLOCK, ENABLE);
  gpio.GPIO_Pin = USB2P_PWM_PIN;
  gpio.GPIO_Mode = GPIO_Mode_AF_PP;
  gpio.GPIO_Speed = GPIO_Speed_50MHz;
  GPIO_Init(USB2P_PWM_PORT, &gpio);
  timer.TIM_Period = (u16)period;
  timer.TIM_Prescaler = (u16)(prescaler - 1UL);
  timer.TIM_ClockDivision = TIM_CKD_DIV1;
  timer.TIM_CounterMode = TIM_CounterMode_Up;
  TIM_TimeBaseInit(USB2P_PWM_TIMER, &timer);
  output.TIM_OCMode = TIM_OCMode_PWM1;
  output.TIM_OutputState = TIM_OutputState_Enable;
  output.TIM_Pulse = (u16)pulse;
  output.TIM_OCPolarity = TIM_OCPolarity_High;
  TIM_OC1Init(USB2P_PWM_TIMER, &output);
  TIM_CtrlPWMOutputs(USB2P_PWM_TIMER, ENABLE);
  TIM_OC1PreloadConfig(USB2P_PWM_TIMER, TIM_OCPreload_Enable);
  TIM_ARRPreloadConfig(USB2P_PWM_TIMER, ENABLE);
  TIM_Cmd(USB2P_PWM_TIMER, ENABLE);
  pwm_active = 1;
  return BRIDGE_OK;
}

bridge_status_t Bridge_PWM_SetDuty(u8 channel, u16 duty_permille) {
  if (channel != 1U || !pwm_active || duty_permille > 1000U)
    return BRIDGE_ERR_ARG;
  TIM_SetCompare1(
      USB2P_PWM_TIMER,
      (u16)(((u32)(USB2P_PWM_TIMER->ATRLR + 1U) * duty_permille) / 1000UL));
  return BRIDGE_OK;
}

bridge_status_t Bridge_PWM_Stop(u8 channel) {
  if (channel != 1U || !pwm_active)
    return BRIDGE_ERR_ARG;
  TIM_Cmd(USB2P_PWM_TIMER, DISABLE);
  TIM_CtrlPWMOutputs(USB2P_PWM_TIMER, DISABLE);
  GPIO_ResetBits(USB2P_PWM_PORT, USB2P_PWM_PIN);
  pwm_active = 0;
  return BRIDGE_OK;
}

static u8 adc_sample_time(void) {
  switch (adc_sample_cycles) {
  case 4U:
    return ADC_SampleTime_4Cycles;
  case 5U:
    return ADC_SampleTime_5Cycles;
  case 6U:
    return ADC_SampleTime_6Cycles;
  case 7U:
    return ADC_SampleTime_7Cycles;
  case 8U:
    return ADC_SampleTime_8Cycles;
  case 9U:
    return ADC_SampleTime_9Cycles;
  case 10U:
    return ADC_SampleTime_10Cycles;
  default:
    return ADC_SampleTime_11Cycles;
  }
}

bridge_status_t Bridge_ADC_Config(u8 sample_cycles, u8 average, u16 vref_mv) {
  if (sample_cycles < 4U || sample_cycles > 11U || average == 0U ||
      average > 16U ||
      (average != 1U && average != 2U && average != 4U && average != 8U &&
       average != 16U) ||
      vref_mv < 1000U || vref_mv > 5000U)
    return BRIDGE_ERR_ARG;
  adc_sample_cycles = sample_cycles;
  adc_average = average;
  adc_vref_mv = vref_mv;
  return BRIDGE_OK;
}

u8 Bridge_ADC_SampleCycles(void) { return adc_sample_cycles; }
u8 Bridge_ADC_Average(void) { return adc_average; }
u16 Bridge_ADC_VrefMv(void) { return adc_vref_mv; }

bridge_status_t Bridge_ADC_Read(u8 channel, u16 *raw, u16 *millivolts) {
  GPIO_InitTypeDef gpio = {0};
  u32 timeout;
  u32 sum = 0;
  u8 sample;
  if (channel < USB2P_ADC_FIRST_CHANNEL || channel > USB2P_ADC_LAST_CHANNEL ||
      !raw || !millivolts)
    return BRIDGE_ERR_ARG;
  gpio.GPIO_Pin = gpio_pin(channel);
  gpio.GPIO_Mode = GPIO_Mode_AIN;
  GPIO_Init(GPIOA, &gpio);
  ADC_RegularChannelConfig(ADC1, channel, 1, adc_sample_time());
  for (sample = 0U; sample < adc_average; sample++) {
    timeout = USB2P_IO_TIMEOUT;
    ADC_ClearFlag(ADC1, ADC_FLAG_EOC);
    ADC_SoftwareStartConvCmd(ADC1, ENABLE);
    while (!ADC_GetFlagStatus(ADC1, ADC_FLAG_EOC))
      if (--timeout == 0U)
        return BRIDGE_ERR_TIMEOUT;
    sum += ADC_GetConversionValue(ADC1);
  }
  *raw = (u16)(sum / adc_average);
  *millivolts = (u16)(((u32)*raw * adc_vref_mv) / 4095U);
  return BRIDGE_OK;
}

bridge_status_t Bridge_I2C_Recover(void) {
  u8 i;
  I2C_Cmd(I2C1, DISABLE);
  i2c_gpio(USB2P_I2C_SCL_PIN, GPIO_Mode_IN_FLOATING);
  i2c_gpio(USB2P_I2C_SDA_PIN, GPIO_Mode_IN_FLOATING);
  Delay_Us(5);
  for (i = 0; i < 9U && GPIO_ReadInputDataBit(USB2P_I2C_PORT,
                                              USB2P_I2C_SDA_PIN) == Bit_RESET;
       i++) {
    i2c_gpio(USB2P_I2C_SCL_PIN, GPIO_Mode_Out_PP);
    Delay_Us(5);
    i2c_gpio(USB2P_I2C_SCL_PIN, GPIO_Mode_IN_FLOATING);
    Delay_Us(5);
    if (GPIO_ReadInputDataBit(USB2P_I2C_PORT, USB2P_I2C_SCL_PIN) == Bit_RESET)
      break;
  }
  i2c_gpio(USB2P_I2C_SDA_PIN, GPIO_Mode_Out_PP);
  Delay_Us(5);
  i2c_gpio(USB2P_I2C_SCL_PIN, GPIO_Mode_IN_FLOATING);
  Delay_Us(5);
  i2c_gpio(USB2P_I2C_SDA_PIN, GPIO_Mode_IN_FLOATING);
  Delay_Us(5);
  i2c_gpio(USB2P_I2C_SCL_PIN, GPIO_Mode_AF_PP);
  i2c_gpio(USB2P_I2C_SDA_PIN, GPIO_Mode_AF_PP);
  Bridge_I2C_Config(i2c_clock_hz);
  if (GPIO_ReadInputDataBit(USB2P_I2C_PORT, USB2P_I2C_SCL_PIN) == Bit_RESET ||
      GPIO_ReadInputDataBit(USB2P_I2C_PORT, USB2P_I2C_SDA_PIN) == Bit_RESET)
    return BRIDGE_ERR_TIMEOUT;
  return BRIDGE_OK;
}

bridge_status_t Bridge_I2C_Transfer(u8 address, const u8 *tx, u8 tx_len, u8 *rx,
                                    u8 rx_len) {
  bridge_status_t result;
  u8 i;
  if (address > 0x7FU || (!tx_len && !rx_len) || (tx_len && !tx) ||
      (rx_len && !rx))
    return BRIDGE_ERR_ARG;
  result = wait_i2c_idle();
  if (result) {
    i2c_abort();
    return result;
  }
  if (tx_len) {
    I2C_GenerateSTART(I2C1, ENABLE);
    if ((result = wait_i2c_event(I2C_EVENT_MASTER_MODE_SELECT)))
      goto fail;
    I2C_Send7bitAddress(I2C1, (u8)(address << 1), I2C_Direction_Transmitter);
    if ((result = wait_i2c_event(I2C_EVENT_MASTER_TRANSMITTER_MODE_SELECTED)))
      goto fail;
    for (i = 0; i < tx_len; i++) {
      I2C_SendData(I2C1, tx[i]);
      if ((result = wait_i2c_event(I2C_EVENT_MASTER_BYTE_TRANSMITTED)))
        goto fail;
    }
  }
  if (rx_len) {
    I2C_GenerateSTART(I2C1, ENABLE);
    if ((result = wait_i2c_event(I2C_EVENT_MASTER_MODE_SELECT)))
      goto fail;
    if (rx_len == 1U)
      I2C_AcknowledgeConfig(I2C1, DISABLE);
    else if (rx_len == 2U) {
      I2C_NACKPositionConfig(I2C1, I2C_NACKPosition_Next);
      I2C_AcknowledgeConfig(I2C1, DISABLE);
    }
    I2C_Send7bitAddress(I2C1, (u8)(address << 1), I2C_Direction_Receiver);
    if ((result = wait_i2c_event(I2C_EVENT_MASTER_RECEIVER_MODE_SELECTED)))
      goto fail;
    if (rx_len == 1U) {
      I2C_GenerateSTOP(I2C1, ENABLE);
      if ((result = wait_i2c_flag(I2C_FLAG_RXNE)))
        goto fail;
      rx[0] = I2C_ReceiveData(I2C1);
    } else if (rx_len == 2U) {
      if ((result = wait_i2c_flag(I2C_FLAG_BTF)))
        goto fail;
      I2C_GenerateSTOP(I2C1, ENABLE);
      rx[0] = I2C_ReceiveData(I2C1);
      rx[1] = I2C_ReceiveData(I2C1);
    } else {
      for (i = 0; i < (u8)(rx_len - 3U); i++) {
        if ((result = wait_i2c_flag(I2C_FLAG_RXNE)))
          goto fail;
        rx[i] = I2C_ReceiveData(I2C1);
      }
      if ((result = wait_i2c_flag(I2C_FLAG_BTF)))
        goto fail;
      I2C_AcknowledgeConfig(I2C1, DISABLE);
      rx[i++] = I2C_ReceiveData(I2C1);
      I2C_GenerateSTOP(I2C1, ENABLE);
      rx[i++] = I2C_ReceiveData(I2C1);
      if ((result = wait_i2c_flag(I2C_FLAG_RXNE)))
        goto fail;
      rx[i] = I2C_ReceiveData(I2C1);
    }
  } else {
    I2C_GenerateSTOP(I2C1, ENABLE);
  }
  I2C_AcknowledgeConfig(I2C1, ENABLE);
  I2C_NACKPositionConfig(I2C1, I2C_NACKPosition_Current);
  return BRIDGE_OK;
fail:
  i2c_abort();
  return result;
}

bridge_status_t Bridge_EEPROM_Read(u8 address, u16 memory, u8 address_width,
                                   u8 *data, u8 len) {
  u8 prefix[2];
  if ((address_width != 1U && address_width != 2U) ||
      (address_width == 1U && memory > 0xFFU))
    return BRIDGE_ERR_ARG;
  prefix[0] = (address_width == 2U) ? (u8)(memory >> 8) : (u8)memory;
  prefix[1] = (u8)memory;
  return Bridge_I2C_Transfer(address, prefix, address_width, data, len);
}

static bridge_status_t eeprom_wait_ready(u8 address) {
  u16 elapsed;
  bridge_status_t status;
  for (elapsed = 0; elapsed < eeprom_timeout_ms; elapsed++) {
    status = wait_i2c_idle();
    if (status != BRIDGE_OK) {
      i2c_abort();
      return status;
    }
    I2C_GenerateSTART(I2C1, ENABLE);
    status = wait_i2c_event(I2C_EVENT_MASTER_MODE_SELECT);
    if (status == BRIDGE_OK) {
      I2C_Send7bitAddress(I2C1, (u8)(address << 1), I2C_Direction_Transmitter);
      status = wait_i2c_event(I2C_EVENT_MASTER_TRANSMITTER_MODE_SELECTED);
    }
    I2C_GenerateSTOP(I2C1, ENABLE);
    if (status == BRIDGE_OK)
      return BRIDGE_OK;
    i2c_abort();
    if (status != BRIDGE_ERR_NACK)
      return status;
    Delay_Ms(1);
  }
  return BRIDGE_ERR_TIMEOUT;
}

bridge_status_t Bridge_EEPROM_Config(u8 page_size, u16 timeout_ms) {
  if (!page_size || page_size > USB2P_MAX_TRANSFER || !timeout_ms ||
      timeout_ms > 1000U)
    return BRIDGE_ERR_ARG;
  eeprom_page_size = page_size;
  eeprom_timeout_ms = timeout_ms;
  return BRIDGE_OK;
}

bridge_status_t Bridge_EEPROM_Write(u8 address, u16 memory, u8 address_width,
                                    const u8 *data, u8 len) {
  u8 buffer[USB2P_MAX_TRANSFER + 2U];
  u8 i, chunk, remaining = len;
  bridge_status_t status;
  if ((address_width != 1U && address_width != 2U) || !data || !len ||
      len > USB2P_MAX_TRANSFER || (address_width == 1U && memory > 0xFFU) ||
      (address_width == 1U && (u16)(memory + len) > 0x100U) ||
      (address_width == 2U && (u32)memory + len > 0x10000UL))
    return BRIDGE_ERR_ARG;
  while (remaining) {
    chunk = (u8)(eeprom_page_size - (memory % eeprom_page_size));
    if (chunk > remaining)
      chunk = remaining;
    buffer[0] = (address_width == 2U) ? (u8)(memory >> 8) : (u8)memory;
    buffer[address_width - 1U] = (u8)memory;
    for (i = 0; i < chunk; i++)
      buffer[address_width + i] = data[i];
    status =
        Bridge_I2C_Transfer(address, buffer, (u8)(address_width + chunk), 0, 0);
    if (status != BRIDGE_OK)
      return status;
    status = eeprom_wait_ready(address);
    if (status != BRIDGE_OK)
      return status;
    data += chunk;
    memory = (u16)(memory + chunk);
    remaining = (u8)(remaining - chunk);
  }
  return BRIDGE_OK;
}

bridge_status_t Bridge_SPI_Config(u8 mode, u32 clock_hz, u8 lsb_first) {
  SPI_InitTypeDef spi = {0};
  u32 actual_hz;
  if (mode > 3U || clock_hz < USB2P_SPI_CLOCK_HZ / 256U ||
      clock_hz > USB2P_SPI_CLOCK_HZ / 2U || lsb_first > 1U)
    return BRIDGE_ERR_ARG;
  SPI_Cmd(SPI1, DISABLE);
  spi.SPI_Direction = SPI_Direction_2Lines_FullDuplex;
  spi.SPI_Mode = SPI_Mode_Master;
  spi.SPI_DataSize = SPI_DataSize_8b;
  spi.SPI_CPOL = (mode & 2U) ? SPI_CPOL_High : SPI_CPOL_Low;
  spi.SPI_CPHA = (mode & 1U) ? SPI_CPHA_2Edge : SPI_CPHA_1Edge;
  spi.SPI_NSS = SPI_NSS_Soft;
  spi.SPI_BaudRatePrescaler = spi_prescaler(clock_hz, &actual_hz);
  spi.SPI_FirstBit = lsb_first ? SPI_FirstBit_LSB : SPI_FirstBit_MSB;
  spi.SPI_CRCPolynomial = 7;
  SPI_Init(SPI1, &spi);
  SPI_Cmd(SPI1, ENABLE);
  spi_mode = mode;
  spi_lsb_first = lsb_first;
  spi_clock_hz = actual_hz;
  return BRIDGE_OK;
}

u8 Bridge_SPI_Mode(void) { return spi_mode; }
u32 Bridge_SPI_Clock(void) { return spi_clock_hz; }
u8 Bridge_SPI_LSBFirst(void) { return spi_lsb_first; }

bridge_status_t Bridge_SPI_Transfer(const u8 *tx, u8 *rx, u8 len) {
  u8 i, dummy;
  bridge_status_t status;
  if (!len || !tx || !rx)
    return BRIDGE_ERR_ARG;
  flash_select(1);
  for (i = 0; i < len; i++) {
    status = spi_byte(tx[i], &dummy);
    if (status != BRIDGE_OK) {
      flash_select(0);
      return status;
    }
    rx[i] = dummy;
  }
  flash_select(0);
  return BRIDGE_OK;
}

bridge_status_t Bridge_SPI_Flash_ID(u8 id[3]) {
  u8 dummy, i;
  if (!id)
    return BRIDGE_ERR_ARG;
  flash_select(1);
  if (spi_byte(0x9F, &dummy) != BRIDGE_OK) {
    flash_select(0);
    return BRIDGE_ERR_TIMEOUT;
  }
  for (i = 0; i < 3; i++)
    if (spi_byte(0xFF, &id[i]) != BRIDGE_OK) {
      flash_select(0);
      return BRIDGE_ERR_TIMEOUT;
    }
  flash_select(0);
  return BRIDGE_OK;
}

bridge_status_t Bridge_SPI_Flash_Read(u32 address, u8 *data, u8 len) {
  u8 dummy, i;
  if (!data || !len || address > 0xFFFFFFUL)
    return BRIDGE_ERR_ARG;
  flash_select(1);
  if (spi_byte(0x03, &dummy) || spi_byte((u8)(address >> 16), &dummy) ||
      spi_byte((u8)(address >> 8), &dummy) || spi_byte((u8)address, &dummy)) {
    flash_select(0);
    return BRIDGE_ERR_TIMEOUT;
  }
  for (i = 0; i < len; i++)
    if (spi_byte(0xFF, &data[i])) {
      flash_select(0);
      return BRIDGE_ERR_TIMEOUT;
    }
  flash_select(0);
  return BRIDGE_OK;
}

bridge_status_t Bridge_SPI_Flash_Program(u32 address, const u8 *data, u8 len) {
  u8 dummy, i;
  bridge_status_t status;
  if (!data || !len || address > 0xFFFFFFUL || ((address & 0xFFU) + len > 256U))
    return BRIDGE_ERR_ARG;
  if ((status = flash_write_enable()) != BRIDGE_OK)
    return status;
  flash_select(1);
  if (spi_byte(0x02, &dummy) || spi_byte((u8)(address >> 16), &dummy) ||
      spi_byte((u8)(address >> 8), &dummy) || spi_byte((u8)address, &dummy)) {
    flash_select(0);
    return BRIDGE_ERR_TIMEOUT;
  }
  for (i = 0; i < len; i++)
    if (spi_byte(data[i], &dummy)) {
      flash_select(0);
      return BRIDGE_ERR_TIMEOUT;
    }
  flash_select(0);
  return flash_wait_ready();
}

bridge_status_t Bridge_SPI_Flash_Erase4K(u32 address) {
  u8 dummy;
  bridge_status_t status;
  if (address > 0xFFFFFFUL)
    return BRIDGE_ERR_ARG;
  if ((status = flash_write_enable()) != BRIDGE_OK)
    return status;
  flash_select(1);
  if (spi_byte(0x20, &dummy) || spi_byte((u8)(address >> 16), &dummy) ||
      spi_byte((u8)(address >> 8), &dummy) || spi_byte((u8)address, &dummy)) {
    flash_select(0);
    return BRIDGE_ERR_TIMEOUT;
  }
  flash_select(0);
  return flash_wait_ready();
}

const char *Bridge_Status_String(bridge_status_t status) {
  switch (status) {
  case BRIDGE_OK:
    return "OK";
  case BRIDGE_ERR_ARG:
    return "ARG";
  case BRIDGE_ERR_TIMEOUT:
    return "TIMEOUT";
  case BRIDGE_ERR_NACK:
    return "NACK";
  case BRIDGE_ERR_VERIFY:
    return "VERIFY";
  case BRIDGE_ERR_UNSUPPORTED:
    return "UNSUPPORTED";
  default:
    return "OVERFLOW";
  }
}
