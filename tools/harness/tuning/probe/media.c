#include <pspkernel.h>
#include <pspiofilemgr.h>
#include <pspdisplay.h>
#include <stdint.h>
#include <string.h>

PSP_MODULE_INFO("MediaProbe", 0, 1, 0);
PSP_MAIN_THREAD_ATTR(THREAD_ATTR_USER);

enum { BLOCK = 65536, COUNT = 16 };
static uint8_t pattern[BLOCK] __attribute__((aligned(64)));
static uint8_t buffer[BLOCK] __attribute__((aligned(64)));
static const char card[] = "ms0:/HELWORKS_PROBE.BIN";

/// <summary>Expose transfer status and microseconds at a linker-resolved address.</summary>
volatile uint32_t report[4 + 3 * COUNT];

/// <summary>Time synchronous operations separately from clearing and verifying every byte.</summary>
static int transfer(SceUID file, unsigned op) {
    for (unsigned i = 0; i < COUNT; ++i) {
        memset(buffer, 0, BLOCK);
        uint32_t start = sceKernelGetSystemTimeLow();
        int count = op == 0 ? sceIoWrite(file, pattern, BLOCK) : sceIoRead(file, buffer, BLOCK);
        report[4 + op * COUNT + i] = sceKernelGetSystemTimeLow() - start;
        if (count != BLOCK) return count < 0 ? count : -1;
        if (op != 0 && memcmp(pattern, buffer, BLOCK) != 0) return -2;
    }
    return 0;
}

/// <summary>Close the written file so subsequent reads must reopen it.</summary>
static int exercise(const char *name, unsigned op) {
    int flags = op == 0 ? PSP_O_WRONLY | PSP_O_CREAT | PSP_O_EXCL : PSP_O_RDONLY;
    SceUID fd = sceIoOpen(name, flags, 0600);
    if (fd < 0) return fd;
    int result = transfer(fd, op);
    int closed = sceIoClose(fd);
    return result == 0 ? closed : result;
}

/// <summary>Use the disposable guest card and signal completion before parking on vblanks.</summary>
int main(void) {
    for (unsigned i = 0; i < BLOCK; ++i) pattern[i] = (uint8_t)(i * 29 + 7);
    report[0] = 0x50534231;
    int error = exercise(card, 0);
    if (error == 0) {
        report[1] = 1;
        error = exercise(card, 1);
        if (error == 0) {
            report[1] = 2;
            error = sceIoRemove(card);
        }
    }
#ifdef WITH_UMD
    if (error == 0) {
        error = exercise("disc0:/PSP_GAME/USRDIR/DATA.BIN", 2);
        if (error == 0) report[1] = 3;
    }
#endif
    report[2] = (uint32_t)error;
    report[3] = 1;
    for (;;) sceDisplayWaitVblankStart();
}
