#include "sim.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { const char *tx, *rx; } exchange;

static const exchange usim[] = {
    {"00A4000C023F00", "9000"},
    {"00A4000C022FE2", "9000"},
    {"00B000000A", "604F904F784F564F344F126105"},
    {"00C0000005", "C090785634F29000"},
    {"00A40004022F00", "6109"},
    {"00C0000009", "C0620782054200000C019000"},
    {"00B201040C", "6C0B"},
    {"00B201040B", "B261094F07A00000008710029000"},
    {"00A4040C07A0000000871002", "9000"},
    {"00A4000C026F07", "9000"},
    {"00B0000009", "B00809214365870921439000"},
};

static const exchange gsm[] = {
    {"00A4000C02", "6E00"},
    {"A0A40000023F00", "9F02"},
    {"A0C0000002", "C000009000"},
    {"A0A40000022FE2", "9000"},
    {"A0B000000A", "B0907856341290785634F29000"},
    {"A0A40000027F20", "9000"},
    {"A0A40000026F07", "9000"},
    {"A0B0000009", "B00809214365870921439000"},
};

static struct {
    const exchange *trace;
    unsigned trace_len, read_index, tx_index, resp_head, resp_tail, activations;
    uint8_t responses[512], control;
    bool uart, inverse;
} fake[SIM_LANES];

static uint8_t hex(const char *text)
{
    unsigned value;
    assert(sscanf(text, "%2x", &value) == 1);
    return (uint8_t)value;
}

static void receive(unsigned lane, const char *response)
{
    while (*response) {
        assert(fake[lane].resp_head < sizeof fake[lane].responses);
        fake[lane].responses[fake[lane].resp_head++] = hex(response);
        response += 2;
    }
}

void board_sim_frame(unsigned lane, uint8_t far, uint8_t far_control,
                     uint8_t near, uint8_t near_control)
{
    unsigned far_on = (~far) & 15u, near_on = (~near) & 15u;
    assert(!(far_on && near_on));
    assert(!(far_on & (far_on - 1u)) && !(near_on & (near_on - 1u)));
    assert(!(far_control && near_control));
    assert(!(far_control && near_on) && !(near_control && far_on));
    uint8_t control = far_control | near_control;
    if (control & LANE_RESET) {
        assert(fake[lane].uart);
        assert((control & (LANE_POWER | LANE_CLOCK | LANE_IO)) ==
               (LANE_POWER | LANE_CLOCK | LANE_IO));
        assert(far_on || near_on);
        if (!(fake[lane].control & LANE_RESET)) {
            ++fake[lane].activations;
            if (fake[lane].inverse)
                receive(lane, "3F");
            else if (fake[lane].trace)
                receive(lane, "3B00");
        }
    }
    if (control & LANE_CLAMP)
        assert(!(control & (LANE_RESET | LANE_CLOCK | LANE_IO)));
    fake[lane].control = control;
}

void board_sim_uart(unsigned lane, bool enable)
{
    fake[lane].uart = enable;
}

void board_sim_send(unsigned lane, uint8_t byte)
{
    assert(fake[lane].uart && (fake[lane].control & LANE_RESET));
    assert(fake[lane].read_index < fake[lane].trace_len);
    const exchange *step = &fake[lane].trace[fake[lane].read_index];
    unsigned cursor = fake[lane].tx_index;
    unsigned command_size = (unsigned)strlen(step->tx) / 2;
    assert(cursor < command_size && hex(step->tx + cursor * 2) == byte);
    ++fake[lane].tx_index;
    if (fake[lane].tx_index == command_size) {
        receive(lane, step->rx);
        ++fake[lane].read_index;
        fake[lane].tx_index = 0;
    } else if (fake[lane].tx_index == 5) {
        uint8_t ins = hex(step->tx + 2);
        assert(fake[lane].resp_head < sizeof fake[lane].responses);
        fake[lane].responses[fake[lane].resp_head++] = ins;
    }
}

sim_tx board_sim_sent(unsigned lane)
{
    assert(fake[lane].uart);
    return SIM_TX_OK;
}

sim_rx board_sim_receive(unsigned lane, uint8_t *byte)
{
    if (fake[lane].resp_tail == fake[lane].resp_head)
        return SIM_RX_NONE;
    *byte = fake[lane].responses[fake[lane].resp_tail++];
    return SIM_RX_BYTE;
}

static void test_parsers_and_selection(void)
{
    uint16_t wait = 0;
    static const uint8_t minimal[] = {0x3b, 0};
    static const uint8_t t1[] = {0x3b, 0x80, 0x01, 0x81};
    static const uint8_t bad_tck[] = {0x3b, 0x80, 0x01, 0xaa};
    static const uint8_t work_wait[] = {0x3b, 0x80, 0x40, 0x14};
    assert(sim_atr(minimal, 1, &wait) == 0);
    assert(sim_atr(minimal, 2, &wait) == 1 && wait == 1002);
    assert(sim_atr(t1, sizeof t1, &wait) == -2);
    assert(sim_atr(bad_tck, sizeof bad_tck, &wait) == -1);
    assert(sim_atr(work_wait, sizeof work_wait, &wait) == 1 && wait == 2002);
    for (unsigned i = 0; i < 128; ++i) {
        uint8_t far, near;
        uint8_t expected = (uint8_t)(((i & 15u) << 4) | 15u);
        sim_frame(i, true, &far, &near);
        assert((i < 64 ? near : far) == (expected & ~(1u << ((i >> 4) & 3u))));
        assert((i < 64 ? far : near) == 15u);
        sim_frame(i, false, &far, &near);
        assert((i < 64 ? near : far) == expected);
    }
    assert(sim_due(0x00000002, 0xfffffffe));
    assert(!sim_due(0xfffffffe, 0x00000002));
}

static void test_concurrent_scan(void)
{
    static sim_reader readers[4];
    bool done[4] = {0};
    fake[0].trace = usim;
    fake[0].trace_len = sizeof usim / sizeof *usim;
    fake[2].trace = gsm;
    fake[2].trace_len = sizeof gsm / sizeof *gsm;
    fake[3].inverse = true;
    for (unsigned lane = 0; lane < 4; ++lane)
        sim_start(&readers[lane], lane, 63 + lane, 0);
    for (uint32_t now = 0; now < 2000; ++now)
        for (unsigned lane = 0; lane < 4; ++lane)
            if (!done[lane])
                done[lane] = sim_poll(&readers[lane], now);

    assert(done[0] && done[1] && done[2] && done[3]);
    assert(readers[0].result.status == SIM_OK && readers[0].result.iccid_digits == 19);
    assert(readers[1].result.status == SIM_NO_ATR && fake[1].activations == 2);
    assert(readers[2].result.status == SIM_OK && readers[2].result.imsi_digits == 15);
    assert(readers[3].result.status == SIM_UNSUPPORTED && fake[3].activations == 1);
    assert(fake[0].read_index == fake[0].trace_len && fake[2].read_index == fake[2].trace_len);

    static sim_record records[128];
    static char json[SIM_JSON_MAX];
    for (unsigned i = 0; i < 128; ++i)
        records[i] = readers[0].result;
    size_t length = sim_batch_json(json, sizeof json, "evt-01", "01234567890123456789012345678901",
                                   6, records, 128);
    assert(length && length == strlen(json));
    assert(strstr(json, "\"lane\":6,\"count\":128"));
    assert(strstr(json, "\"slot\":127,\"status\":\"ok\",\"iccid\":\"0987654321098765432\""));
    assert(strstr(json, "\"imsi\":\"012345678901234\""));
    assert(!sim_batch_json(json, 20, "evt-01", "scan", 0, records, 64));
    assert(!sim_batch_json(json, sizeof json, "bad/device", "scan", 0, records, 16));
}

int main(void)
{
    test_parsers_and_selection();
    test_concurrent_scan();
    puts("SIM tests passed");
}
