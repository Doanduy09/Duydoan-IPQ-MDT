# SPDX-License-Identifier: GPL-2.0-only
# L2 Host C11 ASan + UBSan 64-Thread Race & Conservation Stress Simulator
CC          ?= clang
NNP_SRC_DIR ?= ../../../nnp/src
CFLAGS      := -std=c11 -O2 -g -Wall -Wextra -Wno-unused-parameter -Werror -pthread \
               -fsanitize=address,undefined \
               -I../../src \
               -I$(NNP_SRC_DIR)
LDFLAGS     := -pthread -fsanitize=address,undefined

OUT_DIR ?= /tmp/zwrt-wed-host-sim
TARGET  := $(OUT_DIR)/wed_woe_race_sim
SRCS    := wed_woe_race_sim.c $(NNP_SRC_DIR)/nnp_zcam5120.c

.PHONY: all run clean

all: $(TARGET)

$(TARGET): $(SRCS)
	@mkdir -p $(OUT_DIR)
	$(CC) $(CFLAGS) $(SRCS) -o $(TARGET) $(LDFLAGS)

run: $(TARGET)
	$(TARGET)

clean:
	rm -f $(TARGET)
	rm -rf $(TARGET).dSYM
