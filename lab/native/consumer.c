/* PETRA Lab: decoded 16 kHz S16LE mono, before physical speaker gain. */
#include "play_local_out.h"
#include "svc_ai_player.h"
#include <pthread.h>
#include <unistd.h>
#include <stdlib.h>
#include <errno.h>
#include <stdint.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int consumer;

static void send_bytes(const void *src, size_t n)
{
    const char *p = src;
    int fd = atoi(getenv("PETRA_FD"));
    while (n) {
        ssize_t sent = write(fd, p, n);
        if (sent < 0 && errno == EINTR) continue;
        if (sent <= 0) _exit(70);
        p += sent;
        n -= sent;
    }
}

/* Separate from diagnostic stdout. One type byte and a big-endian size. */
void lab_event(char kind, const void *buf, unsigned int n)
{
    uint8_t h[] = {kind, n >> 24, n >> 16, n >> 8, n};
    pthread_mutex_lock(&lock);
    send_bytes(h, sizeof h);
    if (n) send_bytes(buf, n);
    pthread_mutex_unlock(&lock);
}

static OPERATE_RET open_pcm(PLAYER_CONSUMER_HANDLE *h) { *h = (void *)&consumer; return OPRT_OK; }
static OPERATE_RET close_pcm(PLAYER_CONSUMER_HANDLE h) { return OPRT_OK; }
static OPERATE_RET begin_pcm(PLAYER_CONSUMER_HANDLE h) { lab_event('B', NULL, 0); return OPRT_OK; }
static OPERATE_RET end_pcm(PLAYER_CONSUMER_HANDLE h) { lab_event('E', NULL, 0); return OPRT_OK; }
static OPERATE_RET volume(PLAYER_CONSUMER_HANDLE h, uint32_t v) { return OPRT_OK; }
static OPERATE_RET pcm(PLAYER_CONSUMER_HANDLE h, const void *data, uint32_t n)
{
    lab_event('P', data, n);
    return OPRT_OK;
}
static AI_PLAYER_CONSUMER_T sink = {
    .open = open_pcm, .close = close_pcm, .start = begin_pcm, .stop = end_pcm,
    .write = pcm, .set_volume = volume
};
OPERATE_RET play_local_out_install(void) { return tuya_ai_player_set_consumer(&sink); }
