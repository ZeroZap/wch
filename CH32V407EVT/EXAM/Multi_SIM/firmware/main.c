#include "board.h"
#include "config.h"
#include "net.h"
#include "sim.h"
#include "system_ch32v4x7.h"
#include <stdio.h>

static const uint8_t lanes[SIM_LANES] = SIM_LANE_COUNTS;
static sim_record cards[SIM_LANES][SIM_SLOTS];
static sim_reader readers[SIM_LANES];
static uint8_t slot[SIM_LANES];
static bool uploaded[SIM_LANES];
static char scan_id[33], batch_id[69], json[SIM_JSON_MAX];
static unsigned pending = SIM_LANES;

static void start_slot(unsigned lane, uint32_t now)
{
    sim_start(&readers[lane], lane, slot[lane], now);
}

static void start_scan(uint32_t now)
{
    uint32_t words[4];
    for (unsigned i = 0; i < 4; ++i)
        if (!board_random(&words[i]))
            board_fault();
    snprintf(scan_id, sizeof scan_id, "%08lx%08lx%08lx%08lx", (unsigned long)words[0],
             (unsigned long)words[1], (unsigned long)words[2], (unsigned long)words[3]);
    for (unsigned lane = 0; lane < SIM_LANES; ++lane) {
        slot[lane] = 0;
        uploaded[lane] = !lanes[lane];
        if (lanes[lane])
            start_slot(lane, now);
    }
}

int main(void)
{
    _Static_assert(SIM_RESCAN_SECONDS <= 2147483u, "rescan interval exceeds tick comparison range");
    SystemCoreClockUpdate();
    board_init();
    if (!sim_device_id(SIM_DEVICE_ID))
        board_fault();
    for (unsigned lane = 0; lane < SIM_LANES; ++lane)
        if (lanes[lane] && lanes[lane] != 16 && lanes[lane] != 64 && lanes[lane] != 128)
            board_fault();
    net_init();
    start_scan(board_millis());
    uint32_t rescan_at = 0;
    bool completed = false;
    for (;;) {
        board_watchdog();
        uint32_t now = board_millis();
        for (unsigned lane = 0; lane < SIM_LANES; ++lane) {
            if (slot[lane] < lanes[lane] && sim_poll(&readers[lane], now)) {
                cards[lane][slot[lane]++] = readers[lane].result;
                if (slot[lane] < lanes[lane])
                    start_slot(lane, now);
            }
        }
        net_poll(now);
        if (pending < SIM_LANES && net_take_ack()) {
            uploaded[pending] = true;
            pending = SIM_LANES;
        }
        bool remaining = false;
        for (unsigned lane = 0; lane < SIM_LANES; ++lane) {
            if (uploaded[lane])
                continue;
            remaining = true;
            if (pending == SIM_LANES && slot[lane] == lanes[lane]) {
                pending = lane;
                snprintf(batch_id, sizeof batch_id, "%s-%s-%u", SIM_DEVICE_ID, scan_id, lane);
                size_t size = sim_batch_json(json, sizeof json, SIM_DEVICE_ID, scan_id,
                                             lane, cards[lane], lanes[lane]);
                net_offer(json, size, batch_id);
            }
        }
        if (!remaining && !completed) {
            completed = true;
            rescan_at = now + SIM_RESCAN_SECONDS * 1000u;
        }
        if (completed && SIM_RESCAN_SECONDS && sim_due(now, rescan_at)) {
            start_scan(now);
            completed = false;
        }
    }
}
