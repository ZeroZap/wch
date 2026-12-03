#ifndef MULTI_SIM_LWIP_ARCH_H
#define MULTI_SIM_LWIP_ARCH_H

#include "board.h"
#define LWIP_RAND() board_lwip_rand()
#define LWIP_PLATFORM_DIAG(x) do { } while (0)
#define LWIP_PLATFORM_ASSERT(x) board_fault()

#endif
