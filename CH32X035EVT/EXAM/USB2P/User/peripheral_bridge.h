#ifndef USB2P_PERIPHERAL_BRIDGE_H
#define USB2P_PERIPHERAL_BRIDGE_H

#include "board_config.h"

typedef enum {
  BRIDGE_OK = 0,
  BRIDGE_ERR_ARG,
  BRIDGE_ERR_TIMEOUT,
  BRIDGE_ERR_NACK,
  BRIDGE_ERR_VERIFY,
  BRIDGE_ERR_UNSUPPORTED,
  BRIDGE_ERR_OVERFLOW
} bridge_status_t;

void Bridge_Init(void);
bridge_status_t Bridge_GPIO_Config(char port, u8 pin, u8 output, u8 pull);
bridge_status_t Bridge_GPIO_Write(char port, u8 pin, u8 value);
bridge_status_t Bridge_GPIO_Read(char port, u8 pin, u8 *value);
bridge_status_t Bridge_PWM_Config(u8 channel, u32 frequency_hz,
                                  u16 duty_permille);
bridge_status_t Bridge_PWM_SetDuty(u8 channel, u16 duty_permille);
bridge_status_t Bridge_PWM_Stop(u8 channel);
bridge_status_t Bridge_ADC_Config(u8 sample_cycles, u8 average, u16 vref_mv);
bridge_status_t Bridge_ADC_Read(u8 channel, u16 *raw, u16 *millivolts);
u8 Bridge_ADC_SampleCycles(void);
u8 Bridge_ADC_Average(void);
u16 Bridge_ADC_VrefMv(void);
bridge_status_t Bridge_I2C_Config(u32 clock_hz);
bridge_status_t Bridge_I2C_Recover(void);
typedef enum {
  BRIDGE_UART_NORMAL = 0,
  BRIDGE_UART_RS485,
  BRIDGE_UART_ISO7816
} bridge_uart_mode_t;

typedef enum {
  BRIDGE_UART_FLOW_NONE = 0,
  BRIDGE_UART_FLOW_RTS,
  BRIDGE_UART_FLOW_CTS,
  BRIDGE_UART_FLOW_RTSCTS
} bridge_uart_flow_t;

bridge_status_t Bridge_UART_Mode(bridge_uart_mode_t mode);
bridge_status_t Bridge_UART_Flow(bridge_uart_flow_t flow);
bridge_status_t Bridge_UART_DE(u8 enabled);
bridge_status_t Bridge_RS485_Config(u8 automatic);
bridge_status_t Bridge_UART_Config(u32 baudrate, u8 data_bits, u8 parity,
                                   u8 stop_bits);
bridge_uart_mode_t Bridge_UART_GetMode(void);
bridge_uart_flow_t Bridge_UART_GetFlow(void);
u32 Bridge_UART_Baudrate(void);
u8 Bridge_UART_DataBits(void);
u8 Bridge_UART_Parity(void);
u8 Bridge_UART_StopBits(void);
u8 Bridge_UART_DE_State(void);
u8 Bridge_RS485_Automatic(void);
bridge_status_t Bridge_UART_Write(const u8 *data, u8 len);
bridge_status_t Bridge_ISO7816_Config(u32 baudrate, u8 inverse, u8 convention);
bridge_status_t Bridge_ISO7816_APDU(const u8 *command, u8 command_len,
                                    u8 *response, u8 response_max,
                                    u8 *response_len);
u8 Bridge_UART_Read(u8 *data, u8 max_len);
u8 Bridge_UART_Errors(u8 clear);
bridge_status_t Bridge_I2C_Transfer(u8 address, const u8 *tx, u8 tx_len, u8 *rx,
                                    u8 rx_len);
bridge_status_t Bridge_EEPROM_Read(u8 address, u16 memory, u8 address_width,
                                   u8 *data, u8 len);
bridge_status_t Bridge_EEPROM_Write(u8 address, u16 memory, u8 address_width,
                                    const u8 *data, u8 len);
bridge_status_t Bridge_EEPROM_Config(u8 page_size, u16 timeout_ms);
bridge_status_t Bridge_SPI_Config(u8 mode, u32 clock_hz, u8 lsb_first);
u8 Bridge_SPI_Mode(void);
u32 Bridge_SPI_Clock(void);
u8 Bridge_SPI_LSBFirst(void);
bridge_status_t Bridge_SPI_Transfer(const u8 *tx, u8 *rx, u8 len);
bridge_status_t Bridge_SPI_Flash_ID(u8 id[3]);
bridge_status_t Bridge_SPI_Flash_Read(u32 address, u8 *data, u8 len);
bridge_status_t Bridge_SPI_Flash_Program(u32 address, const u8 *data, u8 len);
bridge_status_t Bridge_SPI_Flash_Erase4K(u32 address);
const char *Bridge_Status_String(bridge_status_t status);

#endif
