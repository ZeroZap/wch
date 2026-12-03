#ifndef MULTI_SIM_H
#define MULTI_SIM_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { SIM_LANES = 8, SIM_SLOTS = 128, SIM_JSON_MAX = 14 * 1024 };
enum {
    LANE_POWER = 2, LANE_CLOCK = 4, LANE_RESET = 8, LANE_IO = 16,
    LANE_CLAMP = 32
};

typedef enum {
    SIM_OK, SIM_NO_ATR, SIM_UNSUPPORTED, SIM_TRANSPORT, SIM_ICCID_ERROR,
    SIM_IMSI_ERROR
} sim_status;

typedef struct {
    uint8_t iccid[10];
    uint8_t imsi[8];
    uint8_t iccid_digits;
    uint8_t imsi_digits;
    uint8_t status;
} sim_record;

typedef struct {
    uint8_t header[5];
    uint8_t data[32];
    uint8_t answer[256];
    uint16_t rx_size, available, tx_size, offset, burst, response_start;
    uint8_t header_sent, sw1, sw2, phase;
} sim_t0;

typedef struct {
    sim_t0 apdu;
    sim_record result;
    uint32_t deadline, expires;
    uint16_t wait_ms;
    uint8_t atr[33], aid[16];
    uint8_t atr_size, aid_size, dir_index, record_le, record_limit;
    uint8_t lane, slot, phase, step, cla, followups, retries, power, tx_retries;
    bool tx_pending;
    uint8_t tx_byte;
} sim_reader;

typedef enum { SIM_RX_NONE, SIM_RX_BYTE, SIM_RX_PARITY, SIM_RX_FAULT } sim_rx;
typedef enum { SIM_TX_WAIT, SIM_TX_OK, SIM_TX_NACK, SIM_TX_FAULT } sim_tx;

/* Hardware callbacks. Only the main loop owns the shift registers. */
void board_sim_frame(unsigned lane, uint8_t far_mux, uint8_t far_control,
                     uint8_t near_mux, uint8_t near_control);
void board_sim_uart(unsigned lane, bool enable);
void board_sim_send(unsigned lane, uint8_t byte);
sim_tx board_sim_sent(unsigned lane);
sim_rx board_sim_receive(unsigned lane, uint8_t *byte);

void sim_frame(unsigned slot, bool selected, uint8_t *far, uint8_t *near);
void sim_start(sim_reader *reader, unsigned lane, unsigned slot, uint32_t now);
bool sim_poll(sim_reader *reader, uint32_t now);
int sim_atr(const uint8_t *atr, size_t length, uint16_t *wait_ms);
unsigned sim_aid(const uint8_t *record, size_t length, uint8_t aid[16]);
bool sim_store_iccid(sim_record *record, const uint8_t *data, size_t length);
bool sim_store_imsi(sim_record *record, const uint8_t *data, size_t length);

bool sim_device_id(const char *value);
size_t sim_batch_json(char *out, size_t capacity, const char *device, const char *scan,
                      unsigned lane, const sim_record *cards, unsigned count);

static inline bool sim_due(uint32_t now, uint32_t deadline)
{
    return (int32_t)(now - deadline) >= 0;
}

#endif
