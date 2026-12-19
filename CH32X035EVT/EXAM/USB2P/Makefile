TOOLCHAIN := D:/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Toolchain/RISC-V Embedded GCC12/bin/riscv-wch-elf-
CC := $(TOOLCHAIN)gcc.exe
OBJCOPY := $(TOOLCHAIN)objcopy.exe
SIZE := $(TOOLCHAIN)size.exe
CFLAGS := -march=rv32imac -mabi=ilp32 -Os -g -Wall -ffunction-sections -fdata-sections -fmessage-length=0
INCLUDES := -IUser -I../SRC/Core -I../SRC/Debug -I../SRC/Peripheral/inc
LDFLAGS := -march=rv32imac -mabi=ilp32 -nostartfiles --specs=nano.specs --specs=nosys.specs -Wl,--gc-sections -T Ld/Link.ld
BUILD := obj
USER_SRC := $(wildcard User/*.c)
CORE_SRC := $(wildcard ../SRC/Core/*.c)
DEBUG_SRC := $(wildcard ../SRC/Debug/*.c)
PERIPH_SRC := $(wildcard ../SRC/Peripheral/src/*.c)
STARTUP_SRC := ../SRC/Startup/startup_ch32x035.S
C_SRC := $(USER_SRC) $(CORE_SRC) $(DEBUG_SRC) $(PERIPH_SRC)
OBJ := $(patsubst %.c,$(BUILD)/%.o,$(C_SRC)) $(BUILD)/startup_ch32x035.o

all: $(BUILD)/USB2P.elf $(BUILD)/USB2P.hex $(BUILD)/USB2P.bin

$(BUILD):
	mkdir -p $(BUILD)/User $(BUILD)/Core $(BUILD)/Debug $(BUILD)/Peripheral/src

$(BUILD)/%.o: %.c | $(BUILD)
	mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(INCLUDES) -c $< -o $@

$(BUILD)/startup_ch32x035.o: $(STARTUP_SRC) | $(BUILD)
	$(CC) $(CFLAGS) -I../SRC/Startup -c $< -o $@

$(BUILD)/USB2P.elf: $(OBJ)
	$(CC) $(LDFLAGS) $(OBJ) -o $@
	$(SIZE) $@

$(BUILD)/USB2P.hex: $(BUILD)/USB2P.elf
	$(OBJCOPY) -O ihex $< $@

$(BUILD)/USB2P.bin: $(BUILD)/USB2P.elf
	$(OBJCOPY) -O binary $< $@

clean:
	rm -rf $(BUILD)

.PHONY: all clean
