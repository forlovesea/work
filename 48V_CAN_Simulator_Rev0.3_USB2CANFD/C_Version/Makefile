CC ?= gcc
CFLAGS ?= -O2 -std=c11 -Wall -Wextra -Wpedantic
ARCH ?=
LDLIBS = -lm
.PHONY: all clean
all: rectifier_sim battery_sim
rectifier_sim: rectifier_sim.c sim.c sim.h
	$(CC) $(CFLAGS) $(ARCH) rectifier_sim.c sim.c -o $@ $(LDLIBS)
battery_sim: battery_sim.c sim.c sim.h
	$(CC) $(CFLAGS) $(ARCH) battery_sim.c sim.c -o $@ $(LDLIBS)
clean:
	rm -f rectifier_sim battery_sim
