#ifndef MULTI_SIM_BOARD_H
#define MULTI_SIM_BOARD_H

#include <stdbool.h>
#include <stdint.h>

void board_init(void);
uint32_t board_millis(void);
bool board_random(uint32_t *value);
uint32_t board_lwip_rand(void);
void board_watchdog(void);
void board_fault(void);

#endif
