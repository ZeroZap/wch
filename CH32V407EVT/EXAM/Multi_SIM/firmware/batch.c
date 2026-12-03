#include "sim.h"
#include <stdio.h>

static const char *const statuses[] = {
    "ok", "no_atr", "unsupported", "transport", "iccid_error", "imsi_error"
};

bool sim_device_id(const char *value)
{
    size_t length = 0;
    for (; *value; ++value) {
        char c = *value;
        if (++length > 32 || !((c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') ||
                              (c >= 'a' && c <= 'z') || c == '-' || c == '_'))
            return false;
    }
    return length != 0;
}

static void json_digits(char *out, const uint8_t *digits, unsigned count)
{
    if (!count) {
        snprintf(out, 5, "null");
        return;
    }
    *out++ = '"';
    for (unsigned i = 0; i < count; ++i)
        *out++ = '0' + ((digits[i / 2] >> (4 * (i & 1))) & 15);
    *out++ = '"';
    *out = '\0';
}

size_t sim_batch_json(char *out, size_t capacity, const char *device, const char *scan,
                      unsigned lane, const sim_record *cards, unsigned count)
{
    if (!capacity || lane >= SIM_LANES || !count || count > SIM_SLOTS ||
        !sim_device_id(device) || !sim_device_id(scan))
        return 0;
    int written = snprintf(out, capacity,
        "{\"schema_version\":1,\"device_id\":\"%s\",\"scan_id\":\"%s\","
        "\"batch_id\":\"%s-%s-%u\",\"lane\":%u,\"count\":%u,\"cards\":[",
        device, scan, device, scan, lane, lane, count);
    if (written < 0 || (size_t)written >= capacity)
        return 0;
    size_t size = (size_t)written;
    for (unsigned slot = 0; slot < count; ++slot) {
        const sim_record *card = &cards[slot];
        char iccid[23], imsi[18];
        if (card->status >= sizeof statuses / sizeof *statuses ||
            card->iccid_digits > 20 || card->imsi_digits > 15)
            return 0;
        json_digits(iccid, card->iccid, card->iccid_digits);
        json_digits(imsi, card->imsi, card->imsi_digits);
        written = snprintf(out + size, capacity - size,
            "%s{\"slot\":%u,\"status\":\"%s\",\"iccid\":%s,\"imsi\":%s}",
            slot ? "," : "", slot, statuses[card->status], iccid, imsi);
        if (written < 0 || (size_t)written >= capacity - size)
            return 0;
        size += (size_t)written;
    }
    if (capacity - size < 3)
        return 0;
    out[size++] = ']';
    out[size++] = '}';
    out[size] = '\0';
    return size;
}
