#include "board.h"
#include "config.h"
#include "net.h"
#include "sim.h"
#include "lwip/apps/mqtt.h"
#include "lwip/dhcp.h"
#include "lwip/init.h"
#include "lwip/netif.h"
#include "lwip/timeouts.h"
#include <stdio.h>
#include <string.h>

struct netif *sim_eth_init(const ip4_addr_t *addr, const ip4_addr_t *mask, const ip4_addr_t *gw);
void sim_eth_poll(uint32_t now);

static struct netif *iface;
static mqtt_client_t *client;
static ip_addr_t broker;
static enum { DISCONNECTED, CONNECTING, SUBSCRIBING, READY, RECONNECT } state;
static uint32_t state_at, retry_delay = 1000, ack_deadline;
static bool sent, confirmed;
static const char *payload, *batch_id;
static uint16_t payload_size;
static char publish_topic[48], ack_topic[48], ack_data[96];
static size_t ack_length;
static bool ack_receiving;

u32_t sys_now(void)
{
    return board_millis();
}

static void on_publish(void *arg, const char *topic, u32_t length)
{
    (void)arg;
    ack_length = 0;
    ack_receiving = payload && sent && strcmp(topic, ack_topic) == 0 &&
                    length && length < sizeof ack_data;
}

static void on_data(void *arg, const u8_t *data, u16_t size, u8_t flags)
{
    (void)arg;
    if (!ack_receiving)
        return;
    if (size >= sizeof ack_data - ack_length) {
        ack_receiving = false;
        return;
    }
    if (size)
        memcpy(ack_data + ack_length, data, size);
    ack_length += size;
    if (flags & MQTT_DATA_FLAG_LAST) {
        char expected[96];
        int wanted = snprintf(expected, sizeof expected, "{\"batch_id\":\"%s\"}", batch_id);
        if (wanted >= 0 && (size_t)wanted == ack_length && !memcmp(expected, ack_data, ack_length))
            confirmed = true;
        ack_receiving = false;
    }
}

static void on_subscription(void *arg, err_t status)
{
    (void)arg;
    if (status == ERR_OK) {
        state = READY;
        retry_delay = 1000;
    } else
        state = RECONNECT;
}

static void on_connect(mqtt_client_t *mqtt, void *arg, mqtt_connection_status_t status)
{
    (void)arg;
    if (status != MQTT_CONNECT_ACCEPTED) {
        state = RECONNECT;
        return;
    }
    state = SUBSCRIBING;
    state_at = sys_now() + 15000;
    mqtt_set_inpub_callback(mqtt, on_publish, on_data, NULL);
    if (mqtt_subscribe(mqtt, ack_topic, 1, on_subscription, NULL) != ERR_OK)
        state = RECONNECT;
}

void net_init(void)
{
    ip4_addr_t address = {0}, mask = {0}, gateway = {0};
    if (!ipaddr_aton(SIM_BROKER_IP, &broker) || !SIM_BROKER_PORT)
        board_fault();
#if !SIM_USE_DHCP
    if (!ip4addr_aton(SIM_LOCAL_IP, &address) || !ip4addr_aton(SIM_LOCAL_MASK, &mask) ||
        !ip4addr_aton(SIM_GATEWAY, &gateway))
        board_fault();
#endif
    snprintf(publish_topic, sizeof publish_topic, "sim/%s/batches", SIM_DEVICE_ID);
    snprintf(ack_topic, sizeof ack_topic, "sim/%s/acks", SIM_DEVICE_ID);
    lwip_init();
    iface = sim_eth_init(&address, &mask, &gateway);
#if SIM_USE_DHCP
    if (dhcp_start(iface) != ERR_OK)
        board_fault();
#endif
    client = mqtt_client_new();
    if (!client)
        board_fault();
}

void net_offer(const char *data, size_t length, const char *id)
{
    if (payload || !length || length >= SIM_JSON_MAX)
        board_fault();
    payload = data;
    payload_size = (uint16_t)length;
    batch_id = id;
}

bool net_take_ack(void)
{
    if (!confirmed)
        return false;
    confirmed = false;
    sent = false;
    payload = NULL;
    batch_id = NULL;
    return true;
}

void net_poll(uint32_t now)
{
    sim_eth_poll(now);
    sys_check_timeouts();
    bool link = netif_is_link_up(iface) && !ip4_addr_isany(netif_ip4_addr(iface));
    if ((state != DISCONNECTED && !link) || state == RECONNECT ||
        ((state == CONNECTING || state == SUBSCRIBING) && sim_due(now, state_at)) ||
        (sent && !confirmed && sim_due(now, ack_deadline))) {
        mqtt_disconnect(client);
        state = DISCONNECTED;
        sent = false;
        ack_receiving = false;
        state_at = now + retry_delay;
        if (retry_delay < 60000)
            retry_delay = retry_delay < 30000 ? retry_delay * 2 : 60000;
    }
    if (state == DISCONNECTED && link && sim_due(now, state_at)) {
        const struct mqtt_connect_client_info_t config = {
            .client_id = SIM_DEVICE_ID, .client_user = SIM_MQTT_USER,
            .client_pass = SIM_MQTT_PASSWORD, .keep_alive = 30
        };
        state = CONNECTING;
        state_at = now + 20000;
        if (mqtt_client_connect(client, &broker, SIM_BROKER_PORT, on_connect, NULL, &config) != ERR_OK)
            state = RECONNECT;
    }
    if (state == READY && payload && !sent && !confirmed) {
        err_t result = mqtt_publish(client, publish_topic, payload, payload_size, 1, 0, NULL, NULL);
        if (result == ERR_OK) {
            sent = true;
            ack_deadline = now + 30000;
        } else if (result != ERR_MEM)
            state = RECONNECT;
    }
}
