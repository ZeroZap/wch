#ifndef MULTI_SIM_NET_H
#define MULTI_SIM_NET_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

void net_init(void);
void net_poll(uint32_t now);
/* The caller retains payload and ID until net_take_ack returns true. */
void net_offer(const char *payload, size_t length, const char *id);
bool net_take_ack(void);

#endif
