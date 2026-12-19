#include "ch32x035_usbfs_device.h"
#include <string.h>

#define EP0_SIZE 64U
#define EP_NOTIFY 1U
#define EP_DATA 2U
#define RX_RING_SIZE 256U

#define USB_IOEN 0x00000080
#define USB_PHY_V33 0x00000040
#define UDP_PUE_MASK 0x0000000C
#define UDP_PUE_10K 0x00000008
#define UDP_PUE_1K5 0x0000000C
#define UDM_PUE_MASK 0x00000003

static const u8 device_descriptor[] = {0x12, 0x01,     0x00, 0x02, 0x02, 0x00,
                                       0x00, EP0_SIZE, 0x86, 0x1A, 0x35, 0x20,
                                       0x00, 0x01,     0x01, 0x02, 0x03, 0x01};

static const u8 config_descriptor[] = {
    0x09, 0x02, 0x4B, 0x00, 0x02, 0x01, 0x00, 0x80, 0x32, 0x08, 0x0B,
    0x00, 0x02, 0x02, 0x02, 0x01, 0x00, 0x09, 0x04, 0x00, 0x00, 0x01,
    0x02, 0x02, 0x01, 0x00, 0x05, 0x24, 0x00, 0x10, 0x01, 0x05, 0x24,
    0x01, 0x00, 0x01, 0x04, 0x24, 0x02, 0x02, 0x05, 0x24, 0x06, 0x00,
    0x01, 0x07, 0x05, 0x81, 0x03, 0x08, 0x00, 0x10, 0x09, 0x04, 0x01,
    0x00, 0x02, 0x0A, 0x00, 0x00, 0x00, 0x07, 0x05, 0x02, 0x02, 0x40,
    0x00, 0x00, 0x07, 0x05, 0x82, 0x02, 0x40, 0x00, 0x00};

static const u8 language_string[] = {0x04, 0x03, 0x09, 0x04};
static const u8 manufacturer_string[] = {0x08, 0x03, 'W', 0, 'C', 0, 'H', 0};
static const u8 product_string[] = {0x1A, 0x03, 'U', 0, 'S', 0, 'B', 0, '2', 0,
                                    'P',  0,    ' ', 0, 'B', 0, 'r', 0, 'i', 0,
                                    'd',  0,    'g', 0, 'e', 0};
static const u8 serial_string[] = {0x12, 0x03, 'C', 0, 'H', 0, '3', 0, '2', 0,
                                   'X',  0,    '0', 0, '3', 0, '5', 0};

__attribute__((aligned(4))) static u8 ep0_buffer[EP0_SIZE];
__attribute__((aligned(4))) static u8 ep1_buffer[EP0_SIZE];
__attribute__((aligned(4))) static u8 ep2_buffer[EP0_SIZE * 2U];
static volatile u8 rx_buffer[RX_RING_SIZE];
static volatile u16 rx_head, rx_tail, rx_count;
static volatile u8 tx_busy;
static volatile u8 setup_code, setup_type;
static volatile u16 setup_length, setup_value, setup_index;
static const u8 *descriptor_ptr;
static u8 line_coding[7] = {0x00, 0xC2, 0x01, 0x00, 0x00, 0x00, 0x08};
volatile u8 USBFS_DevConfig;

#define SETUP_PACKET ((PUSB_SETUP_REQ)ep0_buffer)
#define EP2_OUT (ep2_buffer)
#define EP2_IN (ep2_buffer + EP0_SIZE)

static void endpoints_init(void) {
  USBFSD->UEP4_1_MOD = USBFS_UEP1_TX_EN;
  USBFSD->UEP2_3_MOD = USBFS_UEP2_TX_EN | USBFS_UEP2_RX_EN;
  USBFSD->UEP0_DMA = (u32)ep0_buffer;
  USBFSD->UEP1_DMA = (u32)ep1_buffer;
  USBFSD->UEP2_DMA = (u32)ep2_buffer;
  USBFSD->UEP0_CTRL_H = USBFS_UEP_R_RES_ACK | USBFS_UEP_T_RES_NAK;
  USBFSD->UEP1_CTRL_H = USBFS_UEP_R_RES_NAK | USBFS_UEP_T_RES_NAK;
  USBFSD->UEP2_CTRL_H = USBFS_UEP_R_RES_ACK | USBFS_UEP_T_RES_NAK;
  USBFSD->UEP1_TX_LEN = 0;
  USBFSD->UEP2_TX_LEN = 0;
  rx_head = rx_tail = rx_count = 0;
  tx_busy = 0;
}

void USBFS_RCC_Init(void) {
  RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO, ENABLE);
  RCC_AHBPeriphClockCmd(RCC_AHBPeriph_USBFS, ENABLE);
}

void USBFS_Device_Init(FunctionalState state, PWR_VDD voltage) {
  GPIO_InitTypeDef gpio = {0};
  if (state == DISABLE) {
    AFIO->CTLR &= ~(UDP_PUE_MASK | UDM_PUE_MASK | USB_IOEN);
    USBFSD->BASE_CTRL = USBFS_UC_RESET_SIE | USBFS_UC_CLR_ALL;
    NVIC_DisableIRQ(USBFS_IRQn);
    return;
  }
  RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC, ENABLE);
  gpio.GPIO_Pin = GPIO_Pin_16;
  gpio.GPIO_Mode = GPIO_Mode_IN_FLOATING;
  GPIO_Init(GPIOC, &gpio);
  gpio.GPIO_Pin = GPIO_Pin_17;
  gpio.GPIO_Mode = GPIO_Mode_IPU;
  GPIO_Init(GPIOC, &gpio);
  if (voltage == PWR_VDD_5V)
    AFIO->CTLR = (AFIO->CTLR & ~(UDP_PUE_MASK | UDM_PUE_MASK | USB_PHY_V33)) |
                 UDP_PUE_10K | USB_IOEN;
  else
    AFIO->CTLR = (AFIO->CTLR & ~(UDP_PUE_MASK | UDM_PUE_MASK)) | USB_PHY_V33 |
                 UDP_PUE_1K5 | USB_IOEN;
  USBFSD->BASE_CTRL = 0;
  endpoints_init();
  USBFSD->DEV_ADDR = 0;
  USBFSD->BASE_CTRL = USBFS_UC_DEV_PU_EN | USBFS_UC_INT_BUSY | USBFS_UC_DMA_EN;
  USBFSD->INT_FG = 0xFF;
  USBFSD->UDEV_CTRL = USBFS_UD_PD_DIS | USBFS_UD_PORT_EN;
  USBFSD->INT_EN = USBFS_UIE_SUSPEND | USBFS_UIE_BUS_RST | USBFS_UIE_TRANSFER;
  NVIC_EnableIRQ(USBFS_IRQn);
}

u8 CDC_Read(u8 *data, u8 max_len) {
  u8 len, i;
  if (!data || !max_len)
    return 0;
  NVIC_DisableIRQ(USBFS_IRQn);
  len = (rx_count < max_len) ? (u8)rx_count : max_len;
  for (i = 0; i < len; i++) {
    data[i] = rx_buffer[rx_head];
    rx_head = (u16)((rx_head + 1U) % RX_RING_SIZE);
  }
  rx_count = (u16)(rx_count - len);
  USBFSD->UEP2_CTRL_H =
      (USBFSD->UEP2_CTRL_H & ~USBFS_UEP_R_RES_MASK) | USBFS_UEP_R_RES_ACK;
  NVIC_EnableIRQ(USBFS_IRQn);
  return len;
}

u8 CDC_TxReady(void) { return (USBFS_DevConfig && !tx_busy) ? 1U : 0U; }

u8 CDC_Write(const u8 *data, u8 len) {
  if (!data || !len || len > EP0_SIZE || !CDC_TxReady())
    return 0;
  memcpy(EP2_IN, data, len);
  tx_busy = 1;
  USBFSD->UEP2_TX_LEN = len;
  USBFSD->UEP2_CTRL_H =
      (USBFSD->UEP2_CTRL_H & ~USBFS_UEP_T_RES_MASK) | USBFS_UEP_T_RES_ACK;
  return len;
}

void USBFS_IRQHandler(void) __attribute__((interrupt("WCH-Interrupt-fast")));
void USBFS_IRQHandler(void) {
  u8 flag = USBFSD->INT_FG;
  u8 status = USBFSD->INT_ST;
  u16 len = 0;
  u8 error = 0;

  if (flag & USBFS_UIF_TRANSFER) {
    switch (status & USBFS_UIS_TOKEN_MASK) {
    case USBFS_UIS_TOKEN_IN:
      switch (status & (USBFS_UIS_TOKEN_MASK | USBFS_UIS_ENDP_MASK)) {
      case USBFS_UIS_TOKEN_IN | 0:
        if (setup_length) {
          len = setup_length > EP0_SIZE ? EP0_SIZE : setup_length;
          memcpy(ep0_buffer, descriptor_ptr, len);
          descriptor_ptr += len;
          setup_length -= len;
          USBFSD->UEP0_TX_LEN = len;
          USBFSD->UEP0_CTRL_H ^= USBFS_UEP_T_TOG;
        } else if (setup_code == USB_SET_ADDRESS) {
          USBFSD->DEV_ADDR =
              (USBFSD->DEV_ADDR & USBFS_UDA_GP_BIT) | (u8)setup_value;
          USBFSD->UEP0_CTRL_H = USBFS_UEP_R_RES_ACK | USBFS_UEP_T_RES_NAK;
        } else {
          USBFSD->UEP0_TX_LEN = 0;
          USBFSD->UEP0_CTRL_H = USBFS_UEP_R_RES_ACK | USBFS_UEP_T_RES_NAK;
        }
        break;
      case USBFS_UIS_TOKEN_IN | EP_DATA:
        USBFSD->UEP2_CTRL_H ^= USBFS_UEP_T_TOG;
        USBFSD->UEP2_CTRL_H =
            (USBFSD->UEP2_CTRL_H & ~USBFS_UEP_T_RES_MASK) | USBFS_UEP_T_RES_NAK;
        tx_busy = 0;
        break;
      default:
        break;
      }
      break;

    case USBFS_UIS_TOKEN_OUT:
      if ((status & USBFS_UIS_ENDP_MASK) == EP_DATA &&
          (status & USBFS_UIS_TOG_OK)) {
        len = USBFSD->RX_LEN;
        if (len <= EP0_SIZE && (u16)(RX_RING_SIZE - rx_count) >= len) {
          u16 i;
          for (i = 0; i < len; i++) {
            rx_buffer[rx_tail] = EP2_OUT[i];
            rx_tail = (u16)((rx_tail + 1U) % RX_RING_SIZE);
          }
          rx_count = (u16)(rx_count + len);
          USBFSD->UEP2_CTRL_H ^= USBFS_UEP_R_TOG;
          USBFSD->UEP2_CTRL_H = (USBFSD->UEP2_CTRL_H & ~USBFS_UEP_R_RES_MASK) |
                                USBFS_UEP_R_RES_ACK;
        } else {
          USBFSD->UEP2_CTRL_H = (USBFSD->UEP2_CTRL_H & ~USBFS_UEP_R_RES_MASK) |
                                USBFS_UEP_R_RES_NAK;
        }
      } else if ((status & USBFS_UIS_ENDP_MASK) == 0 &&
                 (status & USBFS_UIS_TOG_OK)) {
        if ((setup_type & (USB_REQ_TYP_MASK | USB_REQ_RECIP_MASK)) ==
                (USB_REQ_TYP_CLASS | USB_REQ_RECIP_INTERF) &&
            setup_code == CDC_SET_LINE_CODING) {
          if (setup_index != 0U || setup_length != 7U || USBFSD->RX_LEN != 7U) {
            USBFSD->UEP0_CTRL_H = USBFS_UEP_T_TOG | USBFS_UEP_T_RES_STALL |
                                  USBFS_UEP_R_TOG | USBFS_UEP_R_RES_STALL;
            break;
          }
          memcpy(line_coding, ep0_buffer, 7);
          setup_length = 0;
        }
        USBFSD->UEP0_TX_LEN = 0;
        USBFSD->UEP0_CTRL_H = USBFS_UEP_T_TOG | USBFS_UEP_T_RES_ACK |
                              USBFS_UEP_R_TOG | USBFS_UEP_R_RES_ACK;
      }
      break;

    case USBFS_UIS_TOKEN_SETUP:
      setup_type = SETUP_PACKET->bRequestType;
      setup_code = SETUP_PACKET->bRequest;
      setup_length = SETUP_PACKET->wLength;
      setup_value = SETUP_PACKET->wValue;
      setup_index = SETUP_PACKET->wIndex;
      (void)setup_index;
      if ((setup_type & USB_REQ_TYP_MASK) == USB_REQ_TYP_STANDARD) {
        switch (setup_code) {
        case USB_GET_DESCRIPTOR:
          switch ((u8)(setup_value >> 8)) {
          case USB_DESCR_TYP_DEVICE:
            descriptor_ptr = device_descriptor;
            len = sizeof(device_descriptor);
            break;
          case USB_DESCR_TYP_CONFIG:
            descriptor_ptr = config_descriptor;
            len = sizeof(config_descriptor);
            break;
          case USB_DESCR_TYP_STRING:
            switch ((u8)setup_value) {
            case 0:
              descriptor_ptr = language_string;
              len = sizeof(language_string);
              break;
            case 1:
              descriptor_ptr = manufacturer_string;
              len = sizeof(manufacturer_string);
              break;
            case 2:
              descriptor_ptr = product_string;
              len = sizeof(product_string);
              break;
            case 3:
              descriptor_ptr = serial_string;
              len = sizeof(serial_string);
              break;
            default:
              error = 1;
              break;
            }
            break;
          default:
            error = 1;
            break;
          }
          if (!error) {
            if (setup_length > len)
              setup_length = len;
            len = setup_length > EP0_SIZE ? EP0_SIZE : setup_length;
            memcpy(ep0_buffer, descriptor_ptr, len);
            descriptor_ptr += len;
            setup_length -= len;
          }
          break;
        case USB_SET_ADDRESS:
          len = 0;
          break;
        case USB_GET_CONFIGURATION:
          ep0_buffer[0] = USBFS_DevConfig;
          len = 1;
          setup_length = 0;
          break;
        case USB_SET_CONFIGURATION:
          if (setup_value > 1U || setup_length != 0U)
            error = 1;
          else {
            USBFS_DevConfig = (u8)setup_value;
            len = 0;
            setup_length = 0;
          }
          break;
        case USB_GET_INTERFACE:
          ep0_buffer[0] = 0;
          len = 1;
          setup_length = 0;
          break;
        case USB_SET_INTERFACE:
          len = 0;
          setup_length = 0;
          break;
        case USB_GET_STATUS:
          ep0_buffer[0] = 0;
          ep0_buffer[1] = 0;
          len = 2;
          setup_length = 0;
          break;
        case USB_CLEAR_FEATURE:
          len = 0;
          setup_length = 0;
          break;
        default:
          error = 1;
          break;
        }
      } else if ((setup_type & (USB_REQ_TYP_MASK | USB_REQ_RECIP_MASK)) ==
                 (USB_REQ_TYP_CLASS | USB_REQ_RECIP_INTERF)) {
        if (setup_index != 0U) {
          error = 1;
        } else {
          switch (setup_code) {
          case CDC_GET_LINE_CODING:
            if (!(setup_type & USB_REQ_TYP_IN)) {
              error = 1;
              break;
            }
            len = setup_length < 7U ? setup_length : 7U;
            memcpy(ep0_buffer, line_coding, len);
            setup_length = 0;
            break;
          case CDC_SET_LINE_CODING:
            if ((setup_type & USB_REQ_TYP_IN) || setup_length != 7U)
              error = 1;
            len = 0;
            break;
          case CDC_SET_LINE_CTLSTE:
          case CDC_SEND_BREAK:
            if ((setup_type & USB_REQ_TYP_IN) || setup_length != 0U)
              error = 1;
            len = 0;
            setup_length = 0;
            break;
          default:
            error = 1;
            break;
          }
        }
      } else
        error = 1;

      if (error)
        USBFSD->UEP0_CTRL_H = USBFS_UEP_T_TOG | USBFS_UEP_T_RES_STALL |
                              USBFS_UEP_R_TOG | USBFS_UEP_R_RES_STALL;
      else {
        USBFSD->UEP0_TX_LEN = len;
        USBFSD->UEP0_CTRL_H = USBFS_UEP_T_TOG | USBFS_UEP_T_RES_ACK |
                              USBFS_UEP_R_TOG | USBFS_UEP_R_RES_ACK;
      }
      break;
    default:
      break;
    }
    USBFSD->INT_FG = USBFS_UIF_TRANSFER;
  } else if (flag & USBFS_UIF_BUS_RST) {
    USBFSD->DEV_ADDR = 0;
    USBFS_DevConfig = 0;
    endpoints_init();
    USBFSD->INT_FG = USBFS_UIF_BUS_RST;
  } else
    USBFSD->INT_FG = flag;
}
