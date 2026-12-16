TARGET = media
OBJS = media.o
CFLAGS = -O2 -Wall -Wextra -Werror $(MODE)
EXTRA_TARGETS = EBOOT.PBP
PSP_EBOOT_TITLE = Helworks PSP media probe
PSPSDK := $(shell psp-config --pspsdk-path)
include $(PSPSDK)/lib/build.mak
