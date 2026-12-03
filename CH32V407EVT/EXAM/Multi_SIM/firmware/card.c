#include "sim.h"
#include <string.h>

enum { OFF, DISCHARGE, SET_RAIL, SELECT, START_CLOCK, START_ATR, ATR, COMMAND, DONE };
enum { HEADER, PROCEDURE, SEND, RECEIVE, STATUS, COMPLETE };
enum { MF, ICCID_SELECT, ICCID_READ, DIR, DIR_READ, USIM, GSM, IMSI_SELECT, IMSI_READ };
enum { ATR_INVALID = -1, ATR_UNSUPPORTED = -2 };

void sim_frame(unsigned slot, bool selected, uint8_t *far, uint8_t *near)
{
    uint8_t bits = (uint8_t)(((slot & 15u) << 4) | 0x0fu);
    if (selected)
        bits &= (uint8_t)~(1u << ((slot >> 4) & 3u));
    *near = (slot < 64) ? bits : 0x0f;
    *far = (slot >= 64) ? bits : 0x0f;
}

/* A complete direct-convention ATR returns 1, while a prefix returns 0. */
int sim_atr(const uint8_t *atr, size_t length, uint16_t *wait_ms)
{
    if (!length)
        return 0;
    if (atr[0] != 0x3b)
        return atr[0] == 0x3f ? ATR_UNSUPPORTED : ATR_INVALID;
    if (length < 2)
        return 0;
    unsigned mask = atr[1] >> 4, historical = atr[1] & 15u;
    unsigned position = 2, group = 1, first_protocol = 0, wi = 10;
    bool tck = false, supported = true;
    while (mask) {
        if (mask & 1) {
            if (position >= length)
                return 0;
            /* The reader stays at default parameters and does not negotiate PPS. */
            if (group == 2 && ((atr[position] & 15) != 0 || !(atr[position] & 0x10)))
                supported = false;
            ++position;
        }
        if (mask & 2) {
            if (position >= length)
                return 0;
            ++position;
        }
        if (mask & 4) {
            if (position >= length)
                return 0;
            if (group == 2 && first_protocol == 0) {
                wi = atr[position];
                if (!wi)
                    return ATR_INVALID;
            }
            ++position;
        }
        if (!(mask & 8))
            break;
        if (position >= length)
            return 0;
        unsigned td = atr[position++];
        if (group == 1)
            first_protocol = td & 15;
        tck |= (td & 15) != 0;
        mask = td >> 4;
        ++group;
    }
    unsigned total = position + historical + tck;
    if (total > 33 || length > total)
        return ATR_INVALID;
    if (length < total)
        return 0;
    if (tck) {
        uint8_t check = 0;
        for (unsigned i = 1; i < total; ++i)
            check ^= atr[i];
        if (check)
            return ATR_INVALID;
    }
    if (!supported || first_protocol != 0)
        return ATR_UNSUPPORTED;
    /* Ceiling of 960 * WI ETU at 9,600 bit/s, plus tick quantization. */
    *wait_ms = (uint16_t)(100u * wi + 2);
    return 1;
}

static bool tlv(const uint8_t **p, size_t *remaining, unsigned *tag,
                const uint8_t **value, size_t *length)
{
    if (*remaining < 2)
        return false;
    const uint8_t *cursor = *p;
    size_t left = *remaining;
    *tag = *cursor++;
    --left;
    if ((*tag & 31) == 31) {
        unsigned b;
        do {
            if (left < 2 || *tag > 0xffffu)
                return false;
            b = *cursor++;
            --left;
            *tag = (*tag << 8) | b;
        } while (b & 0x80);
    }
    size_t n = *cursor++;
    --left;
    if (n & 0x80) {
        unsigned count = n & 0x7f;
        if (!count || count > 2 || left < count)
            return false;
        n = 0;
        while (count--) {
            n = (n << 8) | *cursor++;
            --left;
        }
    }
    if (n > left)
        return false;
    *value = cursor;
    *length = n;
    *p = cursor + n;
    *remaining = left - n;
    return true;
}

unsigned sim_aid(const uint8_t *record, size_t length, uint8_t aid[16])
{
    static const uint8_t usim[] = {0xa0, 0, 0, 0, 0x87, 0x10, 0x02};
    unsigned tag, child;
    const uint8_t *value, *item;
    size_t size, item_size;
    while (tlv(&record, &length, &tag, &value, &size)) {
        if (tag != 0x61)
            continue;
        while (tlv(&value, &size, &child, &item, &item_size)) {
            if (child == 0x4f && item_size >= sizeof usim && item_size <= 16 &&
                memcmp(item, usim, sizeof usim) == 0) {
                memcpy(aid, item, item_size);
                return (unsigned)item_size;
            }
        }
    }
    return 0;
}

static void dir_geometry(sim_reader *r)
{
    const uint8_t *root = r->apdu.answer, *body, *val;
    size_t remaining = r->apdu.offset, n, length;
    unsigned tag;
    r->record_le = 0;  /* Le=256, then honor a 6Cxx correction. */
    r->record_limit = 32;
    if (!tlv(&root, &remaining, &tag, &body, &n) || tag != 0x62)
        return;
    while (tlv(&body, &n, &tag, &val, &length)) {
        if (tag == 0x82 && length >= 5 && !val[2] && val[3] && val[4]) {
            r->record_le = val[3];
            r->record_limit = val[4];
            return;
        }
    }
}

static unsigned digit(const uint8_t *data, unsigned index)
{
    return (data[index / 2] >> (4 * (index & 1))) & 15;
}

bool sim_store_iccid(sim_record *record, const uint8_t *data, size_t length)
{
    if (length != sizeof record->iccid)
        return false;
    unsigned count = 20;
    while (count && digit(data, count - 1) == 15)
        --count;
    if (count < 18)
        return false;
    for (unsigned i = 0; i < count; ++i)
        if (digit(data, i) > 9)
            return false;
    memcpy(record->iccid, data, sizeof record->iccid);
    record->iccid_digits = (uint8_t)count;
    return true;
}

bool sim_store_imsi(sim_record *record, const uint8_t *data, size_t length)
{
    if (length < 2 || data[0] < 1 || data[0] > 8 || data[0] >= length ||
        (data[1] & 7) != 1)
        return false;
    unsigned odd = (data[1] >> 3) & 1;
    unsigned count = 2u * data[0] - 2u + odd;
    if (count < 5 || count > 15)
        return false;
    if (!odd && digit(data + 1, count + 1) != 15)
        return false;
    uint8_t packed[sizeof record->imsi] = {0};
    for (unsigned i = 0; i < count; ++i) {
        unsigned value = digit(data + 1, i + 1);
        if (value > 9)
            return false;
        packed[i / 2] |= (uint8_t)(value << (4 * (i & 1)));
    }
    memcpy(record->imsi, packed, sizeof packed);
    record->imsi_digits = (uint8_t)count;
    return true;
}

static void frame(sim_reader *r, bool selected, uint8_t flags)
{
    uint8_t far, near;
    sim_frame(r->slot, selected, &far, &near);
    r->power = flags;
    board_sim_frame(r->lane, far, r->slot >= 64 ? flags : 0,
                    near, r->slot < 64 ? flags : 0);
}

static void shutdown(sim_reader *r, sim_status status, uint32_t now)
{
    r->result.status = (uint8_t)status;
    if (r->phase >= START_CLOCK) {
        frame(r, true, r->power & ~LANE_RESET);
        frame(r, true, r->power & ~(LANE_RESET | LANE_CLOCK | LANE_IO));
        frame(r, true, r->power | LANE_CLAMP);
    }
    board_sim_uart(r->lane, false);
    frame(r, r->phase >= START_CLOCK, LANE_CLAMP);
    r->phase = DISCHARGE;
    r->deadline = now + 20;
}

static void start_apdu(sim_reader *r, uint8_t ins, uint8_t p1, uint8_t p2,
                       unsigned p3, const uint8_t *data, uint32_t now)
{
    sim_t0 *a = &r->apdu;
    a->header[0] = r->cla;
    a->header[1] = ins;
    a->header[2] = p1;
    a->header[3] = p2;
    a->header[4] = (uint8_t)p3;
    a->tx_size = data ? (uint16_t)p3 : 0;
    a->rx_size = data ? 0 : (p3 ? (uint16_t)p3 : 256);
    if (data)
        memmove(a->data, data, p3);
    a->header_sent = 0;
    a->available = 0;
    a->offset = 0;
    a->response_start = 0;
    a->burst = 0;
    a->phase = HEADER;
    r->tx_pending = false;
    r->tx_retries = 0;
    r->deadline = now + r->wait_ms;
}

static void continue_read(sim_reader *r, uint8_t ins, uint8_t p1, uint8_t p2,
                          unsigned le, unsigned previous, uint32_t now)
{
    if (previous + (le ? le : 256) > sizeof r->apdu.answer) {
        shutdown(r, SIM_TRANSPORT, now);
        return;
    }
    start_apdu(r, ins, p1, p2, le, NULL, now);
    r->apdu.response_start = r->apdu.offset = (uint16_t)previous;
    r->apdu.rx_size += (uint16_t)previous;
}

static void select_fid(sim_reader *r, uint16_t fid, bool fcp, uint32_t now)
{
    uint8_t data[] = {(uint8_t)(fid >> 8), (uint8_t)fid};
    start_apdu(r, 0xa4, 0, r->cla || fcp ? (r->cla ? 0 : 4) : 12, 2, data, now);
}

static void command(sim_reader *r, unsigned step, uint32_t now)
{
    r->step = (uint8_t)step;
    r->followups = 0;
    switch (step) {
    case MF: select_fid(r, 0x3f00, false, now); break;
    case ICCID_SELECT: select_fid(r, 0x2fe2, false, now); break;
    case ICCID_READ: start_apdu(r, 0xb0, 0, 0, 10, NULL, now); break;
    case DIR: select_fid(r, 0x2f00, true, now); break;
    case DIR_READ: start_apdu(r, 0xb2, r->dir_index, 4, r->record_le, NULL, now); break;
    case USIM: start_apdu(r, 0xa4, 4, 12, r->aid_size, r->aid, now); break;
    case GSM: select_fid(r, 0x7f20, false, now); break;
    case IMSI_SELECT: select_fid(r, 0x6f07, false, now); break;
    case IMSI_READ: start_apdu(r, 0xb0, 0, 0, 9, NULL, now); break;
    }
}

static void advance_command(sim_reader *r, uint32_t now)
{
    sim_t0 *a = &r->apdu;
    unsigned sw = ((unsigned)a->sw1 << 8) | a->sw2;
    bool ok = sw == 0x9000 || a->sw1 == 0x91;
    if ((a->sw1 == 0x61 || a->sw1 == 0x9f) && r->followups < 4) {
        unsigned le = a->sw2;
        ++r->followups;
        continue_read(r, 0xc0, 0, 0, le, a->offset, now);
        return;
    }
    if (a->sw1 == 0x6c && !a->tx_size && r->followups < 4) {
        unsigned le = a->sw2;
        ++r->followups;
        continue_read(r, a->header[1], a->header[2], a->header[3], le, a->response_start, now);
        return;
    }
    switch (r->step) {
    case MF:
        if (ok)
            command(r, ICCID_SELECT, now);
        else if (!r->cla) {
            r->cla = 0xa0;
            command(r, MF, now);
        } else
            shutdown(r, SIM_ICCID_ERROR, now);
        break;
    case ICCID_SELECT:
        if (ok)
            command(r, ICCID_READ, now);
        else
            command(r, r->cla ? GSM : DIR, now);
        break;
    case ICCID_READ:
        if (ok)
            sim_store_iccid(&r->result, a->answer, a->offset);
        command(r, r->cla ? GSM : DIR, now);
        break;
    case DIR:
        if (ok) {
            dir_geometry(r);
            r->dir_index = 1;
            command(r, DIR_READ, now);
        } else
            command(r, GSM, now);
        break;
    case DIR_READ:
        r->aid_size = ok ? (uint8_t)sim_aid(a->answer, a->offset, r->aid) : 0;
        if (r->aid_size)
            command(r, USIM, now);
        else if (ok && r->dir_index < r->record_limit) {
            ++r->dir_index;
            command(r, DIR_READ, now);
        } else
            command(r, GSM, now);
        break;
    case USIM:
        command(r, ok ? IMSI_SELECT : GSM, now);
        break;
    case GSM:
        if (ok)
            command(r, IMSI_SELECT, now);
        else
            shutdown(r, r->result.iccid_digits ? SIM_IMSI_ERROR : SIM_ICCID_ERROR, now);
        break;
    case IMSI_SELECT:
        if (ok)
            command(r, IMSI_READ, now);
        else
            shutdown(r, r->result.iccid_digits ? SIM_IMSI_ERROR : SIM_ICCID_ERROR, now);
        break;
    case IMSI_READ:
        if (ok)
            sim_store_imsi(&r->result, a->answer, a->offset);
        shutdown(r, !r->result.iccid_digits ? SIM_ICCID_ERROR :
                    !r->result.imsi_digits ? SIM_IMSI_ERROR : SIM_OK, now);
        break;
    }
}

static void t0_send(sim_reader *r, uint8_t byte)
{
    board_sim_send(r->lane, byte);
    r->tx_byte = byte;
    r->tx_pending = true;
}

static void poll_apdu(sim_reader *r, uint32_t now)
{
    sim_t0 *a = &r->apdu;
    if (sim_due(now, r->deadline)) {
        shutdown(r, SIM_TRANSPORT, now);
        return;
    }
    if (r->tx_pending) {
        sim_tx sent = board_sim_sent(r->lane);
        if (sent == SIM_TX_WAIT)
            return;
        if (sent == SIM_TX_NACK && r->tx_retries < 2) {
            ++r->tx_retries;
            t0_send(r, r->tx_byte);
            return;
        }
        if (sent != SIM_TX_OK) {
            shutdown(r, SIM_TRANSPORT, now);
            return;
        }
        r->tx_pending = false;
        r->tx_retries = 0;
        r->deadline = now + r->wait_ms;
    }
    if (a->phase == HEADER) {
        t0_send(r, a->header[a->header_sent++]);
        if (a->header_sent == 5)
            a->phase = PROCEDURE;
        return;
    }
    if (a->phase == SEND) {
        t0_send(r, a->data[a->available++]);
        if (!--a->burst)
            a->phase = PROCEDURE;
        return;
    }
    for (unsigned work = 0; work < 8; ++work) {
        uint8_t byte;
        sim_rx received = board_sim_receive(r->lane, &byte);
        if (received == SIM_RX_NONE)
            return;
        if (received == SIM_RX_PARITY)
            continue;   /* USART emitted a character NACK. */
        if (received == SIM_RX_FAULT) {
            shutdown(r, SIM_TRANSPORT, now);
            return;
        }
        r->deadline = now + r->wait_ms;
        if (a->phase == RECEIVE) {
            a->answer[a->offset++] = byte;
            if (!--a->burst)
                a->phase = PROCEDURE;
        } else if (a->phase == STATUS) {
            a->sw2 = byte;
            a->phase = COMPLETE;
            advance_command(r, now);
            return;
        } else if (byte == 0x60) {
            continue;
        } else if (byte == a->header[1] || (byte ^ a->header[1]) == 0xff) {
            unsigned left = a->tx_size ? a->tx_size - a->available : a->rx_size - a->offset;
            if (!left) {
                shutdown(r, SIM_TRANSPORT, now);
                return;
            }
            a->burst = byte == a->header[1] ? (uint16_t)left : 1;
            a->phase = a->tx_size ? SEND : RECEIVE;
            if (a->tx_size)
                return;
        } else if ((byte & 0xf0) == 0x60 || (byte & 0xf0) == 0x90) {
            a->sw1 = byte;
            a->phase = STATUS;
        } else {
            shutdown(r, SIM_TRANSPORT, now);
            return;
        }
    }
}

void sim_start(sim_reader *r, unsigned lane, unsigned slot, uint32_t now)
{
    memset(r, 0, sizeof *r);
    r->lane = (uint8_t)lane;
    r->slot = (uint8_t)slot;
    r->deadline = now;
    r->phase = OFF;
}

bool sim_poll(sim_reader *r, uint32_t now)
{
    if (r->phase == COMMAND) {
        if (sim_due(now, r->expires))
            shutdown(r, SIM_TRANSPORT, now);
        else
            poll_apdu(r, now);
        return false;
    }
    if (r->phase == ATR) {
        for (unsigned work = 0; work < 8; ++work) {
            uint8_t byte;
            sim_rx received = board_sim_receive(r->lane, &byte);
            if (received == SIM_RX_NONE)
                break;
            if (received == SIM_RX_PARITY)
                continue;
            if (received == SIM_RX_FAULT || r->atr_size == sizeof r->atr) {
                shutdown(r, SIM_TRANSPORT, now);
                return false;
            }
            r->atr[r->atr_size++] = byte;
            int atr = sim_atr(r->atr, r->atr_size, &r->wait_ms);
            if (atr < 0) {
                shutdown(r, atr == ATR_UNSUPPORTED ? SIM_UNSUPPORTED : SIM_TRANSPORT, now);
                return false;
            }
            if (atr > 0) {
                r->phase = COMMAND;
                r->expires = now + 45000;
                command(r, MF, now);
                return false;
            }
            r->deadline = now + 101;
        }
        if (sim_due(now, r->deadline))
            shutdown(r, r->atr_size ? SIM_TRANSPORT : SIM_NO_ATR, now);
        return false;
    }
    if (!sim_due(now, r->deadline))
        return false;
    switch (r->phase) {
    case OFF:
        frame(r, false, 0);   /* Stage the address with all four bank enables high. */
        r->phase = SET_RAIL;
        r->deadline = now + 1;
        break;
    case SET_RAIL:
        frame(r, false, LANE_POWER);
        r->phase = SELECT;
        r->deadline = now + 3;
        break;
    case SELECT:
        frame(r, true, LANE_POWER);
        r->phase = START_CLOCK;
        r->deadline = now + 3;
        break;
    case START_CLOCK:
        board_sim_uart(r->lane, true);
        frame(r, true, LANE_POWER | LANE_IO | LANE_CLOCK);
        r->phase = START_ATR;
        r->deadline = now + 2;
        break;
    case START_ATR:
        frame(r, true, LANE_POWER | LANE_IO | LANE_CLOCK | LANE_RESET);
        r->phase = ATR;
        r->deadline = now + 13;
        break;
    case DISCHARGE:
        frame(r, false, 0);
        if (r->retries == 0 && (r->result.status == SIM_NO_ATR ||
                               r->result.status == SIM_TRANSPORT)) {
            unsigned lane = r->lane, slot = r->slot;
            sim_start(r, lane, slot, now);
            r->retries = 1;
            break;
        }
        r->phase = DONE;
        return true;
    case DONE: return true;
    }
    return false;
}
