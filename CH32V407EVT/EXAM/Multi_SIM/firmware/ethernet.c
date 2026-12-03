#include "board.h"
#include "config.h"
#include "sim.h"
#include <stdio.h>

/* Reuse the official internal-PHY setup and aligned descriptor rings.
 * The demo's debug printf uses USART1, which carries SIM I/O here. */
#define printf(...) ((void)sizeof(printf(__VA_ARGS__)))
#include "eth_driver.c"
#undef printf

#include "lwip/def.h"
#include "lwip/etharp.h"
#include "lwip/netif.h"
#include "lwip/pbuf.h"
#include "netif/ethernet.h"

static struct netif ethernet;
static uint8_t tx_frame[ETH_TX_BUF_SZE];
static uint32_t poll_phy_at;

static err_t link_output(struct netif *netif, struct pbuf *packet)
{
    (void)netif;
    if (packet->tot_len > sizeof tx_frame)
        return ERR_BUF;
    if (pbuf_copy_partial(packet, tx_frame, packet->tot_len, 0) != packet->tot_len)
        return ERR_BUF;
    if (MACRAW_Tx(tx_frame, packet->tot_len) != ETH_SUCCESS)
        return ERR_MEM;
    return ERR_OK;
}

static err_t setup(struct netif *netif)
{
    netif->name[0] = 's';
    netif->name[1] = 'm';
    netif->mtu = 1500;
    netif->hwaddr_len = ETH_HWADDR_LEN;
    WCHNET_GetMacAddr(netif->hwaddr);
    /* Some unprogrammed parts return a uniform or multicast ROM address. */
    static const uint8_t zero[6] = {0};
    if ((netif->hwaddr[0] & 1) || !memcmp(netif->hwaddr, zero, sizeof zero)) {
        uint32_t hash = 2166136261u;
        for (const char *p = SIM_DEVICE_ID; *p; ++p)
            hash = (hash ^ (uint8_t)*p) * 16777619u;
        netif->hwaddr[0] = 2;
        netif->hwaddr[1] = 0x57;
        for (unsigned i = 0; i < 4; ++i)
            netif->hwaddr[2 + i] = (uint8_t)(hash >> (i * 8));
    }
    netif->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP | NETIF_FLAG_ETHERNET;
    netif->output = etharp_output;
    netif->linkoutput = link_output;
    ETH_Init(netif->hwaddr);
    return ERR_OK;
}

void __attribute__((interrupt("WCH-Interrupt-fast"))) ETH_IRQHandler(void)
{
    /* Defer MDIO and descriptor work to the main loop. */
    ETH->DMASR = ETH->DMASR & (ETH_DMA_FLAG_AIS | ETH_DMA_FLAG_NIS | ETH_DMA_FLAG_R |
                               ETH_DMA_FLAG_T | ETH_DMA_FLAG_RBU | ETH_DMA_FLAG_PHYSR);
}

struct netif *sim_eth_init(const ip4_addr_t *addr, const ip4_addr_t *mask, const ip4_addr_t *gw)
{
    if (!netif_add(&ethernet, addr, mask, gw, NULL, setup, ethernet_input))
        board_fault();
    netif_set_default(&ethernet);
    netif_set_up(&ethernet);
    return &ethernet;
}

void sim_eth_poll(uint32_t now)
{
    if (sim_due(now, poll_phy_at)) {
        poll_phy_at = now + 250;
        (void)ETH_ReadPHYRegister(PHY_ADDRESS, PHY_BSR);  /* Read twice for latched link status. */
        if (!(ETH_ReadPHYRegister(PHY_ADDRESS, PHY_BSR) & PHY_Linked_Status)) {
            LinkSta = 0;
            if (netif_is_link_up(&ethernet))
                netif_set_link_down(&ethernet);
        } else if (!LinkSta) {
            ETH_PHYLink();
            if (LinkSta)
                netif_set_link_up(&ethernet);
        }
    }
    for (unsigned frames = 0; frames < 4; ++frames) {
        ETH_DMADESCTypeDef *descriptor = pDMARxSet;
        uint32_t flags = descriptor->Status;
        if (flags & ETH_DMARxDesc_OWN)
            break;
        uint32_t size_with_crc = (flags & ETH_DMARxDesc_FL) >> ETH_DMARxDesc_FrameLengthShift;
        struct pbuf *packet = NULL;
        if (!(flags & ETH_DMARxDesc_ES) && (flags & ETH_DMARxDesc_FS) &&
            (flags & ETH_DMARxDesc_LS) && size_with_crc >= 18 && size_with_crc <= ETH_RX_BUF_SZE) {
            uint16_t length = (uint16_t)(size_with_crc - 4);
            packet = pbuf_alloc(PBUF_RAW, length, PBUF_POOL);
            if (packet && pbuf_take(packet, (const void *)descriptor->Buffer1Addr, length) != ERR_OK) {
                pbuf_free(packet);
                packet = NULL;
            }
        }
        __asm volatile ("fence iorw, iorw" ::: "memory");
        descriptor->Status = ETH_DMARxDesc_OWN;
        pDMARxSet = (ETH_DMADESCTypeDef *)descriptor->Buffer2NextDescAddr;
        ETH->DMASR = ETH_DMA_FLAG_RBU;
        ETH->DMARPDR = 0;
        if (packet && ethernet.input(packet, &ethernet) != ERR_OK)
            pbuf_free(packet);
    }
}
