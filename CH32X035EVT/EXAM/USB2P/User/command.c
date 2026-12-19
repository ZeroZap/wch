#include "PD_Process.h"
#include "ch32x035_usbfs_device.h"
#include "command.h"
#include "debug.h"
#include "peripheral_bridge.h"
#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LINE_SIZE 192U
#define RESPONSE_SIZE 1024U
#define TOKEN_MAX 72U
#define COMMAND_QUEUE_DEPTH 8U

static char line[LINE_SIZE];
static char command_queue[COMMAND_QUEUE_DEPTH][LINE_SIZE];
static u16 line_length;
static u8 queue_head, queue_tail, queue_count, queue_overflow, line_overflow;
static char response[RESPONSE_SIZE];
static u16 response_length, response_offset;

static void respond(const char *format, ...) {
  va_list args;
  int length;
  va_start(args, format);
  length = vsnprintf(response, sizeof(response), format, args);
  va_end(args);
  if (length < 0)
    length = 0;
  response_length =
      (u16)((length >= (int)sizeof(response)) ? sizeof(response) - 1U : length);
  response_offset = 0;
}

static u8 parse_u32(const char *text, u32 maximum, u32 *value) {
  char *end;
  unsigned long parsed;
  if (!text || !*text)
    return 0;
  parsed = strtoul(text, &end, 0);
  if (*end || parsed > maximum)
    return 0;
  *value = (u32)parsed;
  return 1;
}

static int hex_value(char c) {
  if (c >= '0' && c <= '9')
    return c - '0';
  c = (char)toupper((unsigned char)c);
  if (c >= 'A' && c <= 'F')
    return c - 'A' + 10;
  return -1;
}

static u8 parse_hex(const char *text, u8 *data, u8 maximum, u8 *length) {
  u8 count = 0;
  int high = -1, value;
  while (*text) {
    if (*text == ':' || *text == '-' || *text == ',') {
      text++;
      continue;
    }
    value = hex_value(*text++);
    if (value < 0)
      return 0;
    if (high < 0)
      high = value;
    else {
      if (count >= maximum)
        return 0;
      data[count++] = (u8)((high << 4) | value);
      high = -1;
    }
  }
  if (high >= 0)
    return 0;
  *length = count;
  return count ? 1U : 0U;
}

static void append_hex(char *out, u16 out_size, const u8 *data, u8 len) {
  static const char hex[] = "0123456789ABCDEF";
  u16 used = (u16)strlen(out);
  u8 i;
  for (i = 0; i < len && used + 2U < out_size; i++) {
    out[used++] = hex[data[i] >> 4];
    out[used++] = hex[data[i] & 15U];
  }
  out[used] = 0;
}

static void result(bridge_status_t status) {
  if (status == BRIDGE_OK)
    respond("OK\r\n");
  else
    respond("ERR %s\r\n", Bridge_Status_String(status));
}

static int split(char *text, char *argv[], int maximum) {
  int argc = 0;
  while (*text && argc < maximum) {
    while (isspace((unsigned char)*text))
      text++;
    if (!*text)
      break;
    argv[argc++] = text;
    while (*text && !isspace((unsigned char)*text))
      text++;
    if (*text)
      *text++ = 0;
  }
  return argc;
}

static void command_help(void) {
  respond("OK COMMANDS\r\n"
          "INFO | GPIO CAPS | GPIO CFG <P> <N> IN|OUT [NONE|UP|DOWN]\r\n"
          "GPIO READ <P> <N> | GPIO WRITE <P> <N> <0|1>\r\n"
          "ADC CAPS | ADC CFG <SAMPLE_CYCLES> <AVERAGE> <VREF_MV> | ADC READ "
          "<CH> | ADC SCAN <START> <COUNT>\r\n"
          "PWM CFG <CH> <HZ> <DUTY_PERMILLE> | PWM DUTY <CH> <DUTY_PERMILLE> | "
          "PWM STOP <CH>\r\n"
          "UART MODE <NORMAL|RS485> | UART FLOW <NONE|RTS|CTS|RTSCTS>\r\n"
          "UART RS485 <AUTO|MANUAL> | UART DE <0|1> | UART STATUS\r\n"
          "UART CFG <BAUD> [8] [N|E|O] [1|2]\r\n"
          "UART WRITE <HEX> | UART READ <LEN> | UART ERRORS [CLEAR]\r\n"
          "ISO CFG <BAUD> [DIRECT|INVERSE] | ISO APDU <HEX>\r\n"
          "I2C CFG <HZ> | I2C RECOVER | I2C XFER <ADDR7> <TXHEX|-> <RXLEN>\r\n"
          "EEPROM READ <ADDR7> <MEM> <AW:1|2> <LEN>\r\n"
          "EEPROM CFG <PAGE_SIZE> <TIMEOUT_MS> | EEPROM WRITE <ADDR7> <MEM> "
          "<AW> <HEX>\r\n"
          "SPI CFG <MODE> <HZ> <MSB|LSB> | SPI XFER <HEX> | FLASH ID | FLASH "
          "READ <ADDR> <LEN>\r\n"
          "FLASH WRITE <ADDR> <HEX> | FLASH ERASE4K <ADDR> CONFIRM\r\n"
          "PD STATUS | PD PDO\r\n"
          "OK END\r\n");
}

static void execute(char *text) {
  char *a[8];
  int n = split(text, a, 8);
  u32 x, y, z, w;
  u8 tx[TOKEN_MAX], rx[TOKEN_MAX], tx_len = 0, i, value;
  u16 raw, mv, current, voltage;
  bridge_status_t status;

  if (!n)
    return;
  if (!strcmp(a[0], "HELP")) {
    command_help();
    return;
  }
  if (!strcmp(a[0], "INFO")) {
    respond("OK USB2P %s CDC ACM MAX=%u CHIP=0x%08lX\r\n", USB2P_TARGET_MCU,
            USB2P_MAX_TRANSFER, (unsigned long)DBGMCU_GetCHIPID());
    return;
  }

  if (!strcmp(a[0], "GPIO")) {
    if (n == 2 && !strcmp(a[1], "CAPS")) {
      respond("OK PORTS=%s AVAILABLE=%s RESERVED=%s\r\n", USB2P_GPIO_PORTS,
              USB2P_GPIO_AVAILABLE, USB2P_GPIO_RESERVED);
      return;
    }
    if (n == 4 && !strcmp(a[1], "READ") && parse_u32(a[3], 23, &x)) {
      status = Bridge_GPIO_Read((char)toupper((unsigned char)a[2][0]), (u8)x,
                                &value);
      if (status)
        result(status);
      else
        respond("OK %u\r\n", value);
      return;
    }
    if (n == 5 && !strcmp(a[1], "WRITE") && parse_u32(a[3], 23, &x) &&
        parse_u32(a[4], 1, &y)) {
      result(Bridge_GPIO_Write((char)toupper((unsigned char)a[2][0]), (u8)x,
                               (u8)y));
      return;
    }
    if ((n == 5 || n == 6) && !strcmp(a[1], "CFG") && parse_u32(a[3], 23, &x)) {
      u8 output = !strcmp(a[4], "OUT");
      u8 pull = (n == 6 && !strcmp(a[5], "UP"))
                    ? 1U
                    : ((n == 6 && !strcmp(a[5], "DOWN")) ? 2U : 0U);
      if (!output && strcmp(a[4], "IN")) {
        respond("ERR ARG\r\n");
        return;
      }
      result(Bridge_GPIO_Config((char)toupper((unsigned char)a[2][0]), (u8)x,
                                output, pull));
      return;
    }
  } else if (!strcmp(a[0], "PWM")) {
    if (n == 5 && !strcmp(a[1], "CFG") && parse_u32(a[2], 4, &x) &&
        parse_u32(a[3], 1000000UL, &y) && parse_u32(a[4], 1000, &z)) {
      result(Bridge_PWM_Config((u8)x, y, (u16)z));
      return;
    }
    if (n == 4 && !strcmp(a[1], "DUTY") && parse_u32(a[2], 4, &x) &&
        parse_u32(a[3], 1000, &y)) {
      result(Bridge_PWM_SetDuty((u8)x, (u16)y));
      return;
    }
    if (n == 3 && !strcmp(a[1], "STOP") && parse_u32(a[2], 4, &x)) {
      result(Bridge_PWM_Stop((u8)x));
      return;
    }
  } else if (!strcmp(a[0], "UART")) {
    if (n == 3 && !strcmp(a[1], "MODE")) {
      u8 mode;
      if (!strcmp(a[2], "NORMAL"))
        mode = BRIDGE_UART_NORMAL;
      else if (!strcmp(a[2], "RS485"))
        mode = BRIDGE_UART_RS485;
      else {
        respond("ERR ARG\r\n");
        return;
      }
      result(Bridge_UART_Mode((bridge_uart_mode_t)mode));
      return;
    }
    if (n == 3 && !strcmp(a[1], "FLOW")) {
      bridge_uart_flow_t flow;
      if (!strcmp(a[2], "NONE"))
        flow = BRIDGE_UART_FLOW_NONE;
      else if (!strcmp(a[2], "RTS"))
        flow = BRIDGE_UART_FLOW_RTS;
      else if (!strcmp(a[2], "CTS"))
        flow = BRIDGE_UART_FLOW_CTS;
      else if (!strcmp(a[2], "RTSCTS"))
        flow = BRIDGE_UART_FLOW_RTSCTS;
      else {
        respond("ERR ARG\r\n");
        return;
      }
      result(Bridge_UART_Flow(flow));
      return;
    }
    if (n == 3 && !strcmp(a[1], "RS485") &&
        (!strcmp(a[2], "AUTO") || !strcmp(a[2], "MANUAL"))) {
      result(Bridge_RS485_Config(!strcmp(a[2], "AUTO")));
      return;
    }
    if (n == 3 && !strcmp(a[1], "DE") && parse_u32(a[2], 1, &x)) {
      result(Bridge_UART_DE((u8)x));
      return;
    }
    if ((n == 2 || n == 3) && !strcmp(a[1], "ERRORS")) {
      u8 clear = n == 3 && !strcmp(a[2], "CLEAR");
      if (n == 3 && !clear) {
        respond("ERR ARG\r\n");
        return;
      }
      {
        u8 errors = Bridge_UART_Errors(clear);
        respond("OK PE=%u FE=%u NE=%u ORE=%u\r\n",
                (errors & USART_FLAG_PE) ? 1U : 0U,
                (errors & USART_FLAG_FE) ? 1U : 0U,
                (errors & USART_FLAG_NE) ? 1U : 0U,
                (errors & USART_FLAG_ORE) ? 1U : 0U);
      }
      return;
    }
    if (n == 2 && !strcmp(a[1], "STATUS")) {
      const char *mode =
          Bridge_UART_GetMode() == BRIDGE_UART_RS485
              ? "RS485"
              : (Bridge_UART_GetMode() == BRIDGE_UART_ISO7816 ? "ISO7816"
                                                              : "NORMAL");
      const char *flow =
          Bridge_UART_GetFlow() == BRIDGE_UART_FLOW_RTS
              ? "RTS"
              : (Bridge_UART_GetFlow() == BRIDGE_UART_FLOW_CTS
                     ? "CTS"
                     : (Bridge_UART_GetFlow() == BRIDGE_UART_FLOW_RTSCTS
                            ? "RTSCTS"
                            : "NONE"));
      respond("OK MODE=%s BAUD=%lu DATA=%u PARITY=%u STOP=%u FLOW=%s DE=%u "
              "RS485=%s CK=%s\r\n",
              mode, (unsigned long)Bridge_UART_Baudrate(),
              Bridge_UART_DataBits(), Bridge_UART_Parity(),
              Bridge_UART_StopBits(), flow, Bridge_UART_DE_State(),
              Bridge_RS485_Automatic() ? "AUTO" : "MANUAL",
              Bridge_UART_GetMode() == BRIDGE_UART_RS485
                  ? "DE"
                  : (Bridge_UART_GetMode() == BRIDGE_UART_ISO7816 ? "7816"
                                                                  : "OFF"));
      return;
    }
    if ((n == 3 || n == 6) && !strcmp(a[1], "CFG") &&
        parse_u32(a[2], 3000000UL, &x)) {
      u32 bits = 8U, parity = 0U, stops = 1U;
      if (n == 6) {
        if (!parse_u32(a[3], 9, &bits) ||
            (strcmp(a[4], "N") && strcmp(a[4], "E") && strcmp(a[4], "O")) ||
            !parse_u32(a[5], 2, &stops)) {
          respond("ERR ARG\r\n");
          return;
        }
        parity = !strcmp(a[4], "E") ? 1U : (!strcmp(a[4], "O") ? 2U : 0U);
      }
      result(Bridge_UART_Config(x, (u8)bits, (u8)parity, (u8)stops));
      return;
    }
    if (n == 3 && !strcmp(a[1], "WRITE") &&
        parse_hex(a[2], tx, USB2P_MAX_TRANSFER, &tx_len)) {
      result(Bridge_UART_Write(tx, tx_len));
      return;
    }
    if (n == 3 && !strcmp(a[1], "READ") &&
        parse_u32(a[2], USB2P_MAX_TRANSFER, &x)) {
      tx_len = Bridge_UART_Read(rx, (u8)x);
      strcpy(response, "OK ");
      append_hex(response, sizeof(response), rx, tx_len);
      strcat(response, "\r\n");
      response_length = (u16)strlen(response);
      response_offset = 0;
      return;
    }
  } else if (!strcmp(a[0], "ISO")) {
    if (n == 4 && !strcmp(a[1], "CFG") && parse_u32(a[2], 5000000UL, &x)) {
      u8 inverse = !strcmp(a[3], "INVERSE");
      if (strcmp(a[3], "DIRECT") && strcmp(a[3], "INVERSE")) {
        respond("ERR ARG\r\n");
        return;
      }
      result(Bridge_ISO7816_Config(x, inverse, 0U));
      return;
    }
    if (n == 3 && !strcmp(a[1], "APDU") &&
        parse_hex(a[2], tx, USB2P_MAX_TRANSFER, &tx_len)) {
      u8 response_len = 0;
      status = Bridge_ISO7816_APDU(tx, tx_len, rx, USB2P_MAX_TRANSFER,
                                   &response_len);
      if (status)
        result(status);
      else {
        strcpy(response, "OK ");
        append_hex(response, sizeof(response), rx, response_len);
        strcat(response, "\r\n");
        response_length = (u16)strlen(response);
        response_offset = 0;
      }
      return;
    }
  } else if (!strcmp(a[0], "ADC")) {
    if (n == 2 && !strcmp(a[1], "CAPS")) {
      respond("OK CHANNELS=%u-%u RESERVED=NONE VREF=%umV SAMPLE=%u "
              "AVG=%u\r\n",
              USB2P_ADC_FIRST_CHANNEL, USB2P_ADC_LAST_CHANNEL,
              Bridge_ADC_VrefMv(), Bridge_ADC_SampleCycles(),
              Bridge_ADC_Average());
      return;
    }
    if (n == 5 && !strcmp(a[1], "CFG") && parse_u32(a[2], 11U, &x) &&
        parse_u32(a[3], 16U, &y) && parse_u32(a[4], 5000U, &z)) {
      result(Bridge_ADC_Config((u8)x, (u8)y, (u16)z));
      return;
    }
    if (n == 3 && !strcmp(a[1], "READ") &&
        parse_u32(a[2], USB2P_ADC_LAST_CHANNEL, &x)) {
      status = Bridge_ADC_Read((u8)x, &raw, &mv);
      if (status)
        result(status);
      else
        respond("OK RAW=%u MV=%u\r\n", raw, mv);
      return;
    }
    if (n == 4 && !strcmp(a[1], "SCAN") &&
        parse_u32(a[2], USB2P_ADC_LAST_CHANNEL, &x) &&
        parse_u32(a[3], USB2P_ADC_LAST_CHANNEL + 1U - x, &y)) {
      u32 channel;
      response[0] = 0;
      strcpy(response, "OK");
      for (channel = x; channel < x + y; channel++) {
        status = Bridge_ADC_Read((u8)channel, &raw, &mv);
        if (status) {
          result(status);
          return;
        }
        snprintf(response + strlen(response),
                 sizeof(response) - strlen(response), " %lu:%u/%u",
                 (unsigned long)channel, raw, mv);
      }
      strcat(response, "\r\n");
      response_length = (u16)strlen(response);
      response_offset = 0;
      return;
    }
  } else if (!strcmp(a[0], "I2C")) {
    if (n == 2 && !strcmp(a[1], "RECOVER")) {
      result(Bridge_I2C_Recover());
      return;
    }
    if (n == 3 && !strcmp(a[1], "CFG") && parse_u32(a[2], 400000UL, &x)) {
      result(Bridge_I2C_Config(x));
      return;
    }
    if (n == 5 && !strcmp(a[1], "XFER") && parse_u32(a[2], 0x7F, &x) &&
        parse_u32(a[4], USB2P_MAX_TRANSFER, &y)) {
      if (strcmp(a[3], "-") &&
          !parse_hex(a[3], tx, USB2P_MAX_TRANSFER, &tx_len)) {
        respond("ERR HEX\r\n");
        return;
      }
      status = Bridge_I2C_Transfer((u8)x, tx, tx_len, rx, (u8)y);
      if (status)
        result(status);
      else {
        strcpy(response, "OK ");
        append_hex(response, sizeof(response), rx, (u8)y);
        strcat(response, "\r\n");
        response_length = (u16)strlen(response);
        response_offset = 0;
      }
      return;
    }
  } else if (!strcmp(a[0], "EEPROM")) {
    if (n == 4 && !strcmp(a[1], "CFG") &&
        parse_u32(a[2], USB2P_MAX_TRANSFER, &x) && parse_u32(a[3], 1000U, &y)) {
      result(Bridge_EEPROM_Config((u8)x, (u16)y));
      return;
    }
    if (n == 6 && !strcmp(a[1], "READ") && parse_u32(a[2], 0x7F, &x) &&
        parse_u32(a[3], 0xFFFF, &y) && parse_u32(a[4], 2, &z) &&
        parse_u32(a[5], USB2P_MAX_TRANSFER, &w)) {
      status = Bridge_EEPROM_Read((u8)x, (u16)y, (u8)z, rx, (u8)w);
      if (status)
        result(status);
      else {
        strcpy(response, "OK ");
        append_hex(response, sizeof(response), rx, (u8)w);
        strcat(response, "\r\n");
        response_length = (u16)strlen(response);
        response_offset = 0;
      }
      return;
    }
    if (n == 6 && !strcmp(a[1], "WRITE") && parse_u32(a[2], 0x7F, &x) &&
        parse_u32(a[3], 0xFFFF, &y) && parse_u32(a[4], 2, &z) &&
        parse_hex(a[5], tx, USB2P_MAX_TRANSFER, &tx_len)) {
      result(Bridge_EEPROM_Write((u8)x, (u16)y, (u8)z, tx, tx_len));
      return;
    }
  } else if (!strcmp(a[0], "SPI")) {
    if (n == 5 && !strcmp(a[1], "CFG") && parse_u32(a[2], 3U, &x) &&
        parse_u32(a[3], USB2P_SPI_CLOCK_HZ / 2U, &y) &&
        (!strcmp(a[4], "MSB") || !strcmp(a[4], "LSB"))) {
      result(Bridge_SPI_Config((u8)x, y, !strcmp(a[4], "LSB")));
      return;
    }
    if (n == 3 && !strcmp(a[1], "XFER") &&
        parse_hex(a[2], tx, USB2P_MAX_TRANSFER, &tx_len)) {
      status = Bridge_SPI_Transfer(tx, rx, tx_len);
      if (status)
        result(status);
      else {
        strcpy(response, "OK ");
        append_hex(response, sizeof(response), rx, tx_len);
        strcat(response, "\r\n");
        response_length = (u16)strlen(response);
        response_offset = 0;
      }
      return;
    }
  } else if (!strcmp(a[0], "FLASH") && n >= 2) {

    if (n == 2 && !strcmp(a[1], "ID")) {
      status = Bridge_SPI_Flash_ID(rx);
      if (status)
        result(status);
      else
        respond("OK %02X%02X%02X\r\n", rx[0], rx[1], rx[2]);
      return;
    }
    if (n == 4 && !strcmp(a[1], "READ") && parse_u32(a[2], 0xFFFFFF, &x) &&
        parse_u32(a[3], USB2P_MAX_TRANSFER, &y)) {
      status = Bridge_SPI_Flash_Read(x, rx, (u8)y);
      if (status)
        result(status);
      else {
        strcpy(response, "OK ");
        append_hex(response, sizeof(response), rx, (u8)y);
        strcat(response, "\r\n");
        response_length = (u16)strlen(response);
        response_offset = 0;
      }
      return;
    }
    if (n == 4 && !strcmp(a[1], "WRITE") && parse_u32(a[2], 0xFFFFFF, &x) &&
        parse_hex(a[3], tx, USB2P_MAX_TRANSFER, &tx_len)) {
      result(Bridge_SPI_Flash_Program(x, tx, tx_len));
      return;
    }
    if (n == 4 && !strcmp(a[1], "ERASE4K") && parse_u32(a[2], 0xFFFFFF, &x) &&
        !strcmp(a[3], "CONFIRM")) {
      result(Bridge_SPI_Flash_Erase4K(x));
      return;
    }
  } else if (!strcmp(a[0], "PD")) {
    if (n == 2 && !strcmp(a[1], "STATUS")) {
      respond("OK CONNECTED=%u STATE=%u CC=%u PDO_COUNT=%u CONTRACT=%u\r\n",
              PD_Ctl.Flag.Bit.Connected, PD_Ctl.PD_State,
              (USBPD->CONFIG & CC_SEL) ? 2U : 1U, PDO_Len,
              PD_Ctl.Flag.Bit.PD_Comm_Succ);
      return;
    }
    if (n == 2 && !strcmp(a[1], "PDO")) {
      strcpy(response, "OK");
      for (i = 1; i <= PDO_Len && i <= 7; i++) {
        char item[40];
        PD_PDO_Analyse(i, &Adapter_SrcCap[1], &current, &voltage);
        snprintf(item, sizeof(item), " %u:%umV/%umA", i, voltage, current);
        strncat(response, item, sizeof(response) - strlen(response) - 3U);
      }
      strcat(response, "\r\n");
      response_length = (u16)strlen(response);
      response_offset = 0;
      return;
    }
  }
  respond("ERR COMMAND\r\n");
}

void Command_Init(void) {
  line_length = response_length = response_offset = 0;
  queue_head = queue_tail = queue_count = queue_overflow = line_overflow = 0;
}

static void queue_line(void) {
  if (line_overflow) {
    if (queue_count < COMMAND_QUEUE_DEPTH) {
      strcpy(command_queue[queue_tail], "#LINE_TOO_LONG");
      queue_tail = (u8)((queue_tail + 1U) % COMMAND_QUEUE_DEPTH);
      queue_count++;
    } else {
      queue_overflow = 1U;
    }
  } else if (line_length) {
    if (queue_count < COMMAND_QUEUE_DEPTH) {
      line[line_length] = 0;
      strcpy(command_queue[queue_tail], line);
      queue_tail = (u8)((queue_tail + 1U) % COMMAND_QUEUE_DEPTH);
      queue_count++;
    } else {
      queue_overflow = 1U;
    }
  }
  line_length = 0;
  line_overflow = 0;
}

void Command_Task(void) {
  u8 packet[USB2P_CDC_PACKET_SIZE];
  u8 count = CDC_Read(packet, sizeof(packet));
  u8 i;
  if (response_offset < response_length && CDC_TxReady()) {
    u16 remaining = response_length - response_offset;
    u8 send = remaining > USB2P_CDC_PACKET_SIZE ? USB2P_CDC_PACKET_SIZE
                                                : (u8)remaining;
    if (CDC_Write((u8 *)&response[response_offset], send))
      response_offset += send;
  }
  for (i = 0; i < count; i++) {
    char c = (char)packet[i];
    if (c == '\r' || c == '\n') {
      queue_line();
    } else if (c >= 32 && c < 127 && !line_overflow) {
      if (line_length < LINE_SIZE - 1U)
        line[line_length++] = (char)toupper((unsigned char)c);
      else
        line_overflow = 1U;
    }
  }
  if (response_offset >= response_length) {
    if (queue_count) {
      if (!strcmp(command_queue[queue_head], "#LINE_TOO_LONG"))
        respond("ERR LINE_TOO_LONG\r\n");
      else
        execute(command_queue[queue_head]);
      queue_head = (u8)((queue_head + 1U) % COMMAND_QUEUE_DEPTH);
      queue_count--;
    } else if (queue_overflow) {
      queue_overflow = 0;
      respond("ERR QUEUE_FULL\r\n");
    }
  }
}
